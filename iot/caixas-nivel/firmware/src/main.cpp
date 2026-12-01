// Controlador de bombas (caixas-nivel), rev. A.
// Um firmware para as duas montagens:
//   cima  - 19 sensores das caixas, boia minima da R, pressostato, B4 (K1 liga, K2 bloqueio)
//   baixo - 2 cisternas 4-20 mA, boias minimas, B1 (K1/K2), B2 (K3/K4), B3 (K5/K6)
// A decisao das bombas fica em lib/logica (codigo puro, testado no PC).
//
// Seguranca: reles soltos antes de qualquer outra coisa no boot; watchdog de
// tarefa reinicia a placa se o laco de controle travar (e no reinicio os
// pull-downs do ULN2003A seguram os reles soltos).
#include <Arduino.h>
#include <esp_task_wdt.h>

#include "estado.h"
#include "hw.h"
#include "mapa.h"

Config cfg;
String idPlaca;
SemaphoreHandle_t mtxEstado;
Estado estado;
QueueHandle_t filaEventos;
QueueHandle_t filaComandos;

namespace {

constexpr uint32_t PERIODO_MS = 100;
constexpr uint32_t WDT_S = 8;

cn::ItemMapa mapa[cn::N_ENTRADAS];
cn::Filtro filtro[cn::N_ENTRADAS];
cn::ControleCima ctlCima;
cn::ControleBaixo ctlBaixo;
const char* const ID_BAIXO[3] = {"B1", "B2", "B3"};

struct Medidor {
  cn::LeituraPzem ultima;
  uint32_t lida_em = 0;
  bool alguma = false;
  float energia_inicio = 0;
};
Medidor medidor[3];

bool ehCima() { return cfg.papel == Papel::Cima; }
int nBombas() { return ehCima() ? 1 : 3; }

bool medidorOk(int i, uint32_t agora) { return medidor[i].alguma && agora - medidor[i].lida_em < 5000; }

cn::Bomba& bomba(int i) { return ehCima() ? ctlCima.b4 : ctlBaixo.b[i]; }

void gerarEvento(int i, uint32_t agora) {
  cn::Bomba& b = bomba(i);
  Evento ev = {};
  strncpy(ev.bomba, ehCima() ? "B4" : ID_BAIXO[i], sizeof ev.bomba - 1);
  ev.ligou = b.ligada();
  ev.motivo = b.ultimoMotivo();
  if (b.ligada()) {
    medidor[i].energia_inicio = medidor[i].ultima.energia_wh;
  } else {
    ev.duracao_s = b.ultimaDuracaoMs() / 1000;
    ev.corrente_media_a = b.correnteMediaA();
    if (medidorOk(i, agora) && medidor[i].ultima.energia_wh >= medidor[i].energia_inicio)
      ev.kwh = (medidor[i].ultima.energia_wh - medidor[i].energia_inicio) / 1000.0f;
  }
  xQueueSend(filaEventos, &ev, 0);
}

void aplicarComandos(uint32_t agora) {
  Comando c;
  while (xQueueReceive(filaComandos, &c, 0) == pdTRUE) {
    if (c.bomba < 0 || c.bomba >= nBombas()) continue;
    cn::Bomba& b = bomba(c.bomba);
    switch (c.tipo) {
      case TipoCmd::Liga: b.comandoLiga(agora, c.minutos); break;
      case TipoCmd::Desliga: b.comandoDesliga(); break;
      case TipoCmd::Auto: b.comandoAuto(); break;
      case TipoCmd::ResetFalha: b.resetarFalha(); break;
    }
  }
}

void tarefaControle(void*) {
  esp_task_wdt_add(nullptr);
  uint32_t ultimo_ok_entradas = 0, ultimo_adc = 0, ultimo_pzem = 0, ultima_msg = 0;
  int proximo_pzem = 0;
  uint32_t ativas = 0;
  uint32_t eventos_antes[3] = {};
  cn::LeituraNivel cist[2];
  cn::NivelR r_enviado = cn::NivelR::Desconhecido;
  uint32_t seq = 0;
  TickType_t marca = xTaskGetTickCount();

  for (;;) {
    vTaskDelayUntil(&marca, pdMS_TO_TICKS(PERIODO_MS));
    esp_task_wdt_reset();
    const uint32_t agora = millis();
    aplicarComandos(agora);

    // ---- entradas digitais (filtro de 5 s por entrada)
    uint32_t bruto;
    if (hw::lerEntradas(bruto)) {
      ativas = bruto;
      ultimo_ok_entradas = agora;
    }
    const bool mcp_ok = agora - ultimo_ok_entradas < 2000;
    uint32_t filtradas = 0;
    bool filtros_validos = mcp_ok;
    for (int n = 0; n < cn::N_ENTRADAS; n++) {
      bool v = ((ativas >> n) & 1) != mapa[n].invertida;
      if (filtro[n].atualiza(v, agora)) filtradas |= 1u << n;
      if (mapa[n].func != cn::Func::Nenhuma && !filtro[n].valido()) filtros_validos = false;
    }
    auto ent = [&](cn::Func f, int caixa = -1, bool* mapeada = nullptr) {
      for (int n = 0; n < cn::N_ENTRADAS; n++)
        if (mapa[n].func == f && (caixa < 0 || mapa[n].caixa == caixa)) {
          if (mapeada) *mapeada = true;
          return ((filtradas >> n) & 1) != 0;
        }
      return false;
    };

    // ---- medidores de corrente (um PZEM por segundo, em rodizio)
    if (agora - ultimo_pzem >= 1000) {
      ultimo_pzem = agora;
      int i = proximo_pzem;
      proximo_pzem = (proximo_pzem + 1) % nBombas();
      cn::LeituraPzem l = hw::lerPzem(cfg.pzem_end[i]);
      if (l.valida) {
        medidor[i].ultima = l;
        medidor[i].lida_em = agora;
        medidor[i].alguma = true;
      }
    }

    cn::Saida saida[3];
    if (ehCima()) {
      cn::EntradasCima e;
      e.valido = filtros_validos;
      for (int c = 0; c < cn::N_CAIXAS; c++) {
        bool m30 = false, m90 = false;
        e.agua30[c] = ent(cn::Func::Caixa30, c, &m30);
        e.agua90[c] = ent(cn::Func::Caixa90, c, &m90);
        e.caixa_usada[c] = m30 && m90;
      }
      e.r15 = ent(cn::Func::R15);
      e.r60 = ent(cn::Func::R60);
      e.r95 = ent(cn::Func::R95);
      e.boia_r_tem_agua = ent(cn::Func::BoiaR, -1, &e.boia_r_mapeada);
      e.pressao_alta = ent(cn::Func::PressB4, -1, &e.pressostato_mapeado);
      e.corrente_valida = medidorOk(0, agora);
      e.corrente_b4 = medidor[0].ultima.corrente_a;
      saida[0] = ctlCima.passo(e, agora);
      hw::rele(0, saida[0].liga);
      hw::rele(1, saida[0].bloqueia);
      for (int k = 2; k < 6; k++) hw::rele(k, false);

      // nivel da R para a placa de baixo: a cada mudanca e a cada 1 min
      cn::NivelR r = ctlCima.nivelR();
      if (r != r_enviado || agora - ultima_msg >= 60000) {
        cn::MsgCima m = {};
        m.grupo = cfg.grupo;
        m.boot = contadorBoot();
        m.seq = ++seq;
        m.r15 = e.r15;
        m.r60 = e.r60;
        m.r95 = e.r95;
        m.nivel_r = (uint8_t)r;
        m.b4_ligada = ctlCima.b4.ligada();
        m.alertas = ctlCima.alertas();
        cn::assinar(m, cfg.chave_par.c_str());
        espnowEnviar(reinterpret_cast<uint8_t*>(&m), sizeof m);
        r_enviado = r;
        ultima_msg = agora;
      }
    } else {
      if (agora - ultimo_adc >= 1000) {
        ultimo_adc = agora;
        for (int c = 0; c < 2; c++) {
          float v;
          cist[c] = hw::lerTensao(c, v) ? cn::nivelDeTensao(v) : cn::LeituraNivel();
        }
      }
      cn::EntradasBaixo e;
      e.valido = filtros_validos;
      e.cist_a = cist[0];
      e.cist_b = cist[1];
      e.boia_a_tem_agua = ent(cn::Func::BoiaA, -1, &e.boia_a_mapeada);
      e.boia_b_tem_agua = ent(cn::Func::BoiaB, -1, &e.boia_b_mapeada);
      e.pressao_b1_alta = ent(cn::Func::PressB1, -1, &e.pressostato_b1_mapeado);
      for (int i = 0; i < 3; i++) {
        e.corrente_valida[i] = medidorOk(i, agora);
        e.corrente[i] = medidor[i].ultima.corrente_a;
      }
      cn::MsgCima m;
      uint32_t rec;
      if (ultimaMsgCima(m, rec)) {
        e.cima.recebida = true;
        e.cima.recebido_em = rec;
        e.cima.r = (cn::NivelR)m.nivel_r;
      }
      ctlBaixo.passo(e, agora, saida);
      for (int i = 0; i < 3; i++) {
        hw::rele(2 * i, saida[i].liga);
        hw::rele(2 * i + 1, saida[i].bloqueia);
      }
      if (agora - ultima_msg >= 60000) {  // resposta para a placa de cima
        cn::MsgBaixo mb = {};
        mb.grupo = cfg.grupo;
        mb.boot = contadorBoot();
        mb.seq = ++seq;
        for (int i = 0; i < 3; i++)
          if (ctlBaixo.b[i].ligada()) mb.bombas |= 1 << i;
        mb.cist_a_dpct = cist[0].valida ? (int16_t)(cist[0].pct * 10) : -1;
        mb.cist_b_dpct = cist[1].valida ? (int16_t)(cist[1].pct * 10) : -1;
        mb.alertas = ctlBaixo.alertas();
        cn::assinar(mb, cfg.chave_par.c_str());
        espnowEnviar(reinterpret_cast<uint8_t*>(&mb), sizeof mb);
        ultima_msg = agora;
      }
    }

    // ---- eventos de partida/parada
    for (int i = 0; i < nBombas(); i++) {
      uint32_t ev = bomba(i).contadorEventos();
      if (ev != eventos_antes[i]) {
        eventos_antes[i] = ev;
        gerarEvento(i, agora);
      }
    }

    // ---- foto do estado para a rede e a pagina
    uint32_t alertas = ehCima() ? ctlCima.alertas() : ctlBaixo.alertas();
    hw::leds(filtros_validos, alertas & (cn::A_FALHA_BOMBA | cn::A_SEM_NOTICIA_CIMA | cn::A_SENSOR_4_20_FALHA |
                                         cn::A_SENSOR_INCOERENTE));
    if (xSemaphoreTake(mtxEstado, pdMS_TO_TICKS(20)) == pdTRUE) {
      Estado& s = estado;
      bool mudou = s.alertas != alertas || s.entradas != filtradas || s.valido != filtros_validos;
      s.valido = filtros_validos;
      s.mcp_ok = mcp_ok;
      s.entradas = filtradas;
      s.alertas = alertas;
      if (ehCima()) {
        for (int c = 0; c < cn::N_CAIXAS; c++) s.faixa[c] = ctlCima.faixa(c);
        s.nivel_r = ctlCima.nivelR();
        s.r15 = ent(cn::Func::R15);
        s.r60 = ent(cn::Func::R60);
        s.r95 = ent(cn::Func::R95);
        cn::MsgBaixo mb;
        uint32_t rec;
        s.baixo_recebido = ultimaMsgBaixo(mb, rec);
        s.baixo_idade_s = s.baixo_recebido ? (agora - rec) / 1000 : 0;
      } else {
        s.cist[0] = cist[0];
        s.cist[1] = cist[1];
        s.funcao_b3 = ctlBaixo.funcaoB3();
        cn::MsgCima m;
        uint32_t rec;
        s.cima_recebida = ultimaMsgCima(m, rec);
        s.cima_idade_s = s.cima_recebida ? (agora - rec) / 1000 : 0;
        s.cima_nivel_r = s.cima_recebida ? (cn::NivelR)m.nivel_r : cn::NivelR::Desconhecido;
      }
      for (int i = 0; i < nBombas(); i++) {
        EstadoBomba& eb = s.bomba[i];
        cn::Bomba& b = bomba(i);
        mudou |= eb.ligada != b.ligada() || eb.falha != b.falha() || eb.modo != b.modo();
        eb.id = ehCima() ? "B4" : ID_BAIXO[i];
        eb.usada = true;
        eb.ligada = b.ligada();
        eb.modo = b.modo();
        eb.falha = b.falha();
        eb.motivo = b.ultimoMotivo();
        eb.medidor_ok = medidorOk(i, agora);
        eb.corrente_a = medidor[i].ultima.corrente_a;
        eb.potencia_w = medidor[i].ultima.potencia_w;
        eb.energia_wh = medidor[i].ultima.energia_wh;
        eb.tensao_v = medidor[i].ultima.tensao_v;
        eb.rele_liga = hw::estadoRele(2 * i);
        eb.rele_bloqueio = hw::estadoRele(2 * i + 1);
      }
      if (mudou) s.versao++;
      xSemaphoreGive(mtxEstado);
    }
  }
}

}  // namespace

