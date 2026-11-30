#include "config.h"

#include <Preferences.h>

namespace {
constexpr const char* NS = "medidor";
}

bool Config::carregar() {
  Preferences p;
  if (!p.begin(NS, true)) return false;
  wifiSsid = p.getString("ssid", "");
  wifiSenha = p.getString("wsenha", "");
  mqttHost = p.getString("mhost", "");
  mqttPorta = p.getUShort("mporta", 1883);
  mqttUsuario = p.getString("musuario", "");
  mqttSenha = p.getString("msenha", "");
  senhaPagina = p.getString("websenha", "");
  nome = p.getString("nome", "");
  ntp = p.getString("ntp", "pool.ntp.org");
  if (p.getBytesLength("mapa") == sizeof(enderecos)) {
    p.getBytes("mapa", enderecos, sizeof(enderecos));
  }
  p.end();
  return true;
}

bool Config::salvar() const {
  Preferences p;
  if (!p.begin(NS, false)) return false;
  p.putString("ssid", wifiSsid);
  p.putString("wsenha", wifiSenha);
  p.putString("mhost", mqttHost);
  p.putUShort("mporta", mqttPorta);
  p.putString("musuario", mqttUsuario);
  p.putString("msenha", mqttSenha);
  p.putString("websenha", senhaPagina);
  p.putString("nome", nome);
  p.putString("ntp", ntp);
  size_t n = p.putBytes("mapa", enderecos, sizeof(enderecos));
  p.end();
  return n == sizeof(enderecos);
}

void Config::apagar() {
  Preferences p;
  if (p.begin(NS, false)) {
    p.clear();
    p.end();
  }
}
