// Configuração da placa guardada na NVS (Preferences). Preenchida pela página de
// configuração (AP no primeiro uso, ou /config com senha depois).
#pragma once

#include <Arduino.h>
#include <mapa.h>

struct Config {
  String wifiSsid;
  String wifiSenha;
  String mqttHost;
  uint16_t mqttPorta = 1883;
  String mqttUsuario;
  String mqttSenha;
  String senhaPagina;  // usuário da página: "admin"
  String nome;         // nome do ponto, ex.: "quadro-3o-andar"
  String ntp;          // servidor de hora (na VLAN 40 não há internet)
  uint8_t enderecos[mapa::N_CANAIS] = {0};

  bool carregar();
  bool salvar() const;
  bool completa() const { return wifiSsid.length() > 0 && mqttHost.length() > 0 && senhaPagina.length() > 0; }
  static void apagar();
};
