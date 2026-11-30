#include "pagina.h"

#include <ArduinoJson.h>
#include <WiFi.h>
#include <hora.h>
#include <mapa.h>

namespace {

constexpr const char* USUARIO = "admin";

WebServer* g_srv = nullptr;
Situacao* g_sit = nullptr;
Acoes* g_acoes = nullptr;

String esc(const String& s) {
  String o;
  o.reserve(s.length() + 8);
  for (size_t i = 0; i < s.length(); i++) {
    char c = s[i];
    switch (c) {
      case '&': o += F("&amp;"); break;
      case '<': o += F("&lt;"); break;
      case '>': o += F("&gt;"); break;
      case '"': o += F("&quot;"); break;
      case '\'': o += F("&#39;"); break;
      default: o += c;
    }
  }
  return o;
}

bool autorizado() {
  if (g_sit->modoAp) return true;  // AP de configuração: rede própria da placa
  if (g_srv->authenticate(USUARIO, g_sit->cfg->senhaPagina.c_str())) return true;
  g_srv->requestAuthentication(BASIC_AUTH, "MoronaVila medidor");
  return false;
}

String cabecalho(const char* titulo) {
  String h = F("<!doctype html><html lang=pt-BR><head><meta charset=utf-8>"
               "<meta name=viewport content='width=device-width,initial-scale=1'><title>");
  h += titulo;
  h += F("</title><style>body{font-family:sans-serif;margin:16px;max-width:760px}"
         "table{border-collapse:collapse;width:100%}td,th{border:1px solid #bbb;padding:4px 6px;text-align:right}"
         "th:first-child,td:first-child{text-align:left}label{display:block;margin-top:8px}"
         "input{width:100%;max-width:360px;padding:4px}button{margin:8px 8px 0 0;padding:6px 12px}"
         ".erro{color:#b00}</style></head><body>");
  return h;
}

String formatarHora(uint32_t epoch) {
  char buf[32];
  return hora::formatarBrasilia(epoch, buf, sizeof(buf)) ? String(buf) : String(F("sem hora"));
}

void paginaInicial() {
  if (!autorizado()) return;
  if (g_sit->modoAp) {
    g_srv->sendHeader("Location", "/config");
    g_srv->send(302, "text/plain", "");
    return;
  }
  const Situacao& s = *g_sit;
  String h = cabecalho("Medidor de energia");
  h += F("<meta http-equiv=refresh content=10><h1>Medidor de energia ");
  h += esc(s.cfg->nome.length() ? s.cfg->nome : s.id);
  h += F("</h1><p>Placa ");
  h += s.id;
  h += F(" &middot; firmware ");
  h += s.versao;
  h += F(" &middot; Wi-Fi ");
  h += String(WiFi.RSSI());
  h += F(" dBm &middot; alimentação ");
  h += s.redePresente ? F("rede") : F("USB");
  h += F("<br>MQTT ");
  h += s.mqttConectado ? F("conectado") : F("<span class=erro>desconectado</span>");
  h += F(" &middot; último envio ");
  h += s.ultimoEnvioMs ? formatarHora(s.ultimoEnvioEpoch) : String(F("nenhum"));
  h += F(" &middot; fila ");
  h += String(s.fila ? s.fila->tamanho() : 0);
  h += F("</p><table><tr><th>Canal</th><th>PZEM</th><th>Total kWh</th><th>V</th><th>A</th><th>W</th>"
         "<th>FP</th><th>Situação</th></tr>");
  for (uint8_t i = 0; i < mapa::N_CANAIS; i++) {
    uint8_t end = s.cfg->enderecos[i];
    if (end == 0) continue;
    const CanalAoVivo& v = s.vivo[i];
    h += F("<tr><td>");
    h += String(i + 1);
    h += F("</td><td>");
    h += String(end);
    h += F("</td><td>");
    h += String(acumulado::kWh(s.estado->canais[i]), 3);
    if (v.ok) {
      h += F("</td><td>");
      h += String(v.leitura.tensao, 1);
      h += F("</td><td>");
      h += String(v.leitura.corrente, 3);
      h += F("</td><td>");
      h += String(v.leitura.potencia, 1);
      h += F("</td><td>");
      h += String(v.leitura.fatorPotencia, 2);
      h += F("</td><td>");
      h += v.leitura.alarme ? F("alarme") : F("ok");
    } else {
      h += F("</td><td></td><td></td><td></td><td></td><td class=erro>");
      h += pzem::nomeErro(v.erro);
    }
    h += F("</td></tr>");
  }
  h += F("</table><p><a href=/api/leituras>/api/leituras</a> &middot; <a href=/config>configuração</a>"
         " &middot; <a href=/pzem>instalação de PZEM</a></p>"
         "<form method=post action=/reiniciar><button>Reiniciar a placa</button></form></body></html>");
  g_srv->send(200, "text/html; charset=utf-8", h);
}

void apiLeituras() {
  if (!autorizado()) return;
  g_srv->send(200, "application/json", jsonLeituras(*g_sit));
}

void campo(String& h, const char* rotulo, const char* nome, const String& valor, const char* tipo = "text") {
  h += F("<label>");
  h += rotulo;
  h += F("<br><input name=");
  h += nome;
  h += F(" type=");
  h += tipo;
  h += F(" value=\"");
  h += esc(valor);
  h += F("\"></label>");
}

void paginaConfig() {
  if (!autorizado()) return;
  const Config& c = *g_sit->cfg;
  String h = cabecalho("Configuração");
  h += F("<h1>Configuração do medidor ");
  h += g_sit->id;
  h += F("</h1>");
  if (!g_sit->modoAp) h += F("<p>Senhas em branco mantêm as atuais.</p>");
  h += F("<form method=post action=/salvar>");
  campo(h, "Nome do ponto", "nome", c.nome);
  campo(h, "Rede Wi-Fi (SSID)", "ssid", c.wifiSsid);
  campo(h, "Senha do Wi-Fi", "wsenha", "", "password");
  campo(h, "Broker MQTT (IP ou nome)", "mhost", c.mqttHost);
  campo(h, "Porta MQTT", "mporta", String(c.mqttPorta), "number");
  campo(h, "Usuário MQTT", "musuario", c.mqttUsuario);
  campo(h, "Senha MQTT", "msenha", "", "password");
  campo(h, "Servidor de hora (NTP)", "ntp", c.ntp);
  char m[40];
  mapa::escrever(c.enderecos, m, sizeof(m));
  campo(h, "Endereço do PZEM de cada canal (ex.: 1,2,3; 0 = canal vazio)", "mapa", String(m));
  campo(h, "Senha desta página (usuário admin, 8 caracteres ou mais)", "websenha", "", "password");
  h += F("<button>Salvar e reiniciar</button></form></body></html>");
  g_srv->send(200, "text/html; charset=utf-8", h);
}

void responderErro(const String& msg) {
  String h = cabecalho("Erro");
  h += F("<p class=erro>");
  h += esc(msg);
  h += F("</p><p><a href=/config>voltar</a></p></body></html>");
  g_srv->send(400, "text/html; charset=utf-8", h);
}

void salvar() {
  if (!autorizado()) return;
  Config novo = *g_sit->cfg;
  novo.nome = g_srv->arg("nome");
  novo.wifiSsid = g_srv->arg("ssid");
  novo.mqttHost = g_srv->arg("mhost");
  novo.mqttUsuario = g_srv->arg("musuario");
  novo.ntp = g_srv->arg("ntp");
  if (g_srv->arg("wsenha").length()) novo.wifiSenha = g_srv->arg("wsenha");
  if (g_srv->arg("msenha").length()) novo.mqttSenha = g_srv->arg("msenha");
  if (g_srv->arg("websenha").length()) novo.senhaPagina = g_srv->arg("websenha");
  long porta = g_srv->arg("mporta").toInt();
  if (porta < 1 || porta > 65535) return responderErro("Porta MQTT inválida.");
  novo.mqttPorta = static_cast<uint16_t>(porta);
  if (!mapa::ler(g_srv->arg("mapa").c_str(), novo.enderecos)) {
    return responderErro("Mapa de endereços inválido: até 8 números de 1 a 247, sem repetir.");
  }
  if (novo.senhaPagina.length() < 8) return responderErro("A senha da página precisa de 8 caracteres ou mais.");
  if (!novo.completa()) return responderErro("Preencha a rede Wi-Fi e o broker MQTT.");
  String h = cabecalho("Salvo");
  h += F("<p>Configuração salva. A placa vai reiniciar.</p></body></html>");
  g_srv->send(200, "text/html; charset=utf-8", h);
  delay(300);
  g_acoes->salvarEReiniciar(novo);
}

void reiniciar() {
  if (!autorizado()) return;
  g_srv->send(200, "text/plain; charset=utf-8", "Reiniciando.");
  delay(300);
  g_acoes->reiniciar();
}

void paginaPzem() {
  if (!autorizado()) return;
  String h = cabecalho("Instalação de PZEM");
  h += F("<h1>Gravar endereço de um PZEM-016</h1><p><b>Deixe só UM PZEM ligado no barramento RS485.</b> "
         "Ele recebe o endereço novo (1 a 247). Depois ligue o próximo e repita com outro endereço.</p>"
         "<form method=post action=/pzem/endereco><label>Endereço novo<br>"
         "<input name=novo type=number min=1 max=247></label><button>Gravar</button></form>"
         "<p><a href=/>voltar</a></p></body></html>");
  g_srv->send(200, "text/html; charset=utf-8", h);
}

void gravarEndereco() {
  if (!autorizado()) return;
  long novo = g_srv->arg("novo").toInt();
  if (!pzem::enderecoValido(static_cast<uint8_t>(novo)) || novo > 247) {
    return responderErro("Endereço precisa estar entre 1 e 247.");
  }
  pzem::Erro e = g_acoes->trocarEndereco(static_cast<uint8_t>(novo));
  String h = cabecalho("Instalação de PZEM");
  h += e == pzem::Erro::OK ? F("<p>Endereço gravado: ") : F("<p class=erro>Falhou (");
  h += e == pzem::Erro::OK ? String(novo) : String(pzem::nomeErro(e)) + ")";
  h += F("</p><p><a href=/pzem>voltar</a></p></body></html>");
  g_srv->send(200, "text/html; charset=utf-8", h);
}

void naoEncontrado() {
  if (g_sit->modoAp) {  // portal cativo: qualquer endereço leva à configuração
    g_srv->sendHeader("Location", String("http://") + WiFi.softAPIP().toString() + "/config");
    g_srv->send(302, "text/plain", "");
    return;
  }
  g_srv->send(404, "text/plain", "nao encontrado");
}

}  // namespace

