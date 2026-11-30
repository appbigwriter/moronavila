#include "AguaWeb.h"

namespace agua {

namespace {

String esc(const String& s) {
  String o;
  o.reserve(s.length() + 8);
  for (size_t i = 0; i < s.length(); i++) {
    char c = s[i];
    switch (c) {
      case '&': o += "&amp;"; break;
      case '<': o += "&lt;"; break;
      case '>': o += "&gt;"; break;
      case '"': o += "&quot;"; break;
      case '\'': o += "&#39;"; break;
      default: o += c;
    }
  }
  return o;
}

String campo(const char* rotulo, const char* nome, const String& valor, const char* tipo = "text") {
  return String("<label>") + rotulo + "<input type='" + tipo + "' name='" + nome + "' value='" +
         esc(valor) + "'></label>";
}

const char* CSS =
    "<style>body{font-family:sans-serif;max-width:720px;margin:auto;padding:12px}"
    "table{border-collapse:collapse;width:100%}td,th{border:1px solid #ccc;padding:4px;text-align:right}"
    "label{display:block;margin:6px 0}input{width:100%;box-sizing:border-box}"
    "fieldset{margin:12px 0}.aviso{color:#a00}</style>";

}  // namespace

void PaginaLocal::begin(bool modo_ap) {
  modo_ap_ = modo_ap;
  srv_.on("/", HTTP_GET, [this]() { raiz(); });
  srv_.on("/api/leituras", HTTP_GET, [this]() { api(); });
  srv_.on("/config", HTTP_POST, [this]() { configurar(); });
  srv_.on("/reiniciar", HTTP_POST, [this]() { reiniciar(); });
  srv_.on("/calibrar", HTTP_POST, [this]() { calibrar(); });
  srv_.onNotFound([this]() {
    if (modo_ap_) {
      srv_.sendHeader("Location", "/", true);
      srv_.send(302, "text/plain", "");
    } else {
      srv_.send(404, "text/plain", "nao encontrado");
    }
  });
  srv_.begin();
}

bool PaginaLocal::autenticar() {
  if (srv_.authenticate("admin", cfg_.web_senha.c_str())) return true;
  srv_.requestAuthentication(BASIC_AUTH, "MoronaVila medidor de agua");
  return false;
}

void PaginaLocal::api() {
  if (!autenticar()) return;
  JsonDocument doc;
  leituras_(doc);
  String s;
  serializeJson(doc, s);
  srv_.send(200, "application/json", s);
}

void PaginaLocal::raiz() {
  if (!autenticar()) return;
  JsonDocument doc;
  leituras_(doc);

  String h;
  h.reserve(6000);
  h += "<!doctype html><html><head><meta charset='utf-8'>"
       "<meta name='viewport' content='width=device-width,initial-scale=1'>"
       "<title>Medidor de agua</title>";
  h += CSS;
  h += "</head><body><h2>Medidor de agua: ";
  h += esc(cfg_.nome);
  h += "</h2>";
  if (cfg_.web_senha == AGUA_SENHA_PADRAO) {
    h += "<p class='aviso'>Senha padrao em uso: troque abaixo.</p>";
  }
  h += "<p>ID " + esc(doc["id"] | String("")) + " | firmware " + esc(doc["firmware"] | String("")) +
       " | Wi-Fi " + String(doc["rssi"] | 0) + " dBm | bateria " + String(doc["bateria_v"] | 0.0, 2) +
       " V | energia " + String((doc["energia"] | false) ? "rede" : "bateria") + " | ultimo envio " +
       esc(doc["ultimo_envio"] | String("nunca")) + " | fila " + String(doc["fila"] | 0) + "</p>";

  if (srv_.hasArg("msg")) h += "<p class='aviso'>" + esc(srv_.arg("msg")) + "</p>";
  h += "<table><tr><th>Canal</th><th>Acumulado (L)</th><th>Pulsos</th><th>Pulsos/L</th>"
       "<th>Vazao (L/min)</th><th>Vazamento</th><th>Calibracao</th></tr>";
  for (JsonObject c : doc["canais"].as<JsonArray>()) {
    String n = String(c["canal"].as<int>());
    h += "<tr><td>" + n + "</td><td>" + String(c["acumulado"].as<double>(), 3) + "</td><td>" +
         String(c["pulsos"].as<unsigned long long>()) + "</td><td>" + String(c["pulsos_por_litro"].as<double>(), 3) +
         "</td><td>" + String(c["vazao_lpm"].as<double>(), 2) + "</td><td>" +
         String(c["vazamento"].as<bool>() ? "SIM" : "nao") + "</td><td>";
    if (c["calibrando"].is<unsigned long long>()) {
      // calibracao em andamento: mostra os pulsos e pede o volume
      h += String(c["calibrando"].as<unsigned long long>()) +
           " pulsos<form method='post' action='/calibrar'><input type='hidden' name='canal' value='" + n +
           "'><input type='number' step='0.01' name='litros' placeholder='litros passados'>"
           "<button name='acao' value='concluir'>Concluir</button>"
           "<button name='acao' value='cancelar'>Cancelar</button></form>";
    } else {
      h += "<form method='post' action='/calibrar'><input type='hidden' name='canal' value='" + n +
           "'><button name='acao' value='iniciar'>Calibrar</button></form>";
    }
    h += "</td></tr>";
  }
  h += "</table><p>Calibrar: clique em Calibrar, passe um volume conhecido (ex.: um balde de 10 L) "
       "pelo hidrometro, digite o volume e clique em Concluir. Minimo de 20 pulsos.</p>";

  h += "<form method='post' action='/config'><fieldset><legend>Rede</legend>";
  h += campo("Wi-Fi (SSID)", "ssid", cfg_.wifi_ssid);
  h += campo("Senha do Wi-Fi (vazio = manter)", "wsenha", "", "password");
  h += campo("Broker MQTT", "mhost", cfg_.mqtt_host);
  h += campo("Porta MQTT", "mporta", String(cfg_.mqtt_porta), "number");
  h += campo("Usuario MQTT", "muser", cfg_.mqtt_usuario);
  h += campo("Senha MQTT (vazio = manter)", "msenha", "", "password");
  h += campo("Servidor NTP (vazio = broker)", "ntp", cfg_.ntp);
  h += "</fieldset><fieldset><legend>Medidor</legend>";
  h += campo("Nome do ponto", "nome", cfg_.nome);
  for (uint8_t i = 0; i < MAX_CANAIS; i++) {
    String n = String(i + 1);
    h += "<label>Canal " + n + ": ativo <input type='checkbox' style='width:auto' name='at" + n + "'" +
         (cfg_.canal_ativo(i) ? " checked" : "") + "> pulsos por litro <input type='number' step='0.001' name='pp" +
         n + "' value='" + String(cfg_.pulsos_por_litro[i], 3) + "'></label>";
  }
  h += campo("Madrugada: inicio (min do dia)", "vz_ini", String(cfg_.vazamento.inicio_min), "number");
  h += campo("Madrugada: fim (min do dia)", "vz_fim", String(cfg_.vazamento.fim_min), "number");
  h += campo("Intervalo (min)", "vz_int", String(cfg_.vazamento.intervalo_min), "number");
  h += campo("Intervalos seguidos com vazao para alertar", "vz_n", String(cfg_.vazamento.intervalos_alerta),
             "number");
  h += campo("Pulsos minimos por intervalo para contar como vazao", "vz_min",
             String(cfg_.vazamento.pulsos_minimos), "number");
  h += campo("Filtro do sensor (ms de estabilidade, 1 a 20)", "deb_ms", String(cfg_.debounce_ms), "number");
  h += campo("Nova senha da pagina (min. 8, vazio = manter)", "websenha", "", "password");
  h += "</fieldset><button type='submit'>Salvar</button></form>";
  h += "<form method='post' action='/reiniciar'><button type='submit'>Reiniciar</button></form>";
  h += "</body></html>";
  srv_.send(200, "text/html; charset=utf-8", h);
}

void PaginaLocal::configurar() {
  if (!autenticar()) return;
  bool rede_mudou = false;
  auto texto = [this, &rede_mudou](const char* nome, String& destino, bool rede, bool vazio_mantem) {
    if (!srv_.hasArg(nome)) return;
    String v = srv_.arg(nome);
    v.trim();
    if (vazio_mantem && v.length() == 0) return;
    if (v != destino) {
      destino = v;
      if (rede) rede_mudou = true;
    }
  };
  texto("ssid", cfg_.wifi_ssid, true, false);
  texto("wsenha", cfg_.wifi_senha, true, true);
  texto("mhost", cfg_.mqtt_host, true, false);
  texto("muser", cfg_.mqtt_usuario, true, false);
  texto("msenha", cfg_.mqtt_senha, true, true);
  texto("ntp", cfg_.ntp, true, false);
  texto("nome", cfg_.nome, false, false);
  if (srv_.hasArg("mporta")) {
    long p = srv_.arg("mporta").toInt();
    if (p > 0 && p < 65536 && p != cfg_.mqtt_porta) {
      cfg_.mqtt_porta = static_cast<uint16_t>(p);
      rede_mudou = true;
    }
  }
  uint8_t ativos = 0;
  for (uint8_t i = 0; i < MAX_CANAIS; i++) {
    String n = String(i + 1);
    if (srv_.hasArg("at" + n)) ativos |= static_cast<uint8_t>(1U << i);
    if (srv_.hasArg("pp" + n)) {
      double pp = srv_.arg("pp" + n).toDouble();
      if (ppl_valido(pp)) cfg_.pulsos_por_litro[i] = pp;
    }
  }
  if (srv_.hasArg("nome")) cfg_.canais_ativos = ativos;  // formulario completo enviado
  auto numero = [this](const char* nome, uint16_t& destino, long min, long max) {
    if (!srv_.hasArg(nome)) return;
    long v = srv_.arg(nome).toInt();
    if (v >= min && v <= max) destino = static_cast<uint16_t>(v);
  };
  numero("vz_ini", cfg_.vazamento.inicio_min, 0, 1439);
  numero("vz_fim", cfg_.vazamento.fim_min, 0, 1439);
  numero("vz_int", cfg_.vazamento.intervalo_min, 1, 120);
  numero("vz_n", cfg_.vazamento.intervalos_alerta, 1, 144);
  numero("vz_min", cfg_.vazamento.pulsos_minimos, 1, 10000);
  numero("deb_ms", cfg_.debounce_ms, 1, 20);
  if (srv_.hasArg("websenha")) {
    String s = srv_.arg("websenha");
    if (s.length() >= 8) cfg_.web_senha = s;
  }
  salvar_config(cfg_);
  if (rede_mudou || modo_ap_) {
    srv_.send(200, "text/html; charset=utf-8",
              "<meta charset='utf-8'>Salvo. Reiniciando para usar a rede nova...");
    delay(500);
    ESP.restart();
  }
  srv_.sendHeader("Location", "/", true);
  srv_.send(303, "text/plain", "");
}

void PaginaLocal::calibrar() {
  if (!autenticar()) return;
  long canal = srv_.arg("canal").toInt();
  String msg = "canal invalido";
  if (canal >= 1 && canal <= MAX_CANAIS) {
    msg = calibrar_(static_cast<uint8_t>(canal - 1), srv_.arg("acao"), srv_.arg("litros").toDouble());
  }
  String url = "/?msg=";
  for (size_t i = 0; i < msg.length(); i++) {  // codifica o basico para a URL
    char c = msg[i];
    if (isalnum(static_cast<unsigned char>(c)) || c == '.' || c == ',' || c == '-') {
      url += c;
    } else {
      char b[4];
      snprintf(b, sizeof(b), "%%%02X", static_cast<unsigned char>(c));
      url += b;
    }
  }
  srv_.sendHeader("Location", url, true);
  srv_.send(303, "text/plain", "");
}

void PaginaLocal::reiniciar() {
  if (!autenticar()) return;
  srv_.send(200, "text/plain", "reiniciando");
  delay(500);
  ESP.restart();
}

}  // namespace agua