void setup() {
  hw::relesSoltos();  // antes de tudo
  Serial.begin(115200);

  mtxEstado = xSemaphoreCreateMutex();
  filaEventos = xQueueCreate(16, sizeof(Evento));
  filaComandos = xQueueCreate(8, sizeof(Comando));

  configCarregar(cfg);
  if (!cn::lerMapa(cfg.mapa.c_str(), mapa)) {
    cfg.mapa = ehCima() ? cn::MAPA_PADRAO_CIMA : cn::MAPA_PADRAO_BAIXO;
    cn::lerMapa(cfg.mapa.c_str(), mapa);
  }
  uint64_t mac = ESP.getEfuseMac();
  char buf[8];
  snprintf(buf, sizeof buf, "%06lX", (unsigned long)((mac >> 24) & 0xFFFFFF));
  idPlaca = buf;
  Serial.printf("[caixas-nivel] fw %s, placa %s, papel %s\n", FW_VERSAO, idPlaca.c_str(),
                ehCima() ? "cima" : "baixo");

  const uint32_t agora = millis();
  ctlCima.configurar(cfg.cima);
  ctlCima.iniciar(agora);
  ctlBaixo.configurar(cfg.baixo);
  ctlBaixo.iniciar(agora);

  if (!hw::iniciarBarramento()) Serial.println("[caixas-nivel] MCP23017 nao respondeu");
  hw::iniciarRs485();

  // Watchdog de tarefa: o laco de controle precisa rodar a cada 8 s, senao reinicia.
#if ESP_ARDUINO_VERSION_MAJOR >= 3
  esp_task_wdt_config_t wdt = {WDT_S * 1000, 0, true};
  esp_task_wdt_reconfigure(&wdt);
#else
  esp_task_wdt_init(WDT_S, true);
#endif

  redeIniciar();
  xTaskCreatePinnedToCore(tarefaControle, "controle", 8192, nullptr, 5, nullptr, 1);
  xTaskCreatePinnedToCore(redeTarefa, "rede", 12288, nullptr, 2, nullptr, 0);
}

void loop() { vTaskDelete(nullptr); }
