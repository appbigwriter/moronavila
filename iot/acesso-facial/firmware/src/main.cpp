// Controle de entrada com reconhecimento facial
// Esqueleto inicial: conecta Wi-Fi/MQTT pela biblioteca comum e publica telemetria.
#include <Arduino.h>
#include <MoronaIoT.h>

MoronaIoT iot(MORONA_DISPOSITIVO);

void setup() {
  Serial.begin(115200);
  iot.begin();  // Wi-Fi e MQTT (credenciais em include/credenciais.h)
}

void loop() {
  iot.loop();
  // TODO: ler sensores e publicar com iot.publicarTelemetria(doc);
}
