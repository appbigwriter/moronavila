// Medidor de consumo de agua MoronaVila (rev. A)
// ESP32-C3-WROOM-02U, 1 a 8 hidrometros comuns de 3/4", cada um com um modulo
// TCRT5000 + LM393 lendo a estrela do indicador de vazamento.
//
// - Conta pulsos por interrupcao, com filtro de estabilidade (padrao 3 ms,
//   configuravel), suficiente para a estrela a ~30 L/min.
// - Fator "pulsos por litro" decimal por canal, com modo de calibracao pela
//   pagina local (volume conhecido).
// - Total acumulado por canal em microlitros, gravado na NVS.
// - Sem 5 V (bateria 18650): Wi-Fi desligado, sono leve, acorda a cada borda
//   de pulso (wake por nivel no GPIO) e quando os 5 V voltam. Os sensores
//   continuam acesos (~15-20 mA cada): ver a autonomia em docs/projeto-placa.md.
// - Com 5 V: MQTT no broker local a cada 5 min (fila em LittleFS se o broker
//   estiver fora), pagina local com senha e /api/leituras.
// - Alerta de vazao continua de madrugada (precisa de hora certa via NTP).
//
// Pinagem: docs/projeto-placa.md e hardware/agua.py (GPIO8 = 5 V presente,
// GPIO2 = liga o divisor da bateria).

#include <Arduino.h>
#include <ArduinoJson.h>
#include <DNSServer.h>
#include <PubSubClient.h>
#include <WebServer.h>
#include <WiFi.h>
#include <driver/gpio.h>
#include <esp_sleep.h>
#include <esp_timer.h>
#include <soc/gpio_reg.h>
#include <time.h>

#include <AguaConfig.h>
#include <AguaFila.h>
#include <AguaLogica.h>
#include <AguaWeb.h>

#ifndef MORONA_DISPOSITIVO
#define MORONA_DISPOSITIVO "agua-consumo"
#endif

using namespace agua;

static const char* FIRMWARE = "0.1.0-revA";

// ---------------------------------------------------------------- pinos
static DRAM_ATTR const uint8_t PINO_CANAL[MAX_CANAIS] = {0, 1, 3, 5, 6, 7, 10, 20};
static const uint8_t PINO_ADC_BAT = 4;
static const uint8_t PINO_BAT_EN = 2;
static const uint8_t PINO_DET_5V = 8;
static const uint8_t PINO_BOOT = 9;
static const uint8_t PINO_LED = 21;
// DO do LM393 vai a 0 com a ponta da estrela sob o sensor; o 74HC14 inverte.
// Conta-se um pulso por ponta (borda de subida no GPIO).
static const bool NIVEL_ATIVO = true;

static const uint32_t ENVIO_MS = 5UL * 60UL * 1000UL;
static const uint32_t SONO_TIMER_US = 60UL * 1000000UL;
static const uint32_t AP_TIMEOUT_MS = 15UL * 60UL * 1000UL;
static const uint32_t FALTA_5V_MS = 100;

// ---------------------------------------------------------------- estado
struct BordaIsr {
  volatile uint32_t seq;
  volatile uint8_t nivel;
  volatile uint64_t t_us;
};
static DRAM_ATTR BordaIsr g_isr[MAX_CANAIS];
static uint32_t g_seq_lido[MAX_CANAIS];

static Config cfg;
static Debounce deb[MAX_CANAIS];
static Acumulador acc[MAX_CANAIS];
static DetectorVazamento vaz[MAX_CANAIS];
static Calibracao cal[MAX_CANAIS];
static PoliticaGravacao gravacao;
static FilaLeituras fila;

static uint32_t pulsos_intervalo[MAX_CANAIS];
static double vazao_ultima[MAX_CANAIS];
static bool alerta_pendente[MAX_CANAIS];
static long intervalo_atual = -1;

static WiFiClient net;
static PubSubClient mqtt(net);
static WebServer web(80);
static DNSServer dns;
static PaginaLocal* pagina = nullptr;

