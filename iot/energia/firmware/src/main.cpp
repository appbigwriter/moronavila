// Medidor de energia MoronaVila (placa concentradora rev. A): ESP32-C3 + 1 a 8 PZEM-016.
//
// - lê cada PZEM a cada 10 s pelo RS485 (Modbus RTU, 9600 8N1);
// - soma o total acumulado de cada canal (nunca diminui; ver lib/medidor_logica/acumulado.h);
// - a cada 5 min (e logo ao ligar e ao reconectar) grava o estado no LittleFS e põe um
//   registro na fila de 7 dias; a fila é enviada ao broker MQTT local em ordem;
// - página local com senha e /api/leituras; configuração por AP no primeiro uso.
//
// Contrato MQTT (iot/_comum/medicao-por-unidade.md):
//   moronavila/energia/<id>/telemetria  {"canais":[{"canal":1,"acumulado":1234.567,...}],"ts":"...-03:00"}
//   moronavila/energia/<id>/estado      "online" / "offline" (retain, LWT)
//   moronavila/energia/<id>/cmd         {"cmd":"reiniciar"} | {"cmd":"publicar"}
#include <Arduino.h>
#include <ArduinoJson.h>
#include <DNSServer.h>
#include <PubSubClient.h>
#include <WebServer.h>
#include <WiFi.h>
#include <time.h>

#include <acumulado.h>
#include <barramento.h>
#include <config.h>
#include <fila.h>
#include <hora.h>
#include <mapa.h>
#include <pagina.h>
#include <persistencia.h>
#include <pinos.h>

#ifndef MORONA_DISPOSITIVO
#define MORONA_DISPOSITIVO "energia"
#endif
#ifndef MEDIDOR_VERSAO
#define MEDIDOR_VERSAO "0.1.0"
#endif
#ifndef MEDIDOR_AP_SENHA
#define MEDIDOR_AP_SENHA "moronavila"  // senha do AP de configuração (8+ caracteres)
#endif

