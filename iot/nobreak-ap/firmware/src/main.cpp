// Mini nobreak 12 V (rev. A): monitoramento e controle.
//
// Duas tarefas:
//  - controle (prioridade alta, a cada 1 s): lê o INA226, a rede e o NTC,
//    integra o contador de carga, decide corte da saída, carga e teste de
//    autonomia. Não depende da rede: a reconexão Wi-Fi da MoronaIoT pode
//    bloquear por até 15 s e isso não atrasa o corte.
//  - loop do Arduino: Wi-Fi/MQTT, página local, publicação e comandos.
//
// Segurança (hardware): a saída só é cortada enquanto IO3 gera PWM. Reset ou
// ESP32 desligado = saída ligada; quem protege a bateria nesse caso é o BMS do
// pacote. Travamento: o PWM do LEDC continua em hardware (saída segue cortada)
// e, se o watchdog reiniciar, rtc_cortada restaura o corte. Por isso não há
// deep sleep depois do corte: o PWM pararia e a saída religaria.
#include <Arduino.h>
#include <INA226.h>
#include <MoronaIoT.h>
#include <Preferences.h>
#include <WebServer.h>
#include <WiFi.h>
#include <Wire.h>
#include <esp_task_wdt.h>
#include <math.h>

#include "config.h"
#include "nobreak_logica.h"
#include "pagina.h"

using namespace nobreak;

MoronaIoT iot(MORONA_DISPOSITIVO);
INA226 ina(INA226_ENDERECO, &Wire);
WebServer servidor(80);
Preferences prefs;

// ------------------------------------------------------------ estado compartilhado
struct Leitura {
  bool ina_ok = false;
  float vbat = NAN;
  float ibat = NAN;
  float vin = NAN;
  float temp_c = NAN;
  bool sobrecorrente = false;
};

// Eventos pendentes para a tarefa de rede (bits).
enum : uint32_t {
  EV_QUEDA = 1u << 0,
  EV_VOLTA = 1u << 1,
  EV_CORTE = 1u << 2,
  EV_RELIGA = 1u << 3,
  EV_ALERTA = 1u << 4,
  EV_TESTE_INICIO = 1u << 5,
  EV_TESTE_FIM = 1u << 6,
  EV_CHEIA = 1u << 7,
};

static SemaphoreHandle_t mtx;
static Leitura leitura;
static ContadorCarga contador;
static MediaPotencia media;
static DetectorRede rede;
static ChaveSaida chave;
static ControleTemperatura temperatura;
static TesteAutonomia teste;
static AvaliadorAlertas alertas;
static PoliticaPublicacao politica;
static bool carregador_habilitado = false;
static float potencia_ref_w = 0;   // média da última descarga (autonomia com rede presente)
static uint32_t eventos = 0;
static HistoricoCircular historico;  // 24 h, 1 ponto por minuto, só em RAM

// Pedidos vindos do MQTT (aplicados pela tarefa de controle).
static volatile uint32_t pedido_teste_s = 0;
static volatile bool pedido_cancelar = false;
static volatile bool pedido_zerar = false;
static char ultima_recusa[32] = "";

// Sobrevive a reset por watchdog/pânico (não a falta de energia):
// a saída cortada continua cortada depois de um travamento.
RTC_NOINIT_ATTR static uint32_t rtc_magico;
RTC_NOINIT_ATTR static float rtc_energia;
RTC_NOINIT_ATTR static uint8_t rtc_calibrado;
RTC_NOINIT_ATTR static uint8_t rtc_cortada;
RTC_NOINIT_ATTR static float rtc_wh_desde_cheio;
RTC_NOINIT_ATTR static float rtc_cap_medida;
static const uint32_t kMagico = 0x4E42524Bu;  // "NBRK"

class Trava {
 public:
  Trava() { xSemaphoreTake(mtx, portMAX_DELAY); }
  ~Trava() { xSemaphoreGive(mtx); }
};

// ------------------------------------------------------------ hardware
static void aplicarSaida(bool ligada) {
  // Corte = PWM 50 %. Ligada = pino parado em 0 (a bomba de carga descarrega).
  ledcWrite(PIN_SAIDA_PWM, ligada ? 0 : 128);
}