static String id_placa;
static bool modo_ap = false;
static bool na_bateria = false;
static bool enviar_ao_conectar = true;
static uint32_t t_ultimo_envio = 0;
static uint32_t t_mqtt_tentativa = 0;
static uint32_t t_ap_inicio = 0;
static uint32_t t_sem_5v = 0;
static uint32_t t_boot_press = 0;
static String ultimo_envio_ts = "nunca";
static uint16_t bateria_mv_ultima = 0;

RTC_NOINIT_ATTR static uint32_t g_forcar_ap;
static const uint32_t MAGICO_AP = 0xA9A0C0F1;

// ---------------------------------------------------------------- utilidades
static inline uint32_t agora_ms() { return static_cast<uint32_t>(esp_timer_get_time() / 1000); }

static inline bool ler_canal(uint8_t i) { return (REG_READ(GPIO_IN_REG) >> PINO_CANAL[i]) & 1U; }

static void IRAM_ATTR isr_canal(void* arg) {
  uint32_t i = static_cast<uint32_t>(reinterpret_cast<uintptr_t>(arg));
  g_isr[i].nivel = static_cast<uint8_t>((REG_READ(GPIO_IN_REG) >> PINO_CANAL[i]) & 1U);
  g_isr[i].t_us = static_cast<uint64_t>(esp_timer_get_time());
  g_isr[i].seq = g_isr[i].seq + 1;
}

static bool tem_5v() { return digitalRead(PINO_DET_5V) == HIGH; }

static bool hora_certa() { return time(nullptr) > 1700000000; }

static String agora_iso() {
  if (!hora_certa()) return String();
  time_t t = time(nullptr);
  struct tm lt;
  localtime_r(&t, &lt);
  char buf[32];
  strftime(buf, sizeof(buf), "%Y-%m-%dT%H:%M:%S-03:00", &lt);
  return String(buf);
}

static String topico(const char* sufixo) {
  return String("moronavila/") + MORONA_DISPOSITIVO + "/" + id_placa + "/" + sufixo;
}

static void aplicar_config() {
  for (uint8_t i = 0; i < MAX_CANAIS; i++) {
    acc[i].configurar(cfg.pulsos_por_litro[i]);
    deb[i].configurar(cfg.debounce_ms ? cfg.debounce_ms : DEBOUNCE_MS);
    vaz[i].configurar(cfg.vazamento);
  }
}

// ---------------------------------------------------------------- bateria
static uint16_t medir_bateria() {
  digitalWrite(PINO_BAT_EN, HIGH);
  delay(30);  // divisor 50 k equivalente x 100 nF: 5 tau = 25 ms
  uint32_t soma = 0;
  for (int k = 0; k < 8; k++) soma += analogReadMilliVolts(PINO_ADC_BAT);
  digitalWrite(PINO_BAT_EN, LOW);
  bateria_mv_ultima = bateria_mv(static_cast<uint16_t>(soma / 8));
  return bateria_mv_ultima;
}

// ---------------------------------------------------------------- contagem
static void contar(uint8_t i) {
  acc[i].pulso();
  pulsos_intervalo[i]++;
  gravacao.pulso();
}

// Le as bordas guardadas pela interrupcao e confirma pulsos.
static void processar_bordas() {
  uint32_t agora = agora_ms();
  for (uint8_t i = 0; i < MAX_CANAIS; i++) {
    if (!cfg.canal_ativo(i)) continue;
    uint32_t seq = g_isr[i].seq;
    if (seq != g_seq_lido[i]) {
      uint8_t nivel;
      uint64_t t_us;
      do {  // leitura consistente sem desligar interrupcoes
        seq = g_isr[i].seq;
        nivel = g_isr[i].nivel;
        t_us = g_isr[i].t_us;
      } while (seq != g_isr[i].seq);
      g_seq_lido[i] = seq;
      deb[i].borda(nivel != 0, static_cast<uint32_t>(t_us / 1000));
    }
    if (deb[i].atualizar(agora)) contar(i);
  }
}

static void ligar_interrupcoes() {
  for (uint8_t i = 0; i < MAX_CANAIS; i++) {
    if (!cfg.canal_ativo(i)) continue;
    gpio_wakeup_disable(static_cast<gpio_num_t>(PINO_CANAL[i]));
    deb[i].reiniciar(ler_canal(i), agora_ms());
    g_seq_lido[i] = g_isr[i].seq;
    attachInterruptArg(PINO_CANAL[i], isr_canal, reinterpret_cast<void*>(static_cast<uintptr_t>(i)), CHANGE);
  }
}