namespace {

constexpr uint32_t INTERVALO_LEITURA_MS = 10UL * 1000UL;
constexpr uint32_t INTERVALO_ENVIO_MS = 5UL * 60UL * 1000UL;
constexpr uint32_t INTERVALO_MQTT_MS = 5000;
constexpr uint32_t BOTAO_AP_MS = 5000;            // segurar BOOT 5 s = modo configuração
constexpr uint32_t AP_TEMPO_MAX_MS = 15UL * 60UL * 1000UL;  // AP sem uso volta ao normal
constexpr uint8_t ENVIOS_POR_VOLTA = 10;          // não trava o loop esvaziando a fila

Config cfg;
persistencia::Estado estado;
persistencia::ArquivoFila arquivoFila("/fila.bin");
fila::Fila filaEnvio(arquivoFila, fila::CAPACIDADE_7_DIAS);
CanalAoVivo vivo[mapa::N_CANAIS];
uint32_t ultimaLeituraOkMs[mapa::N_CANAIS] = {0};

BarramentoPzem barramento;
WebServer servidor(80);
DNSServer dns;
WiFiClient rede;
PubSubClient mqtt(rede);

Situacao sit;
Acoes acoes;

String topicoBase;
uint32_t ultimaLeituraMs = 0;
uint32_t ultimoRegistroMs = 0;
uint32_t ultimaTentativaMqttMs = 0;
uint32_t inicioApMs = 0;
uint32_t botaoDesdeMs = 0;
bool primeiroCicloLido = false;
bool registrarAgora = false;
bool estadoGravadoUmaVez = false;

String idPlaca() {
  uint64_t mac = ESP.getEfuseMac();
  char buf[8];
  snprintf(buf, sizeof(buf), "%06lX", static_cast<unsigned long>((mac >> 24) & 0xFFFFFF));
  return String(buf);
}

uint32_t agoraEpoch() {
  time_t t = time(nullptr);
  return t > 0 ? static_cast<uint32_t>(t) : 0;
}

// ------------------------------------------------------------------ leitura dos PZEM

void lerCanais() {
  bool algumErro = false;
  const uint32_t agoraMs = millis();
  for (uint8_t i = 0; i < mapa::N_CANAIS; i++) {
    const uint8_t end = cfg.enderecos[i];
    if (end == 0) continue;
    CanalAoVivo& v = vivo[i];
    pzem::Leitura l{};
    v.erro = barramento.ler(end, l);
    if (v.erro != pzem::Erro::OK) {
      v.ok = false;
      v.falhas++;
      algumErro = true;
      continue;
    }
    // tempo desde a última leitura boa deste canal; depois de religar, usa a hora gravada
    uint32_t segundos = acumulado::SEM_TEMPO;
    if (ultimaLeituraOkMs[i] != 0) {
      segundos = (agoraMs - ultimaLeituraOkMs[i]) / 1000UL;
    } else if (hora::horaValida(estado.epochGravacao) && hora::horaValida(agoraEpoch()) &&
               agoraEpoch() >= estado.epochGravacao) {
      segundos = agoraEpoch() - estado.epochGravacao;
    }
    acumulado::Evento ev = acumulado::atualizar(estado.canais[i], l.energiaWh, segundos);
    if (ev == acumulado::Evento::CONTADOR_ZEROU || ev == acumulado::Evento::SALTO_DESCARTADO) {
      Serial.printf("[canal %u] %s (contador %lu Wh)\n", i + 1, acumulado::nomeEvento(ev),
                    static_cast<unsigned long>(l.energiaWh));
    }
    v.ok = true;
    v.leitura = l;
    v.lidoEmMs = agoraMs;
    ultimaLeituraOkMs[i] = agoraMs;
  }
  digitalWrite(pinos::LED_ERRO, algumErro ? HIGH : LOW);
}

// ------------------------------------------------------------------ fila e MQTT

void registrar() {
  fila::Registro r{};
  r.ts = hora::horaValida(agoraEpoch()) ? agoraEpoch() : 0;
  r.ativos = mapa::ativos(cfg.enderecos);
  for (uint8_t i = 0; i < mapa::N_CANAIS; i++) r.wh[i] = estado.canais[i].totalWh;
  estado.epochGravacao = r.ts;
  if (!persistencia::gravarEstado(estado)) Serial.println("[estado] falha ao gravar");
  estadoGravadoUmaVez = true;
  if (!filaEnvio.inserir(r)) Serial.println("[fila] falha ao gravar");
  ultimoRegistroMs = millis();
}

bool publicar(const fila::Registro& r, bool aoVivo) {
  JsonDocument doc;
  JsonArray canais = doc["canais"].to<JsonArray>();
  for (uint8_t i = 0; i < mapa::N_CANAIS; i++) {
    if (!(r.ativos & (1u << i))) continue;
    JsonObject c = canais.add<JsonObject>();
    c["canal"] = i + 1;
    c["acumulado"] = serialized(String(static_cast<double>(r.wh[i]) / 1000.0, 3));
    if (aoVivo && vivo[i].ok) {
      c["v"] = serialized(String(vivo[i].leitura.tensao, 1));
      c["a"] = serialized(String(vivo[i].leitura.corrente, 3));
      c["w"] = serialized(String(vivo[i].leitura.potencia, 1));
      c["fp"] = serialized(String(vivo[i].leitura.fatorPotencia, 2));
    }
  }
  char ts[32];
  if (hora::formatarBrasilia(r.ts, ts, sizeof(ts))) {
    doc["ts"] = ts;
  } else {
    doc["ts"] = nullptr;  // placa sem hora: o agente usa a hora de chegada
  }
  if (!aoVivo) doc["reenvio"] = true;
  String payload;
  serializeJson(doc, payload);
  return mqtt.publish((topicoBase + "telemetria").c_str(), payload.c_str());
}

void esvaziarFila() {
  for (uint8_t n = 0; n < ENVIOS_POR_VOLTA && mqtt.connected() && !filaEnvio.vazia(); n++) {
    fila::Registro r{};
    if (!filaEnvio.frente(r)) return;
    const bool aoVivo = filaEnvio.tamanho() == 1;  // o mais recente leva V, A, W, FP
    if (!publicar(r, aoVivo)) return;
    filaEnvio.remover();
    sit.ultimoEnvioEpoch = r.ts;
    sit.ultimoEnvioMs = millis();
  }
}

void aoReceberComando(char* topico, byte* payload, unsigned int len) {
  (void)topico;
  JsonDocument doc;
  if (deserializeJson(doc, payload, len)) return;
  const char* cmd = doc["cmd"] | "";
  if (strcmp(cmd, "reiniciar") == 0) {
    registrar();
    delay(200);
    ESP.restart();
  } else if (strcmp(cmd, "publicar") == 0) {
    registrarAgora = true;
  }
}

void manterMqtt() {
  if (WiFi.status() != WL_CONNECTED) return;
  if (mqtt.connected()) {
    mqtt.loop();
    return;
  }
  if (millis() - ultimaTentativaMqttMs < INTERVALO_MQTT_MS) return;
  ultimaTentativaMqttMs = millis();
  const String clientId = String(MORONA_DISPOSITIVO) + "-" + sit.id;
  const String tEstado = topicoBase + "estado";
  if (mqtt.connect(clientId.c_str(), cfg.mqttUsuario.c_str(), cfg.mqttSenha.c_str(), tEstado.c_str(), 1, true,
                   "offline")) {
    mqtt.publish(tEstado.c_str(), "online", true);
    mqtt.subscribe((topicoBase + "cmd").c_str(), 1);
    registrarAgora = primeiroCicloLido;  // envio imediato ao voltar a rede
    Serial.println("[mqtt] conectado");
  }
}

// ------------------------------------------------------------------ modos

void iniciarModoAp() {
  sit.modoAp = true;
  const String ssid = String("MoronaVila-medidor-") + sit.id.substring(2);
  WiFi.mode(WIFI_AP);
  WiFi.softAP(ssid.c_str(), MEDIDOR_AP_SENHA);
  dns.start(53, "*", WiFi.softAPIP());
  inicioApMs = millis();
  Serial.printf("[ap] rede %s, abrir http://%s/config\n", ssid.c_str(), WiFi.softAPIP().toString().c_str());
}

void iniciarModoNormal() {
  WiFi.mode(WIFI_STA);
  WiFi.setHostname((String("medidor-energia-") + sit.id).c_str());
  WiFi.setAutoReconnect(true);
  WiFi.begin(cfg.wifiSsid.c_str(), cfg.wifiSenha.c_str());
  configTzTime("<-03>3", cfg.ntp.c_str());
  mqtt.setServer(cfg.mqttHost.c_str(), cfg.mqttPorta);
  mqtt.setBufferSize(1024);
  mqtt.setCallback(aoReceberComando);
}

void verificarBotao() {
  if (digitalRead(pinos::BOTAO_BOOT) == LOW) {
    if (botaoDesdeMs == 0) botaoDesdeMs = millis();
    if (!sit.modoAp && millis() - botaoDesdeMs > BOTAO_AP_MS) {
      registrar();
      mqtt.disconnect();
      WiFi.disconnect(true);
      iniciarModoAp();
    }
  } else {
    botaoDesdeMs = 0;
  }
}

void atualizarLedOk() {
  if (sit.modoAp) {
    digitalWrite(pinos::LED_OK, (millis() / 250) % 2);  // pisca rápido: modo configuração
  } else if (mqtt.connected()) {
    digitalWrite(pinos::LED_OK, HIGH);
  } else {
    digitalWrite(pinos::LED_OK, (millis() / 1000) % 2);  // pisca lento: sem broker
  }
}

}  // namespace