static void aplicarCarregador(bool habilitar) {
  digitalWrite(PIN_CARGA_DESL, habilitar ? LOW : HIGH);
}

static void aplicarBuck(bool ligado) {
  digitalWrite(PIN_BUCK_DESL, ligado ? LOW : HIGH);
}

static Leitura medir() {
  Leitura l;
  l.ina_ok = ina.isConnected();
  if (l.ina_ok) {
    l.vbat = ina.getBusVoltage();
    l.ibat = ina.getCurrent();
  }
  l.vin = analogReadMilliVolts(PIN_VIN) * DIVISOR_VIN / 1000.0f;
  l.temp_c = temperaturaNtc((float)analogReadMilliVolts(PIN_NTC));
  l.sobrecorrente = digitalRead(PIN_INA_ALERT) == LOW;
  return l;
}

static void salvarNvs() {
  prefs.putFloat("energia", contador.energiaWh());
  prefs.putBool("calibrado", contador.calibrado());
  prefs.putFloat("cap_medida", contador.capacidadeMedidaWh());
  prefs.putFloat("desde_cheio", contador.whDesdeCheio());
  prefs.putFloat("pot_ref", potencia_ref_w);
}

// Troca da bateria: apaga o contador na NVS (a tarefa de controle zera o resto).
static void apagarContadorNvs() {
  prefs.remove("energia");
  prefs.remove("calibrado");
  prefs.remove("cap_medida");
  prefs.remove("desde_cheio");
  prefs.remove("pot_ref");
}