static void desligar_interrupcoes() {
  for (uint8_t i = 0; i < MAX_CANAIS; i++) {
    if (cfg.canal_ativo(i)) detachInterrupt(PINO_CANAL[i]);
  }
}

// ---------------------------------------------------------------- vazamento
// Fecha o intervalo anterior quando o relogio entra num intervalo novo.
static void verificar_intervalo() {
  uint16_t passo = cfg.vazamento.intervalo_min ? cfg.vazamento.intervalo_min : 10;
  if (!hora_certa()) {
    // sem hora nao ha janela de madrugada; zera para nao acumular
    for (uint8_t i = 0; i < MAX_CANAIS; i++) pulsos_intervalo[i] = 0;
    intervalo_atual = -1;
    return;
  }
  time_t t = time(nullptr);
  long indice = static_cast<long>(t / 60 / passo);
  if (intervalo_atual < 0) {
    intervalo_atual = indice;
    return;
  }
  if (indice == intervalo_atual) return;
  struct tm lt;
  localtime_r(&t, &lt);
  uint16_t minuto = static_cast<uint16_t>(lt.tm_hour * 60 + lt.tm_min);
  for (uint8_t i = 0; i < MAX_CANAIS; i++) {
    if (!cfg.canal_ativo(i)) continue;
    vazao_ultima[i] = vazao_lpm(pulsos_intervalo[i], acc[i].pulsos_por_litro(), passo);
    if (vaz[i].registrar_intervalo(minuto, pulsos_intervalo[i])) alerta_pendente[i] = true;
    pulsos_intervalo[i] = 0;
  }
  intervalo_atual = indice;
}

// ---------------------------------------------------------------- telemetria
static void montar_telemetria(JsonDocument& doc, bool completo) {
  doc["id"] = id_placa;
  doc["nome"] = cfg.nome;
  String ts = agora_iso();
  if (ts.length()) doc["ts"] = ts;
  doc["uptime_s"] = agora_ms() / 1000;
  doc["energia"] = !na_bateria;
  doc["bateria_v"] = bateria_mv_ultima / 1000.0;
  doc["bateria_fraca"] = bateria_mv_ultima > 0 && bateria_fraca(bateria_mv_ultima);
  if (WiFi.isConnected()) doc["rssi"] = WiFi.RSSI();
  JsonArray canais = doc["canais"].to<JsonArray>();
  for (uint8_t i = 0; i < MAX_CANAIS; i++) {
    if (!cfg.canal_ativo(i)) continue;
    JsonObject c = canais.add<JsonObject>();
    c["canal"] = i + 1;
    c["acumulado"] = serialized(String(acc[i].litros(), 3));
    c["pulsos"] = acc[i].pulsos();
    c["vazao_lpm"] = serialized(String(vazao_ultima[i], 2));
    c["vazamento"] = vaz[i].em_alerta();
    if (completo) {
      c["pulsos_por_litro"] = acc[i].pulsos_por_litro();
      if (cal[i].ativa()) c["calibrando"] = cal[i].pulsos_desde_inicio(acc[i].pulsos());
    }
  }
  if (completo) {
    doc["firmware"] = FIRMWARE;
    doc["ultimo_envio"] = ultimo_envio_ts;
    doc["fila"] = fila.tamanho();
  }
}

static bool publicar(const char* sufixo, const String& payload) {
  if (!mqtt.connected()) return false;
  return mqtt.publish(topico(sufixo).c_str(), payload.c_str());
}

static void enviar_telemetria() {
  JsonDocument doc;
  montar_telemetria(doc, false);
  String s;
  serializeJson(doc, s);
  if (publicar("telemetria", s)) {
    ultimo_envio_ts = agora_iso();
    if (!ultimo_envio_ts.length()) ultimo_envio_ts = String("uptime ") + (agora_ms() / 1000) + " s";
  } else {
    fila.adicionar(s);
  }
  t_ultimo_envio = agora_ms();
  salvar_totais(acc, MAX_CANAIS);
  gravacao.gravou(agora_ms());
}

