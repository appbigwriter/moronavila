#include "AguaConfig.h"

#include <Preferences.h>

namespace agua {

namespace {
const char* NS_CONFIG = "agua_cfg";
const char* NS_TOTAIS = "agua_tot";

String chave(const char* prefixo, uint8_t i) { return String(prefixo) + String(i + 1); }
}  // namespace

void carregar_config(Config& c) {
  Preferences p;
  p.begin(NS_CONFIG, true);
  c.wifi_ssid = p.getString("ssid", "");
  c.wifi_senha = p.getString("wsenha", "");
  c.mqtt_host = p.getString("mhost", "");
  c.mqtt_porta = p.getUShort("mporta", 1883);
  c.mqtt_usuario = p.getString("muser", "");
  c.mqtt_senha = p.getString("msenha", "");
  c.ntp = p.getString("ntp", "");
  c.nome = p.getString("nome", "medidor-agua");
  c.web_senha = p.getString("websenha", AGUA_SENHA_PADRAO);
  c.canais_ativos = p.getUChar("canais", 0xFF);
  for (uint8_t i = 0; i < MAX_CANAIS; i++) {
    double ppl = p.getDouble(chave("ppl", i).c_str(), PPL_PADRAO);
    c.pulsos_por_litro[i] = ppl_valido(ppl) ? ppl : PPL_PADRAO;
  }
  c.debounce_ms = p.getUShort("deb_ms", DEBOUNCE_MS);
  c.vazamento.pulsos_minimos = p.getUShort("vz_min", 3);
  c.vazamento.inicio_min = p.getUShort("vz_ini", 0);
  c.vazamento.fim_min = p.getUShort("vz_fim", 300);
  c.vazamento.intervalo_min = p.getUShort("vz_int", 10);
  c.vazamento.intervalos_alerta = p.getUShort("vz_n", 6);
  p.end();
}

void salvar_config(const Config& c) {
  Preferences p;
  p.begin(NS_CONFIG, false);
  p.putString("ssid", c.wifi_ssid);
  p.putString("wsenha", c.wifi_senha);
  p.putString("mhost", c.mqtt_host);
  p.putUShort("mporta", c.mqtt_porta);
  p.putString("muser", c.mqtt_usuario);
  p.putString("msenha", c.mqtt_senha);
  p.putString("ntp", c.ntp);
  p.putString("nome", c.nome);
  p.putString("websenha", c.web_senha);
  p.putUChar("canais", c.canais_ativos);
  for (uint8_t i = 0; i < MAX_CANAIS; i++) {
    p.putDouble(chave("ppl", i).c_str(), c.pulsos_por_litro[i]);
  }
  p.putUShort("deb_ms", c.debounce_ms);
  p.putUShort("vz_min", c.vazamento.pulsos_minimos);
  p.putUShort("vz_ini", c.vazamento.inicio_min);
  p.putUShort("vz_fim", c.vazamento.fim_min);
  p.putUShort("vz_int", c.vazamento.intervalo_min);
  p.putUShort("vz_n", c.vazamento.intervalos_alerta);
  p.end();
}

void apagar_config() {
  Preferences p;
  p.begin(NS_CONFIG, false);
  p.clear();
  p.end();
}

void carregar_totais(Acumulador* acc, uint8_t n) {
  Preferences p;
  p.begin(NS_TOTAIS, true);
  for (uint8_t i = 0; i < n; i++) {
    acc[i].restaurar(p.getULong64(chave("ul", i).c_str(), 0), p.getULong64(chave("pl", i).c_str(), 0));
  }
  p.end();
}

void salvar_totais(const Acumulador* acc, uint8_t n) {
  Preferences p;
  p.begin(NS_TOTAIS, false);
  for (uint8_t i = 0; i < n; i++) {
    // so grava o que mudou (poupa a flash)
    String k = chave("ul", i);
    if (p.getULong64(k.c_str(), 0) != acc[i].microlitros()) {
      p.putULong64(k.c_str(), acc[i].microlitros());
      p.putULong64(chave("pl", i).c_str(), acc[i].pulsos());
    }
  }
  p.end();
}

}  // namespace agua