// ------------------------------------------------------------ tarefa de controle
static void tarefaControle(void*) {
  esp_task_wdt_add(nullptr);
  TickType_t proximo = xTaskGetTickCount();
  uint32_t ultimo_salvar = millis();
  uint32_t eventos_salvos = 0;  // eventos que já provocaram gravação na NVS
  uint32_t ultimo_hist = 0;
  bool primeira = true;

  for (;;) {
    vTaskDelayUntil(&proximo, pdMS_TO_TICKS(PERIODO_LEITURA_MS));
    esp_task_wdt_reset();
    const float dt = PERIODO_LEITURA_MS / 1000.0f;
    Leitura l = medir();

    Trava t;
    leitura = l;
    if (primeira) {
      primeira = false;
      rede.iniciar(l.vin >= LimitesRede().v_presente);
      if (!(rtc_magico == kMagico) && l.ina_ok && contador.energiaWh() <= 0) {
        contador.iniciarPorTensao(l.vbat);
      }
    }

    // Rede
    Evento er = rede.atualizar(l.vin, dt);
    if (er == Evento::Queda) eventos |= EV_QUEDA;
    if (er == Evento::Volta) eventos |= EV_VOLTA;

    // Pedidos de teste vindos do MQTT
    if (pedido_cancelar) {
      pedido_cancelar = false;
      if (teste.ativo()) {
        teste.cancelar();
        eventos |= EV_TESTE_FIM;
      }
    }
    if (pedido_zerar) {
      pedido_zerar = false;
      contador.zerar(l.ina_ok && !teste.ativo() ? l.vbat : 0.0f);
      media.limpar();
      potencia_ref_w = 0;
      apagarContadorNvs();
      eventos |= EV_ALERTA;  // publica o estado novo (o alerta trocar_celulas some)
    }
    if (pedido_teste_s) {
      const char* r = l.ina_ok ? teste.iniciar(pedido_teste_s, rede.presente(), l.vbat, contador.percentual())
                               : "sem_medidor";
      strlcpy(ultima_recusa, r, sizeof(ultima_recusa));
      eventos |= *r ? EV_ALERTA : EV_TESTE_INICIO;
      pedido_teste_s = 0;
    }

    if (!l.ina_ok && rede.presente() && !chave.ligada()) {
      // Sem medição não há como confirmar 12,8 V, mas com a rede presente a
      // carga está no buck: religa em vez de deixar a câmera/AP sem energia.
      chave.restaurar(false);
      eventos |= EV_RELIGA;
    }
    if (l.ina_ok) {
      // Corte da saída. Sem leitura válida do INA226 não há decisão de corte
      // (a saída fica como está; o BMS continua protegendo).
      Evento ec = chave.atualizar(l.vbat, rede.presente(), dt, l.ibat);
      if (ec == Evento::Corte) {
        contador.registrarCorte();
        eventos |= EV_CORTE;
        if (teste.ativo()) {
          teste.cancelar();
          eventos |= EV_TESTE_FIM;
        }
      }
      if (ec == Evento::Religamento) eventos |= EV_RELIGA;

      if (contador.atualizar(l.vbat, l.ibat, dt, carregador_habilitado)) eventos |= EV_CHEIA;

      // Potência de descarga para a autonomia (só quando a carga está na bateria)
      if (l.ibat < -0.02f) {
        media.adicionar(l.vbat * -l.ibat);
        if (media.amostras() >= 60) potencia_ref_w = media.media();
      } else if (rede.presente() && !teste.ativo() && media.amostras() > 0) {
        media.limpar();  // nova queda começa uma janela nova; potencia_ref_w guarda a última
      }
    }

    // Teste de autonomia fora do bloco do INA226: se o medidor falhar, o teste
    // termina (e o buck volta) em vez de ficar parado com o buck desligado.
    if (teste.ativo()) {
      if (!l.ina_ok) {
        teste.falhaMedidor();
        eventos |= EV_TESTE_FIM;
      } else {
        float reserva_pct = contador.params().reserva_frac * 100.0f;
        if (teste.atualizar(dt, l.vbat, l.ibat, contador.percentual(), rede.presente(), reserva_pct)) {
          eventos |= EV_TESTE_FIM;
        }
      }
    }

    // Carga: temperatura dentro de 0-45 °C e fora do teste de autonomia.
    // (O BQ24650 tem o próprio NTC e também corta fora da janela.)
    temperatura.atualizar(l.temp_c);
    carregador_habilitado = temperatura.cargaPermitida() && !teste.ativo();
    aplicarCarregador(carregador_habilitado);
    aplicarBuck(!teste.ativo());
    aplicarSaida(chave.ligada());

    if (alertas.atualizar(contador.percentual(), temperatura, chave.ligada(), contador.capacidadeMedidaWh(),
                          contador.params().capacidade_wh)) {
      eventos |= EV_ALERTA;
    }

    // LEDs: verde aceso com rede, piscando na bateria; vermelho com alerta.
    bool pisca = (millis() / 1000) & 1;
    digitalWrite(PIN_LED_VERDE, rede.presente() ? HIGH : (pisca ? HIGH : LOW));
    const Alertas& a = alertas.atual();
    digitalWrite(PIN_LED_VERMELHO,
                 (a.bateria_baixa || a.temperatura_alta || a.saida_cortada || a.trocar_celulas || a.sensor_temp ||
                  !l.ina_ok) ? HIGH : LOW);

    // Persistência
    rtc_magico = kMagico;
    rtc_energia = contador.energiaWh();
    rtc_calibrado = contador.calibrado();
    rtc_cortada = !chave.ligada();
    rtc_wh_desde_cheio = contador.whDesdeCheio();
    rtc_cap_medida = contador.capacidadeMedidaWh();
    uint32_t agora = millis();
    // Grava a cada 10 min e uma vez por evento importante (os bits de evento
    // ficam ligados até a publicação; sem broker, não regravar a cada 1 s).
    const uint32_t importantes = eventos & (EV_CORTE | EV_CHEIA | EV_QUEDA);
    eventos_salvos &= importantes;
    if (agora - ultimo_salvar >= PERIODO_SALVAR_MS || (importantes & ~eventos_salvos)) {
      ultimo_salvar = agora;
      eventos_salvos = importantes;
      salvarNvs();
    }
    if (agora - ultimo_hist >= PERIODO_HISTORICO_MS || historico.tamanho() == 0) {
      ultimo_hist = agora;
      historico.adicionar(l.ina_ok ? l.vbat : NAN, contador.percentual(), rede.presente());
    }
  }
}

// ------------------------------------------------------------ JSON
static int autonomiaAtual(float* potencia_usada) {
  float p = media.amostras() >= 60 ? media.media() : potencia_ref_w;
  if (potencia_usada) *potencia_usada = p;
  float reserva = contador.params().capacidade_wh * contador.params().reserva_frac;
  return autonomiaMinutos(contador.energiaWh(), reserva, p);
}