static void enviar_alertas() {
  if (!mqtt.connected()) return;
  for (uint8_t i = 0; i < MAX_CANAIS; i++) {
    if (!alerta_pendente[i]) continue;
    JsonDocument doc;
    doc["tipo"] = "vazamento";
    doc["canal"] = i + 1;
    doc["intervalos_seguidos"] = vaz[i].intervalos_seguidos();
    doc["intervalo_min"] = cfg.vazamento.intervalo_min;
    doc["acumulado"] = serialized(String(acc[i].litros(), 3));
    String ts = agora_iso();
    if (ts.length()) doc["ts"] = ts;
    String s;
    serializeJson(doc, s);
    if (publicar("alerta", s)) alerta_pendente[i] = false;
  }
}

static void ao_receber(char* topic, byte* payload, unsigned int len) {
  (void)topic;
  JsonDocument doc;
  if (deserializeJson(doc, payload, len)) return;
  const char* acao = doc["acao"] | "";
  if (strcmp(acao, "reiniciar") == 0) {
    salvar_totais(acc, MAX_CANAIS);
    ESP.restart();
  } else if (strcmp(acao, "publicar") == 0) {
    enviar_ao_conectar = true;
  }
}

// ---------------------------------------------------------------- calibracao
static String calibrar(uint8_t i, const String& acao, double litros) {
  String n = String(i + 1);
  if (!cfg.canal_ativo(i)) return "Canal " + n + " desativado.";
  if (acao == "iniciar") {
    cal[i].iniciar(acc[i].pulsos());
    return "Canal " + n + ": calibracao iniciada. Passe o volume conhecido e informe os litros.";
  }
  if (acao == "cancelar") {
    cal[i].cancelar();
    return "Canal " + n + ": calibracao cancelada.";
  }
  if (acao != "concluir") return "Acao invalida.";
  double ppl = 0.0;
  uint64_t contados = cal[i].pulsos_desde_inicio(acc[i].pulsos());
  switch (cal[i].concluir(acc[i].pulsos(), litros, ppl)) {
    case ResultadoCalibracao::OK:
      cfg.pulsos_por_litro[i] = ppl;
      salvar_config(cfg);
      aplicar_config();
      return "Canal " + n + ": " + String(static_cast<unsigned long>(contados)) + " pulsos em " +
             String(litros, 2) + " L = " + String(ppl, 3) + " pulsos por litro (gravado).";
    case ResultadoCalibracao::NAO_INICIADA:
      return "Canal " + n + ": calibracao nao iniciada.";
    case ResultadoCalibracao::VOLUME_INVALIDO:
      return "Canal " + n + ": informe o volume em litros.";
    case ResultadoCalibracao::POUCOS_PULSOS:
      return "Canal " + n + ": so " + String(static_cast<unsigned long>(contados)) +
             " pulsos; passe mais agua (minimo 20) e conclua de novo.";
    case ResultadoCalibracao::FATOR_INVALIDO:
      return "Canal " + n + ": fator fora da faixa; confira o sensor.";
  }
  return "";
}

// ---------------------------------------------------------------- rede
static void iniciar_rede() {
  WiFi.mode(WIFI_STA);
  WiFi.setHostname(cfg.nome.c_str());
  WiFi.setAutoReconnect(true);
  WiFi.begin(cfg.wifi_ssid.c_str(), cfg.wifi_senha.c_str());
  const String& ntp = cfg.ntp.length() ? cfg.ntp : cfg.mqtt_host;
  configTzTime("<-03>3", ntp.c_str());
  mqtt.setServer(cfg.mqtt_host.c_str(), cfg.mqtt_porta);
  mqtt.setBufferSize(1024);
  mqtt.setCallback(ao_receber);
}