void setup() {
  Serial.begin(115200);
  pinMode(pinos::LED_OK, OUTPUT);
  pinMode(pinos::LED_ERRO, OUTPUT);
  pinMode(pinos::BOTAO_BOOT, INPUT_PULLUP);
  pinMode(pinos::REDE_PRESENTE, INPUT);

  sit.id = idPlaca();
  sit.versao = MEDIDOR_VERSAO;
  sit.cfg = &cfg;
  sit.estado = &estado;
  sit.vivo = vivo;
  sit.fila = &filaEnvio;
  topicoBase = String("moronavila/") + MORONA_DISPOSITIVO + "/" + sit.id + "/";

  cfg.carregar();
  if (!persistencia::iniciar()) Serial.println("[fs] LittleFS falhou");
  if (!persistencia::lerEstado(estado)) Serial.println("[estado] sem estado gravado: comecando do zero");
  filaEnvio.iniciar();

  barramento.begin(Serial1, pinos::RS485_RX, pinos::RS485_TX, pinos::RS485_DE_RE);

  acoes.salvarEReiniciar = [](const Config& novo) {
    // PZEM trocado em algum canal: mantém o total, refaz a base
    for (uint8_t i = 0; i < mapa::N_CANAIS; i++) {
      if (novo.enderecos[i] != cfg.enderecos[i]) acumulado::novaBase(estado.canais[i]);
    }
    persistencia::gravarEstado(estado);
    novo.salvar();
    ESP.restart();
  };
  acoes.reiniciar = []() {
    if (estadoGravadoUmaVez || primeiroCicloLido) persistencia::gravarEstado(estado);
    ESP.restart();
  };
  acoes.trocarEndereco = [](uint8_t novo) { return barramento.trocarEndereco(novo); };

  const bool botaoNoBoot = digitalRead(pinos::BOTAO_BOOT) == LOW;
  if (!cfg.completa() || botaoNoBoot) {
    iniciarModoAp();
  } else {
    iniciarModoNormal();
  }
  iniciarPagina(servidor, sit, acoes);
  Serial.printf("[medidor] %s firmware %s, %u canais\n", sit.id.c_str(), MEDIDOR_VERSAO,
                static_cast<unsigned>(__builtin_popcount(mapa::ativos(cfg.enderecos))));
}

void loop() {
  servidor.handleClient();
  verificarBotao();
  atualizarLedOk();
  sit.redePresente = digitalRead(pinos::REDE_PRESENTE) == HIGH;

  if (sit.modoAp) {
    dns.processNextRequest();
    // AP aberto por engano (ex.: queda do Wi-Fi da casa no boot): volta sozinho
    if (cfg.completa() && millis() - inicioApMs > AP_TEMPO_MAX_MS) ESP.restart();
    return;
  }

  manterMqtt();
  sit.mqttConectado = mqtt.connected();

  if (!primeiroCicloLido || millis() - ultimaLeituraMs >= INTERVALO_LEITURA_MS) {
    ultimaLeituraMs = millis();
    lerCanais();
    if (!primeiroCicloLido) {
      primeiroCicloLido = true;
      registrarAgora = true;  // envio imediato ao ligar
    }
  }

  if (registrarAgora || millis() - ultimoRegistroMs >= INTERVALO_ENVIO_MS) {
    registrarAgora = false;
    registrar();
  }
  esvaziarFila();
}