static void montarEstado(JsonDocument& doc) {
  // chamar com a trava
  doc["id"] = iot.id();
  doc["fw"] = VERSAO_FW;
  doc["rede"] = rede.presente();
  if (leitura.ina_ok) {
    doc["bateria_v"] = roundf(leitura.vbat * 100) / 100;
    doc["corrente_a"] = roundf(leitura.ibat * 100) / 100;
  } else {
    doc["bateria_v"] = nullptr;
    doc["corrente_a"] = nullptr;
  }
  doc["bateria_pct"] = (int)roundf(contador.percentual());
  float carga = (leitura.ina_ok && leitura.ibat < 0) ? leitura.vbat * -leitura.ibat : 0;
  doc["carga_w"] = roundf(carga * 10) / 10;  // potência tirada da bateria
  if (isnan(leitura.temp_c)) doc["temp_c"] = nullptr;
  else doc["temp_c"] = roundf(leitura.temp_c * 10) / 10;
  float p_usada = 0;
  int aut = autonomiaAtual(&p_usada);
  if (aut < 0) doc["autonomia_min"] = nullptr;
  else doc["autonomia_min"] = aut;
  doc["potencia_ref_w"] = roundf(p_usada * 10) / 10;
  if (leitura.ina_ok) doc["bateria_w"] = roundf(leitura.vbat * leitura.ibat * 10) / 10;  // < 0 descarregando
  else doc["bateria_w"] = nullptr;
  const ParamsBateria& pb = contador.params();
  doc["capacidade_nominal_wh"] = roundf(pb.capacidade_wh * 10) / 10;
  doc["reserva_wh"] = roundf(pb.capacidade_wh * pb.reserva_frac * 10) / 10;
  doc["uptime_s"] = (uint32_t)(millis() / 1000UL);
  if (WiFi.status() == WL_CONNECTED) doc["rssi_dbm"] = WiFi.RSSI();
  else doc["rssi_dbm"] = nullptr;
  doc["heap_livre_b"] = ESP.getFreeHeap();
  doc["saida"] = chave.ligada();
  doc["carregador"] = carregador_habilitado;
  doc["vin_v"] = roundf(leitura.vin * 10) / 10;
  doc["energia_wh"] = roundf(contador.energiaWh() * 100) / 100;
  doc["calibrado"] = contador.calibrado();
  if (contador.capacidadeMedidaWh() > 0) doc["capacidade_medida_wh"] = roundf(contador.capacidadeMedidaWh() * 10) / 10;
  doc["wh_carregados"] = roundf(contador.whCarregados() * 10) / 10;
  doc["wh_descarregados"] = roundf(contador.whDescarregados() * 10) / 10;
  JsonObject t = doc["teste"].to<JsonObject>();
  t["ativo"] = teste.ativo();
  if (teste.ativo()) {
    t["decorrido_s"] = (int)teste.decorrido();
    t["duracao_s"] = teste.duracao();
  }
  const Alertas& a = alertas.atual();
  JsonObject al = doc["alertas"].to<JsonObject>();
  al["bateria_baixa"] = a.bateria_baixa;
  al["temperatura_alta"] = a.temperatura_alta;
  al["saida_cortada"] = a.saida_cortada;
  al["trocar_celulas"] = a.trocar_celulas;
  al["sensor_temperatura"] = a.sensor_temp;
  al["medidor"] = !leitura.ina_ok;
  al["sobrecorrente"] = leitura.sobrecorrente;
}

static void montarResultadoTeste(JsonDocument& doc) {
  const ResultadoTeste& r = teste.resultado();
  JsonObject o = doc["resultado_teste"].to<JsonObject>();
  o["valido"] = r.valido;
  o["motivo_fim"] = r.motivo_fim;
  o["duracao_s"] = (int)r.duracao_s;
  o["wh_consumidos"] = roundf(r.wh_consumidos * 100) / 100;
  o["potencia_media_w"] = roundf(r.potencia_media_w * 10) / 10;
  o["v_inicial"] = r.v_inicial;
  o["v_final"] = r.v_final;
  o["pct_inicial"] = (int)roundf(r.pct_inicial);
  o["pct_final"] = (int)roundf(r.pct_final);
  if (r.autonomia_projetada_min >= 0) o["autonomia_projetada_min"] = r.autonomia_projetada_min;
}