static void manter_mqtt() {
  if (!WiFi.isConnected() || cfg.mqtt_host.length() == 0) return;
  if (mqtt.connected()) {
    mqtt.loop();
    return;
  }
  if (agora_ms() - t_mqtt_tentativa < 5000) return;
  t_mqtt_tentativa = agora_ms();
  String cid = String(MORONA_DISPOSITIVO) + "-" + id_placa;
  String est = topico("estado");
  bool ok = mqtt.connect(cid.c_str(), cfg.mqtt_usuario.c_str(), cfg.mqtt_senha.c_str(), est.c_str(), 1, true,
                         "offline");
  if (!ok) return;
  mqtt.publish(est.c_str(), "online", true);
  mqtt.subscribe(topico("cmd").c_str(), 1);
  size_t n = fila.esvaziar([](const String& l) { return publicar("telemetria", l); });
  if (n) Serial.printf("[agua] fila: %u leituras reenviadas\n", static_cast<unsigned>(n));
  enviar_ao_conectar = true;
}

static void iniciar_ap() {
  modo_ap = true;
  t_ap_inicio = agora_ms();
  String ssid = String("MoronaVila-medidor-") + id_placa.substring(2);
  WiFi.mode(WIFI_AP);
  WiFi.softAP(ssid.c_str(), cfg.web_senha.c_str());
  dns.start(53, "*", WiFi.softAPIP());
  Serial.printf("[agua] modo de configuracao: rede %s, http://%s\n", ssid.c_str(),
                WiFi.softAPIP().toString().c_str());
}

// ---------------------------------------------------------------- bateria (sono leve)
static void entrar_bateria() {
  na_bateria = true;
  desligar_interrupcoes();
  if (mqtt.connected()) mqtt.disconnect();
  web.stop();
  WiFi.disconnect(true);
  WiFi.mode(WIFI_OFF);
  digitalWrite(PINO_LED, LOW);
  salvar_totais(acc, MAX_CANAIS);
  gravacao.gravou(agora_ms());
  medir_bateria();
  for (uint8_t i = 0; i < MAX_CANAIS; i++) {
    if (cfg.canal_ativo(i)) deb[i].reiniciar(ler_canal(i), agora_ms());
  }
  Serial.println("[agua] sem 5 V: modo bateria");
}

static void sair_bateria() {
  na_bateria = false;
  gpio_wakeup_disable(static_cast<gpio_num_t>(PINO_DET_5V));
  ligar_interrupcoes();
  if (gravacao.pendentes()) {
    salvar_totais(acc, MAX_CANAIS);
    gravacao.gravou(agora_ms());
  }
  medir_bateria();
  iniciar_rede();
  web.begin();
  enviar_ao_conectar = true;
  Serial.println("[agua] 5 V de volta");
}

// Um ciclo no modo bateria: confirma as bordas, faz as tarefas e dorme.
static void ciclo_bateria() {
  uint32_t inicio = agora_ms();
  for (;;) {
    uint32_t agora = agora_ms();
    bool pendente = false;
    for (uint8_t i = 0; i < MAX_CANAIS; i++) {
      if (!cfg.canal_ativo(i)) continue;
      deb[i].borda(ler_canal(i), agora);
      if (deb[i].atualizar(agora)) contar(i);
      pendente |= deb[i].pendente();
    }
    if (!pendente || agora - inicio > 200) break;
    delay(1);
  }
  verificar_intervalo();
  if (gravacao.deve_gravar(agora_ms(), true)) {
    salvar_totais(acc, MAX_CANAIS);
    gravacao.gravou(agora_ms());
  }
  if (tem_5v()) {
    sair_bateria();
    return;
  }
  // acorda na proxima borda de cada canal, na volta dos 5 V ou pelo timer
  for (uint8_t i = 0; i < MAX_CANAIS; i++) {
    if (!cfg.canal_ativo(i)) continue;
    gpio_wakeup_enable(static_cast<gpio_num_t>(PINO_CANAL[i]),
                       deb[i].nivel_bruto() ? GPIO_INTR_LOW_LEVEL : GPIO_INTR_HIGH_LEVEL);
  }
  gpio_wakeup_enable(static_cast<gpio_num_t>(PINO_DET_5V), GPIO_INTR_HIGH_LEVEL);
  esp_sleep_enable_gpio_wakeup();
  esp_sleep_enable_timer_wakeup(SONO_TIMER_US);
  gpio_hold_en(static_cast<gpio_num_t>(PINO_BAT_EN));
  Serial.flush();
  esp_light_sleep_start();
  gpio_hold_dis(static_cast<gpio_num_t>(PINO_BAT_EN));
}

