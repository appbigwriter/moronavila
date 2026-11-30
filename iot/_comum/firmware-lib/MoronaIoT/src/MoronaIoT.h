// Biblioteca comum dos dispositivos MoronaVila.
// Cuida de Wi-Fi, reconexão MQTT e do formato dos tópicos:
//   moronavila/<dispositivo>/<id>/telemetria   (publica, JSON)
//   moronavila/<dispositivo>/<id>/estado       (publica, "online"/"offline" com retain)
//   moronavila/<dispositivo>/<id>/cmd          (assina, JSON)
#pragma once

#include <Arduino.h>
#include <ArduinoJson.h>
#include <PubSubClient.h>
#include <WiFi.h>
#include <functional>

// Credenciais ficam fora do git: copie _comum/credenciais.exemplo.h para
// firmware/include/credenciais.h em cada projeto.
#if __has_include(<credenciais.h>)
#include <credenciais.h>
#else
#warning "credenciais.h nao encontrado: usando valores de exemplo"
#define MORONA_WIFI_SSID "moronavila-iot"
#define MORONA_WIFI_SENHA "trocar"
#define MORONA_MQTT_HOST "192.168.0.10"
#define MORONA_MQTT_PORTA 1883
#define MORONA_MQTT_USUARIO ""
#define MORONA_MQTT_SENHA ""
#endif

class MoronaIoT {
 public:
  using CallbackComando = std::function<void(JsonDocument&)>;

  explicit MoronaIoT(const char* dispositivo);

  void begin();
  void loop();

  bool publicarTelemetria(JsonDocument& doc);
  void aoReceberComando(CallbackComando cb) { _cb = cb; }

  const String& id() const { return _id; }
  bool conectado() { return _mqtt.connected(); }

 private:
  void conectarWifi();
  bool conectarMqtt();
  String topico(const char* sufixo) const;
  static void onMensagem(char* topic, byte* payload, unsigned int len);

  const char* _dispositivo;
  String _id;
  WiFiClient _net;
  PubSubClient _mqtt;
  CallbackComando _cb;
  unsigned long _ultimaTentativa = 0;

  static MoronaIoT* _instancia;
};
