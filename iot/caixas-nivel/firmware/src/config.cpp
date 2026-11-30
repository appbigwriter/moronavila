#include "config.h"

#include <ArduinoJson.h>
#include <Preferences.h>

static const char* NS = "cfg";

// Bombas: indice 0 = B4 (cima), 1..3 = B1..B3 (baixo)
static cn::ConfigBomba* bomba(Config& c, int i) {
  switch (i) {
    case 0: return &c.cima.b4;
    case 1: return &c.baixo.b1;
    case 2: return &c.baixo.b2;
    default: return &c.baixo.b3;
  }
}
static const char* NOME_B[4] = {"b4", "b1", "b2", "b3"};

void configCarregar(Config& c) {
  Preferences p;
  p.begin(NS, true);
  c.papel = p.getUChar("papel", 0) == 1 ? Papel::Baixo : Papel::Cima;
  c.mapa = p.getString("mapa", c.papel == Papel::Cima ? cn::MAPA_PADRAO_CIMA : cn::MAPA_PADRAO_BAIXO);
  c.wifi_ssid = p.getString("ssid", "");
  c.wifi_senha = p.getString("wsenha", "");
  c.mqtt_host = p.getString("mhost", c.mqtt_host);
  c.mqtt_porta = p.getUShort("mporta", 1883);
  c.mqtt_usuario = p.getString("musr", "");
  c.mqtt_senha = p.getString("msenha", "");
  c.pagina_senha = p.getString("psenha", "");
  c.canal = p.getUChar("canal", 1);
  c.par_mac = p.getString("parmac", "");
  c.grupo = p.getUShort("grupo", 1);
  c.chave_par = p.getString("chave", "");
  c.litros_a = p.getFloat("litros_a", 30000);
  c.litros_b = p.getFloat("litros_b", 10000);
  c.baixo.reserva = (cn::Reserva)p.getUChar("reserva", 0);
  c.baixo.exclusivas = p.getBool("exclusivas", true);
  for (int i = 0; i < 4; i++) {
    cn::ConfigBomba* b = bomba(c, i);
    char k[16];
    snprintf(k, sizeof k, "%s_tmax", NOME_B[i]);
    b->tempo_max_ms = p.getUInt(k, b->tempo_max_ms / 60000) * 60000UL;
    snprintf(k, sizeof k, "%s_ipar", NOME_B[i]);
    b->i_parada_a = p.getFloat(k, b->i_parada_a);
    snprintf(k, sizeof k, "%s_iseca", NOME_B[i]);
    b->i_seca_a = p.getFloat(k, b->i_seca_a);
    snprintf(k, sizeof k, "%s_imax", NOME_B[i]);
    b->i_max_a = p.getFloat(k, b->i_max_a);
  }
  for (int i = 0; i < 3; i++) {
    char k[8];
    snprintf(k, sizeof k, "pzem%d", i);
    c.pzem_end[i] = p.getUChar(k, (uint8_t)(i + 1));
  }
  p.end();
}

bool configSalvar(const Config& c0) {
  Config& c = const_cast<Config&>(c0);
  Preferences p;
  if (!p.begin(NS, false)) return false;
  p.putUChar("papel", c.papel == Papel::Baixo ? 1 : 0);
  p.putString("mapa", c.mapa);
  p.putString("ssid", c.wifi_ssid);
  p.putString("wsenha", c.wifi_senha);
  p.putString("mhost", c.mqtt_host);
  p.putUShort("mporta", c.mqtt_porta);
  p.putString("musr", c.mqtt_usuario);
  p.putString("msenha", c.mqtt_senha);
  p.putString("psenha", c.pagina_senha);
  p.putUChar("canal", c.canal);
  p.putString("parmac", c.par_mac);
  p.putUShort("grupo", c.grupo);
  p.putString("chave", c.chave_par);
  p.putFloat("litros_a", c.litros_a);
  p.putFloat("litros_b", c.litros_b);
  p.putUChar("reserva", (uint8_t)c.baixo.reserva);
  p.putBool("exclusivas", c.baixo.exclusivas);
  for (int i = 0; i < 4; i++) {
    cn::ConfigBomba* b = bomba(c, i);
    char k[16];
    snprintf(k, sizeof k, "%s_tmax", NOME_B[i]);
    p.putUInt(k, b->tempo_max_ms / 60000);
    snprintf(k, sizeof k, "%s_ipar", NOME_B[i]);
    p.putFloat(k, b->i_parada_a);
    snprintf(k, sizeof k, "%s_iseca", NOME_B[i]);
    p.putFloat(k, b->i_seca_a);
    snprintf(k, sizeof k, "%s_imax", NOME_B[i]);
    p.putFloat(k, b->i_max_a);
  }
  for (int i = 0; i < 3; i++) {
    char k[8];
    snprintf(k, sizeof k, "pzem%d", i);
    p.putUChar(k, c.pzem_end[i]);
  }
  p.end();
  return true;
}