// ---------------------------------------------------------------- LED e botao
static void atualizar_led() {
  uint32_t t = agora_ms();
  bool ligado;
  if (modo_ap) {
    ligado = (t / 250) % 2;
  } else if (mqtt.connected()) {
    ligado = (t % 5000) < 50;
  } else {
    ligado = (t / 1000) % 2;
  }
  digitalWrite(PINO_LED, ligado ? HIGH : LOW);
}

static void verificar_botao() {
  if (digitalRead(PINO_BOOT) == LOW) {
    if (!t_boot_press) t_boot_press = agora_ms();
    if (agora_ms() - t_boot_press > 3000) {
      salvar_totais(acc, MAX_CANAIS);
      g_forcar_ap = MAGICO_AP;
      ESP.restart();
    }
  } else {
    t_boot_press = 0;
  }
}

// ---------------------------------------------------------------- setup/loop
void setup() {
  Serial.begin(115200);
  pinMode(PINO_BAT_EN, OUTPUT);
  digitalWrite(PINO_BAT_EN, LOW);
  pinMode(PINO_LED, OUTPUT);
  pinMode(PINO_DET_5V, INPUT);
  pinMode(PINO_BOOT, INPUT);  // pull-up externo de 10 k
  analogSetPinAttenuation(PINO_ADC_BAT, ADC_11db);
  for (uint8_t i = 0; i < MAX_CANAIS; i++) {
    pinMode(PINO_CANAL[i], INPUT);  // saida do 74HC14
    deb[i] = Debounce(DEBOUNCE_MS, NIVEL_ATIVO);
  }

  uint64_t mac = ESP.getEfuseMac();
  char buf[8];
  snprintf(buf, sizeof(buf), "%06lX", static_cast<unsigned long>((mac >> 24) & 0xFFFFFF));
  id_placa = buf;

  carregar_config(cfg);
  carregar_totais(acc, MAX_CANAIS);
  aplicar_config();
  fila.begin();
  gravacao.gravou(agora_ms());
  medir_bateria();

  pagina = new PaginaLocal(web, cfg, [](JsonDocument& d) { montar_telemetria(d, true); }, calibrar);

  bool forcar_ap = g_forcar_ap == MAGICO_AP;
  g_forcar_ap = 0;
  Serial.printf("[agua] %s firmware %s, id %s\n", MORONA_DISPOSITIVO, FIRMWARE, id_placa.c_str());

  ligar_interrupcoes();
  if (forcar_ap || !cfg.tem_wifi()) {
    iniciar_ap();
    pagina->begin(true);
    return;
  }
  pagina->begin(false);
  if (tem_5v()) {
    iniciar_rede();
  } else {
    web.stop();
    entrar_bateria();
  }
}

void loop() {
  if (na_bateria) {
    ciclo_bateria();
    return;
  }

  processar_bordas();
  aplicar_config();  // a pagina pode ter mudado os litros por pulso
  verificar_intervalo();
  verificar_botao();
  atualizar_led();
  web.handleClient();

  if (modo_ap) {
    dns.processNextRequest();
    if (gravacao.deve_gravar(agora_ms(), false)) {
      salvar_totais(acc, MAX_CANAIS);
      gravacao.gravou(agora_ms());
    }
    if (cfg.tem_wifi() && agora_ms() - t_ap_inicio > AP_TIMEOUT_MS) ESP.restart();
    delay(2);
    return;
  }

  // falta de 5 V: confirma por 100 ms antes de ir para a bateria
  if (!tem_5v()) {
    if (!t_sem_5v) t_sem_5v = agora_ms();
    if (agora_ms() - t_sem_5v >= FALTA_5V_MS) {
      t_sem_5v = 0;
      entrar_bateria();
      return;
    }
  } else {
    t_sem_5v = 0;
  }

  manter_mqtt();
  if (mqtt.connected()) enviar_alertas();
  if (enviar_ao_conectar && mqtt.connected()) {
    enviar_ao_conectar = false;
    medir_bateria();
    enviar_telemetria();
  } else if (agora_ms() - t_ultimo_envio >= ENVIO_MS) {
    medir_bateria();
    enviar_telemetria();
  }
  delay(2);
}
