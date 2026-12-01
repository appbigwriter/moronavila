#include "MoronaIoT.h"

MoronaIoT* MoronaIoT::_instancia = nullptr;

MoronaIoT::MoronaIoT(const char* dispositivo) : _dispositivo(dispositivo), _mqtt(_net) {
  _instancia = this;
}

void MoronaIoT::begin() {
  // ID estável derivado do MAC (últimos 3 bytes)
  uint64_t mac = ESP.getEfuseMac();
  char buf[8];
  snprintf(buf, sizeof(buf), "%06lX", (unsigned long)((mac >> 24) & 0xFFFFFF));
  _id = buf;

  conectarWifi();
  _mqtt.setServer(MORONA_MQTT_HOST, MORONA_MQTT_PORTA);
  _mqtt.setBufferSize(2048);
  _mqtt.setCallback(MoronaIoT::onMensagem);
  conectarMqtt();
}

void MoronaIoT::loop() {
  if (WiFi.status() != WL_CONNECTED) {
    conectarWifi();
  }
  if (!_mqtt.connected()) {
    // tenta reconectar a cada 5 s sem travar o loop do dispositivo
    if (millis() - _ultimaTentativa > 5000) {
      _ultimaTentativa = millis();
      conectarMqtt();
    }
    return;
  }
  _mqtt.loop();
}

bool MoronaIoT::publicarTelemetria(JsonDocument& doc) {
  if (!_mqtt.connected()) return false;
  doc["ts_ms"] = millis();
  String payload;
  serializeJson(doc, payload);
  return _mqtt.publish(topico("telemetria").c_str(), payload.c_str());
}

void MoronaIoT::conectarWifi() {
  if (WiFi.status() == WL_CONNECTED) return;
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(MORONA_WIFI_SSID, MORONA_WIFI_SENHA);
  unsigned long inicio = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - inicio < 15000) {
    delay(250);
  }
  Serial.printf("[MoronaIoT] Wi-Fi %s\n", WiFi.status() == WL_CONNECTED ? WiFi.localIP().toString().c_str() : "falhou");
}

bool MoronaIoT::conectarMqtt() {
  if (WiFi.status() != WL_CONNECTED) return false;
  String clientId = String(_dispositivo) + "-" + _id;
  String tEstado = topico("estado");
  bool ok = _mqtt.connect(clientId.c_str(), MORONA_MQTT_USUARIO, MORONA_MQTT_SENHA,
                          tEstado.c_str(), 1, true, "offline");
  if (ok) {
    _mqtt.publish(tEstado.c_str(), "online", true);
    _mqtt.subscribe(topico("cmd").c_str(), 1);
  }
  Serial.printf("[MoronaIoT] MQTT %s\n", ok ? "conectado" : "falhou");
  return ok;
}

String MoronaIoT::topico(const char* sufixo) const {
  return String("moronavila/") + _dispositivo + "/" + _id + "/" + sufixo;
}

void MoronaIoT::onMensagem(char* topic, byte* payload, unsigned int len) {
  if (!_instancia || !_instancia->_cb) return;
  JsonDocument doc;
  if (deserializeJson(doc, payload, len)) return;  // ignora JSON inválido
  _instancia->_cb(doc);
}