String configAplicar(Config& c, const String& k, const String& v) {
  if (k == "papel") {
    if (v == "cima") c.papel = Papel::Cima;
    else if (v == "baixo") c.papel = Papel::Baixo;
    else return "papel deve ser cima ou baixo";
  } else if (k == "mapa") {
    cn::ItemMapa m[cn::N_ENTRADAS];
    if (!cn::lerMapa(v.c_str(), m)) return "mapa invalido (24 itens, ver mapa.h)";
    c.mapa = v;
  } else if (k == "wifi_ssid") c.wifi_ssid = v;
  else if (k == "wifi_senha") c.wifi_senha = v;
  else if (k == "mqtt_host") c.mqtt_host = v;
  else if (k == "mqtt_porta") c.mqtt_porta = (uint16_t)v.toInt();
  else if (k == "mqtt_usuario") c.mqtt_usuario = v;
  else if (k == "mqtt_senha") c.mqtt_senha = v;
  else if (k == "pagina_senha") c.pagina_senha = v;
  else if (k == "canal") {
    long n = v.toInt();
    if (n < 1 || n > 13) return "canal de 1 a 13";
    c.canal = (uint8_t)n;
  } else if (k == "par_mac") c.par_mac = v;
  else if (k == "grupo") c.grupo = (uint16_t)v.toInt();
  else if (k == "chave_par") c.chave_par = v;
  else if (k == "litros_a") c.litros_a = v.toFloat();
  else if (k == "litros_b") c.litros_b = v.toFloat();
  else if (k == "reserva") {
    if (v == "nenhuma") c.baixo.reserva = cn::Reserva::Nenhuma;
    else if (v == "b1") c.baixo.reserva = cn::Reserva::SoB1;
    else if (v == "b2") c.baixo.reserva = cn::Reserva::SoB2;
    else if (v == "ambas") c.baixo.reserva = cn::Reserva::Ambas;
    else return "reserva: nenhuma, b1, b2 ou ambas";
  } else if (k == "exclusivas") c.baixo.exclusivas = (v == "1" || v == "true" || v == "sim");
  else if (k.startsWith("pzem")) {
    int i = k.substring(4).toInt();
    if (i < 0 || i > 2) return "pzem0..pzem2";
    c.pzem_end[i] = (uint8_t)v.toInt();
  } else {
    for (int i = 0; i < 4; i++) {
      String pre = String(NOME_B[i]) + "_";
      if (!k.startsWith(pre)) continue;
      String campo = k.substring(pre.length());
      cn::ConfigBomba* b = bomba(c, i);
      if (campo == "tempo_max_min") {
        long n = v.toInt();
        if (n < 1 || n > 600) return "tempo maximo de 1 a 600 min";
        b->tempo_max_ms = (uint32_t)n * 60000UL;
      } else if (campo == "i_parada") b->i_parada_a = v.toFloat();
      else if (campo == "i_seca") b->i_seca_a = v.toFloat();
      else if (campo == "i_max") b->i_max_a = v.toFloat();
      else return "campo desconhecido: " + k;
      return "";
    }
    return "campo desconhecido: " + k;
  }
  return "";
}

String configJson(const Config& c0, bool com_segredos) {
  Config& c = const_cast<Config&>(c0);
  JsonDocument d;
  d["papel"] = c.papel == Papel::Cima ? "cima" : "baixo";
  d["mapa"] = c.mapa;
  d["wifi_ssid"] = c.wifi_ssid;
  d["mqtt_host"] = c.mqtt_host;
  d["mqtt_porta"] = c.mqtt_porta;
  d["mqtt_usuario"] = c.mqtt_usuario;
  d["canal"] = c.canal;
  d["par_mac"] = c.par_mac;
  d["grupo"] = c.grupo;
  d["litros_a"] = c.litros_a;
  d["litros_b"] = c.litros_b;
  static const char* res[4] = {"nenhuma", "b1", "b2", "ambas"};
  d["reserva"] = res[(int)c.baixo.reserva & 3];
  d["exclusivas"] = c.baixo.exclusivas;
  for (int i = 0; i < 4; i++) {
    cn::ConfigBomba* b = bomba(c, i);
    JsonObject o = d[NOME_B[i]].to<JsonObject>();
    o["tempo_max_min"] = b->tempo_max_ms / 60000;
    o["i_parada"] = b->i_parada_a;
    o["i_seca"] = b->i_seca_a;
    o["i_max"] = b->i_max_a;
  }
  for (int i = 0; i < 3; i++) d["pzem" + String(i)] = c.pzem_end[i];
  if (com_segredos) {
    d["wifi_senha"] = c.wifi_senha;
    d["mqtt_senha"] = c.mqtt_senha;
    d["chave_par"] = c.chave_par;
  }
  String s;
  serializeJson(d, s);
  return s;
}
