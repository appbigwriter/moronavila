// Configuracao gravada na NVS (Preferences) e totais acumulados por canal.
// Candidato a ir para a biblioteca comum (_comum/firmware-lib), ver docs/pendencias.md.
#pragma once

#include <Arduino.h>
#include <AguaLogica.h>

namespace agua {

// Senha padrao do AP de configuracao e da pagina local. Trocar na instalacao.
#ifndef AGUA_SENHA_PADRAO
#define AGUA_SENHA_PADRAO "moronavila"
#endif

struct Config {
  String wifi_ssid;
  String wifi_senha;
  String mqtt_host;
  uint16_t mqtt_porta = 1883;
  String mqtt_usuario;
  String mqtt_senha;
  String ntp = "";               // vazio = usa o mqtt_host (servidor local)
  String nome = "medidor-agua";  // nome do ponto/placa
  String web_senha = AGUA_SENHA_PADRAO;
  uint8_t canais_ativos = 0xFF;  // bit 0 = canal 1
  double pulsos_por_litro[MAX_CANAIS] = {PPL_PADRAO, PPL_PADRAO, PPL_PADRAO, PPL_PADRAO,
                                         PPL_PADRAO, PPL_PADRAO, PPL_PADRAO, PPL_PADRAO};
  uint16_t debounce_ms = DEBOUNCE_MS;
  ConfigVazamento vazamento;

  bool canal_ativo(uint8_t i) const { return canais_ativos & (1U << i); }
  bool tem_wifi() const { return wifi_ssid.length() > 0; }
};

void carregar_config(Config& c);
void salvar_config(const Config& c);
void apagar_config();

// Totais por canal (microlitros e pulsos).
void carregar_totais(Acumulador* acc, uint8_t n);
void salvar_totais(const Acumulador* acc, uint8_t n);

}  // namespace agua
