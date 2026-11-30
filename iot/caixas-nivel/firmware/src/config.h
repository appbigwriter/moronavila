// Configuracao da placa, guardada na NVS (Preferences) e editada pela pagina local.
#pragma once
#include <Arduino.h>

#include "controle.h"
#include "mapa.h"

enum class Papel : uint8_t { Cima, Baixo };

struct Config {
  Papel papel = Papel::Cima;
  String mapa;                 // texto do mapa de entradas (mapa.h)
  // Rede (VLAN 40)
  String wifi_ssid, wifi_senha;
  String mqtt_host = "192.168.40.10";
  uint16_t mqtt_porta = 1883;
  String mqtt_usuario, mqtt_senha;
  String pagina_senha;         // senha da pagina local (usuario "admin")
  // ESP-NOW entre as placas
  uint8_t canal = 1;           // canal fixo (o mesmo do AP das duas placas)
  String par_mac;              // MAC da outra placa (vazio = broadcast)
  uint16_t grupo = 1;
  String chave_par;            // texto compartilhado pelas duas placas
  // Cisternas (litros a 100%)
  float litros_a = 30000, litros_b = 10000;
  // Bombas
  cn::ConfigCima cima;
  cn::ConfigBaixo baixo;
  uint8_t pzem_end[3] = {1, 2, 3};  // enderecos Modbus (cima usa so o primeiro)
};

void configCarregar(Config& c);
bool configSalvar(const Config& c);
// Aplica pares chave=valor (da pagina ou do comando "config"); retorna texto de erro ou "".
String configAplicar(Config& c, const String& chave, const String& valor);
String configJson(const Config& c, bool com_segredos);