String jsonLeituras(const Situacao& s) {
  JsonDocument doc;
  doc["id"] = s.id;
  doc["nome"] = s.cfg->nome;
  doc["firmware"] = s.versao;
  doc["rssi"] = WiFi.RSSI();
  doc["ip"] = WiFi.localIP().toString();
  doc["alimentacao"] = s.redePresente ? "rede" : "usb";
  doc["mqtt"] = s.mqttConectado;
  doc["fila"] = s.fila ? s.fila->tamanho() : 0;
  char buf[32];
  if (s.ultimoEnvioMs && hora::formatarBrasilia(s.ultimoEnvioEpoch, buf, sizeof(buf))) {
    doc["ultimo_envio"] = buf;
  } else {
    doc["ultimo_envio"] = nullptr;
  }
  JsonArray canais = doc["canais"].to<JsonArray>();
  for (uint8_t i = 0; i < mapa::N_CANAIS; i++) {
    uint8_t end = s.cfg->enderecos[i];
    if (end == 0) continue;
    const CanalAoVivo& v = s.vivo[i];
    JsonObject c = canais.add<JsonObject>();
    c["canal"] = i + 1;
    c["endereco"] = end;
    c["acumulado"] = serialized(String(acumulado::kWh(s.estado->canais[i]), 3));
    c["ok"] = v.ok;
    if (v.ok) {
      c["v"] = serialized(String(v.leitura.tensao, 1));
      c["a"] = serialized(String(v.leitura.corrente, 3));
      c["w"] = serialized(String(v.leitura.potencia, 1));
      c["fp"] = serialized(String(v.leitura.fatorPotencia, 2));
      c["hz"] = serialized(String(v.leitura.frequencia, 1));
      c["alarme"] = v.leitura.alarme;
    } else {
      c["erro"] = pzem::nomeErro(v.erro);
    }
  }
  String saida;
  serializeJson(doc, saida);
  return saida;
}

void iniciarPagina(WebServer& srv, Situacao& sit, Acoes& acoes) {
  g_srv = &srv;
  g_sit = &sit;
  g_acoes = &acoes;
  srv.on("/", HTTP_GET, paginaInicial);
  srv.on("/api/leituras", HTTP_GET, apiLeituras);
  srv.on("/config", HTTP_GET, paginaConfig);
  srv.on("/salvar", HTTP_POST, salvar);
  srv.on("/reiniciar", HTTP_POST, reiniciar);
  srv.on("/pzem", HTTP_GET, paginaPzem);
  srv.on("/pzem/endereco", HTTP_POST, gravarEndereco);
  srv.onNotFound(naoEncontrado);
  srv.begin();
}