// ------------------------------------------------------------ comandos MQTT
// {"cmd":"teste_autonomia","minutos":30} | {"cmd":"cancelar_teste"}
// {"cmd":"publicar"} | {"cmd":"reiniciar"} | {"cmd":"zerar_contador"}
static volatile bool pedido_publicar = false;

static void aoComando(JsonDocument& doc) {
  const char* cmd = doc["cmd"] | "";
  if (!strcmp(cmd, "teste_autonomia")) {
    uint32_t min = doc["minutos"] | 30;
    pedido_teste_s = min * 60UL;
  } else if (!strcmp(cmd, "cancelar_teste")) {
    pedido_cancelar = true;
  } else if (!strcmp(cmd, "zerar_contador")) {
    pedido_zerar = true;
  } else if (!strcmp(cmd, "publicar")) {
    pedido_publicar = true;
  } else if (!strcmp(cmd, "reiniciar")) {
    {
      Trava t;
      salvarNvs();
    }
    ESP.restart();
  }
}

// ------------------------------------------------------------ página local
static void rotaEstado() {
  JsonDocument doc;
  {
    Trava t;
    montarEstado(doc);
  }
  String s;
  serializeJson(doc, s);
  servidor.send(200, "application/json", s);
}

// Formato compacto (24 h, 1 440 pontos): listas paralelas em vez de um objeto por
// ponto, para caber no heap. v em V (0 = sem leitura), pct em %, rede 1 ou 0.
// O último ponto é o mais novo; `passo_s` é o intervalo entre eles.
static void rotaHistorico() {
  String s;
  s.reserve(HistoricoCircular::kCapacidade * 12);
  String v, pct, rede;
  v.reserve(HistoricoCircular::kCapacidade * 6);
  pct.reserve(HistoricoCircular::kCapacidade * 4);
  rede.reserve(HistoricoCircular::kCapacidade * 2);
  {
    Trava t;
    const size_t n = historico.tamanho();
    for (size_t k = 0; k < n; k++) {
      const PontoHistorico p = historico.ponto(k);
      if (k) {
        v += ',';
        pct += ',';
        rede += ',';
      }
      if (p.v_cv == HistoricoCircular::kVInvalida) v += '0';
      else v += String(p.v_cv / 100.0f, 2);
      pct += String((unsigned)p.pct);
      rede += p.rede ? '1' : '0';
    }
  }
  s += "{\"passo_s\":" + String(PERIODO_HISTORICO_MS / 1000UL) + ",\"v\":[" + v + "],\"pct\":[" + pct +
       "],\"rede\":[" + rede + "]}";
  servidor.send(200, "application/json", s);
}

// ------------------------------------------------------------ setup / loop
void setup() {
  // Primeiro os pinos de potência, no estado seguro: saída ligada, buck ligado,
  // carga desligada até a primeira leitura de temperatura.
  pinMode(PIN_CARGA_DESL, OUTPUT);
  aplicarCarregador(false);
  pinMode(PIN_BUCK_DESL, OUTPUT);
  aplicarBuck(true);
  ledcAttach(PIN_SAIDA_PWM, PWM_SAIDA_HZ, 8);
  aplicarSaida(true);
  pinMode(PIN_LED_VERDE, OUTPUT);
  pinMode(PIN_LED_VERMELHO, OUTPUT);
  pinMode(PIN_INA_ALERT, INPUT);  // pull-up de 10k na placa
  analogSetPinAttenuation(PIN_VIN, ADC_11db);
  analogSetPinAttenuation(PIN_NTC, ADC_11db);

  Serial.begin(115200);
  mtx = xSemaphoreCreateMutex();

  // Estado salvo: RTC (reset por travamento) tem prioridade sobre a NVS.
  prefs.begin("nobreak", false);
  potencia_ref_w = prefs.getFloat("pot_ref", 0);
  // O corte restaurado só chega ao pino no fim do primeiro ciclo completo da
  // tarefa de controle: se ela travar logo no início (I2C preso, por exemplo),
  // o watchdog reinicia com a saída ligada, sem prender a saída cortada.
  if (rtc_magico == kMagico) {
    contador.iniciar(rtc_energia, rtc_calibrado, rtc_wh_desde_cheio, rtc_cap_medida);
    chave.restaurar(rtc_cortada);
  } else if (prefs.isKey("energia")) {
    contador.iniciar(prefs.getFloat("energia", 0), prefs.getBool("calibrado", false),
                     prefs.getFloat("desde_cheio", -1.0f), prefs.getFloat("cap_medida", 0));
  }

  Wire.begin(PIN_SDA, PIN_SCL);
  if (ina.begin()) {
    ina.setMaxCurrentShunt(CORRENTE_MAX_A, SHUNT_OHM);
    ina.setAverage(INA226_64_SAMPLES);
    // ALERT: tensão de shunt abaixo de -60 mV = descarga acima de 6 A.
    ina.setAlertRegister(INA226_SHUNT_UNDER_VOLTAGE);
    ina.setAlertLimit((uint16_t)(int16_t)(-CORRENTE_ALERTA_A * SHUNT_OHM / 2.5e-6f));
  } else {
    Serial.println("[nobreak] INA226 não respondeu");
  }

  // Watchdog: a tarefa de controle precisa dar sinal a cada 10 s.
  esp_task_wdt_config_t wdt = {};
  wdt.timeout_ms = WDT_TIMEOUT_MS;
  wdt.trigger_panic = true;
  if (esp_task_wdt_reconfigure(&wdt) != ESP_OK) esp_task_wdt_init(&wdt);
  xTaskCreate(tarefaControle, "controle", 4096, nullptr, 5, nullptr);

  iot.aoReceberComando(aoComando);
  iot.begin();

  servidor.on("/", []() { servidor.send_P(200, "text/html; charset=utf-8", PAGINA_HTML); });
  servidor.on("/api/estado", rotaEstado);
  servidor.on("/api/historico", rotaHistorico);
  servidor.begin();
}

void loop() {
  // Saída cortada e sem rede: Wi-Fi desligado (o consumo do rádio sairia da
  // reserva de 10 %). Volta sozinho quando a rede volta (iot.loop reconecta).
  static bool wifi_desligado = false;
  bool economia;
  {
    Trava t;
    economia = modoEconomia(chave.ligada(), rede.presente());
  }
  if (economia) {
    if (!wifi_desligado) {
      WiFi.disconnect(true);
      WiFi.mode(WIFI_OFF);
      wifi_desligado = true;
    }
    delay(500);
    return;
  }
  wifi_desligado = false;

  iot.loop();
  servidor.handleClient();

  // Sem broker, os eventos ficam acumulados nos bits e saem na reconexão.
  if (!iot.conectado()) {
    delay(10);
    return;
  }
  uint32_t ev;
  bool deve;
  JsonDocument doc;
  {
    Trava t;
    ev = eventos;
    deve = politica.devePublicar(millis(), rede.presente(), ev != 0 || pedido_publicar);
    if (deve) {
      montarEstado(doc);
      if (ev & EV_TESTE_FIM) montarResultadoTeste(doc);
      if (*ultima_recusa) doc["teste_recusado"] = ultima_recusa;
    }
  }
  if (deve) {
    // Eventos acumulados no mesmo ciclo vão juntos na lista.
    JsonArray lista = doc["eventos"].to<JsonArray>();
    if (ev & EV_QUEDA) lista.add("queda");
    if (ev & EV_VOLTA) lista.add("volta");
    if (ev & EV_CORTE) lista.add("corte");
    if (ev & EV_RELIGA) lista.add("religamento");
    if (ev & EV_ALERTA) lista.add("alerta");
    if (ev & EV_TESTE_INICIO) lista.add("teste_inicio");
    if (ev & EV_TESTE_FIM) lista.add("teste_fim");
    if (ev & EV_CHEIA) lista.add("carga_completa");
    if (iot.publicarTelemetria(doc)) {
      Trava t;
      eventos &= ~ev;  // só apaga o que foi publicado
      ultima_recusa[0] = '\0';
      pedido_publicar = false;
      politica.publicado(millis());
    }
  }
  delay(10);
}
