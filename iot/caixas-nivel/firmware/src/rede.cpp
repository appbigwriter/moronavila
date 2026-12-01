// Rede: Wi-Fi (VLAN 40), MQTT no broker local, ESP-NOW entre as placas e pagina local.
// Nada daqui decide bomba: se a rede cair, o controle continua (ESP-NOW e local).
#include <ArduinoJson.h>
#include <PubSubClient.h>
#include <WebServer.h>
#include <WiFi.h>
#include <esp_now.h>
#include <Preferences.h>
#include <esp_wifi.h>

#include "estado.h"

namespace {

WiFiClient tcp;
PubSubClient mqtt(tcp);
WebServer web(80);
bool modoAP = false;
uint32_t ultimaTentativaMqtt = 0, ultimaTelemetria = 0, versaoPublicada = 0;
uint8_t macPar[6];
bool temPar = false;

portMUX_TYPE muxMsg = portMUX_INITIALIZER_UNLOCKED;
cn::MsgCima msgCima;
cn::MsgBaixo msgBaixo;
uint32_t recCima = 0, recBaixo = 0;
bool temCima = false, temBaixo = false;
cn::AntiRepeticao arCima, arBaixo;  // (boot, seq) da ultima mensagem aceita de cada lado
uint32_t bootAtual = 0;

String topico(const char* suf) { return String("moronavila/" MORONA_DISPOSITIVO "/") + idPlaca + "/" + suf; }

bool lerMac(const String& s, uint8_t mac[6]) {
  unsigned v[6];
  if (sscanf(s.c_str(), "%x:%x:%x:%x:%x:%x", &v[0], &v[1], &v[2], &v[3], &v[4], &v[5]) != 6) return false;
  for (int i = 0; i < 6; i++) mac[i] = (uint8_t)v[i];
  return true;
}

// ---------------------------------------------------------------- ESP-NOW
#if ESP_ARDUINO_VERSION_MAJOR >= 3
void aoReceber(const esp_now_recv_info_t* info, const uint8_t* d, int n) {
  const uint8_t* mac = info->src_addr;
#else
void aoReceber(const uint8_t* mac, const uint8_t* d, int n) {
#endif
  if (temPar && memcmp(mac, macPar, 6) != 0) return;
  const uint32_t agora = millis();
  if (cfg.papel == Papel::Baixo && n == (int)sizeof(cn::MsgCima)) {
    cn::MsgCima m;
    memcpy(&m, d, sizeof m);
    if (!cn::conferir(m, cfg.grupo, cfg.chave_par.c_str())) return;
    portENTER_CRITICAL(&muxMsg);
    // so (boot, seq) maior que o ultimo aceito: repeticao de mensagem gravada e descartada
    if (arCima.aceitar(m.boot, m.seq)) {
      msgCima = m;
      recCima = agora;
      temCima = true;
    }
    portEXIT_CRITICAL(&muxMsg);
  } else if (cfg.papel == Papel::Cima && n == (int)sizeof(cn::MsgBaixo)) {
    cn::MsgBaixo m;
    memcpy(&m, d, sizeof m);
    if (!cn::conferir(m, cfg.grupo, cfg.chave_par.c_str())) return;
    portENTER_CRITICAL(&muxMsg);
    if (arBaixo.aceitar(m.boot, m.seq)) {
      msgBaixo = m;
      recBaixo = agora;
      temBaixo = true;
    }
    portEXIT_CRITICAL(&muxMsg);
  }
}

void iniciarEspNow() {
  if (esp_now_init() != ESP_OK) {
    Serial.println("[rede] ESP-NOW nao iniciou");
    return;
  }
  esp_now_register_recv_cb(aoReceber);
  esp_now_peer_info_t p = {};
  temPar = lerMac(cfg.par_mac, macPar);
  if (temPar) memcpy(p.peer_addr, macPar, 6);
  else memset(p.peer_addr, 0xFF, 6);  // broadcast
  p.channel = 0;                       // canal atual do radio
  p.encrypt = false;
  esp_now_add_peer(&p);
}

// ---------------------------------------------------------------- JSON do estado
void jsonEstado(JsonDocument& d) {
  Estado s;
  if (xSemaphoreTake(mtxEstado, pdMS_TO_TICKS(50)) != pdTRUE) return;
  s = estado;
  xSemaphoreGive(mtxEstado);
  const bool cima = cfg.papel == Papel::Cima;
  d["papel"] = cima ? "cima" : "baixo";
  d["fw"] = FW_VERSAO;
  d["uptime_s"] = millis() / 1000;
  d["rssi"] = WiFi.RSSI();
  uint8_t prim;
  wifi_second_chan_t sec;
  esp_wifi_get_channel(&prim, &sec);
  d["canal"] = prim;
  d["canal_configurado"] = cfg.canal;
  d["entradas_validas"] = s.valido;
  d["expansores_ok"] = s.mcp_ok;
  char hex[12];
  snprintf(hex, sizeof hex, "0x%06lX", (unsigned long)s.entradas);
  d["entradas"] = hex;
  if (cima) {
    JsonArray cx = d["caixas"].to<JsonArray>();
    for (int i = 0; i < cn::N_CAIXAS; i++) {
      JsonObject o = cx.add<JsonObject>();
      o["n"] = i + 1;
      o["faixa"] = cn::nomeFaixa(s.faixa[i]);
    }
    JsonObject r = d["caixa_r"].to<JsonObject>();
    r["nivel"] = cn::nomeNivelR(s.nivel_r);
    r["s15"] = s.r15;
    r["s60"] = s.r60;
    r["s95"] = s.r95;
    JsonObject en = d["enlace_baixo"].to<JsonObject>();
    en["recebido"] = s.baixo_recebido;
    en["idade_s"] = s.baixo_idade_s;
  } else {
    JsonArray ci = d["cisternas"].to<JsonArray>();
    const char* nome[2] = {"A", "B"};
    float litros[2] = {cfg.litros_a, cfg.litros_b};
    for (int i = 0; i < 2; i++) {
      JsonObject o = ci.add<JsonObject>();
      o["id"] = nome[i];
      o["valida"] = s.cist[i].valida;
      o["mA"] = serialized(String(s.cist[i].mA, 2));
      if (s.cist[i].valida) {
        o["pct"] = serialized(String(s.cist[i].pct, 1));
        o["litros"] = (int)(s.cist[i].pct / 100.0f * litros[i]);
      }
    }
    JsonObject en = d["enlace_cima"].to<JsonObject>();
    en["recebido"] = s.cima_recebida;
    en["idade_s"] = s.cima_idade_s;
    en["nivel_r"] = cn::nomeNivelR(s.cima_nivel_r);
    static const char* fb3[3] = {"parada", "como_b1", "como_b2"};
    d["funcao_b3"] = fb3[(int)s.funcao_b3 % 3];
  }
  JsonArray bs = d["bombas"].to<JsonArray>();
  for (int i = 0; i < (cima ? 1 : 3); i++) {
    const EstadoBomba& b = s.bomba[i];
    JsonObject o = bs.add<JsonObject>();
    o["id"] = b.id;
    o["ligada"] = b.ligada;
    o["modo"] = cn::nomeModo(b.modo);
    o["falha"] = cn::nomeFalha(b.falha);
    o["motivo"] = cn::nomeMotivo(b.motivo);
    o["medidor_ok"] = b.medidor_ok;
    o["corrente_a"] = serialized(String(b.corrente_a, 3));
    o["potencia_w"] = serialized(String(b.potencia_w, 1));
    o["energia_wh"] = b.energia_wh;
    o["tensao_v"] = serialized(String(b.tensao_v, 1));
    o["rele_liga"] = b.rele_liga;
    o["rele_bloqueio"] = b.rele_bloqueio;
  }
  JsonArray al = d["alertas"].to<JsonArray>();
  for (int b = 0; b < cn::N_ALERTAS; b++)
    if (s.alertas & (1u << b)) al.add(cn::nomeAlerta(b));
}

// ---------------------------------------------------------------- comandos
// {"cmd":"bomba","bomba":"B1","acao":"liga|desliga|auto","minutos":10}
// {"cmd":"reset_falha","bomba":"B1"}
// {"cmd":"publicar"}            telemetria imediata
// {"cmd":"reiniciar"}
// {"cmd":"config","valores":{"chave":"valor",...}}   grava na NVS e reinicia
String tratarComando(JsonDocument& d) {
  const char* cmd = d["cmd"] | "";
  if (!strcmp(cmd, "bomba") || !strcmp(cmd, "reset_falha")) {
    int i = indiceBomba(d["bomba"] | "");
    if (i < 0) return "bomba inexistente nesta placa";
    Comando c = {};
    c.bomba = (int8_t)i;
    c.minutos = d["minutos"] | 0;
    if (!strcmp(cmd, "reset_falha")) c.tipo = TipoCmd::ResetFalha;
    else {
      const char* a = d["acao"] | "";
      if (!strcmp(a, "liga")) c.tipo = TipoCmd::Liga;
      else if (!strcmp(a, "desliga")) c.tipo = TipoCmd::Desliga;
      else if (!strcmp(a, "auto")) c.tipo = TipoCmd::Auto;
      else return "acao deve ser liga, desliga ou auto";
    }
    return xQueueSend(filaComandos, &c, 0) == pdTRUE ? "" : "fila cheia";
  }
  if (!strcmp(cmd, "publicar")) {
    ultimaTelemetria = 0;
    return "";
  }
  if (!strcmp(cmd, "reiniciar")) {
    delay(200);
    ESP.restart();
  }
  if (!strcmp(cmd, "config")) {
    Config novo = cfg;
    for (JsonPair kv : d["valores"].as<JsonObject>()) {
      String err = configAplicar(novo, kv.key().c_str(), kv.value().as<String>());
      if (err.length()) return err;
    }
    if (!configSalvar(novo)) return "falha ao gravar";
    delay(200);
    ESP.restart();
  }
  return "comando desconhecido";
}

void aoMqtt(char*, byte* payload, unsigned int len) {
  JsonDocument d;
  if (deserializeJson(d, payload, len)) return;
  String err = tratarComando(d);
  JsonDocument r;
  r["cmd"] = d["cmd"];
  r["ok"] = err.length() == 0;
  if (err.length()) r["erro"] = err;
  String s;
  serializeJson(r, s);
  mqtt.publish(topico("cmd/resposta").c_str(), s.c_str());
}

void conectarMqtt() {
  if (WiFi.status() != WL_CONNECTED || mqtt.connected()) return;
  if (millis() - ultimaTentativaMqtt < 5000) return;
  ultimaTentativaMqtt = millis();
  String cid = String(MORONA_DISPOSITIVO "-") + idPlaca;
  String tEstado = topico("estado");
  if (mqtt.connect(cid.c_str(), cfg.mqtt_usuario.c_str(), cfg.mqtt_senha.c_str(), tEstado.c_str(), 1, true,
                   "offline")) {
    mqtt.publish(tEstado.c_str(), "online", true);
    mqtt.subscribe(topico("cmd").c_str(), 1);
    ultimaTelemetria = 0;
  }
}

void publicarTelemetria() {
  JsonDocument d;
  jsonEstado(d);
  String s;
  serializeJson(d, s);
  mqtt.publish(topico("telemetria").c_str(), s.c_str());
}

void publicarEventos() {
  Evento ev;
  while (mqtt.connected() && xQueueReceive(filaEventos, &ev, 0) == pdTRUE) {
    JsonDocument d;
    d["bomba"] = ev.bomba;
    d["acao"] = ev.ligou ? "liga" : (ev.motivo == cn::Motivo::RecusadoProtecao ||
                                     ev.motivo == cn::Motivo::RecusadoIntervalo) ? "recusado" : "desliga";
    d["motivo"] = cn::nomeMotivo(ev.motivo);
    if (!ev.ligou) {
      d["duracao_s"] = ev.duracao_s;
      d["corrente_media_a"] = serialized(String(ev.corrente_media_a, 2));
      d["kwh"] = serialized(String(ev.kwh, 3));
    }
    d["uptime_s"] = millis() / 1000;
    String s;
    serializeJson(d, s);
    mqtt.publish(topico("evento").c_str(), s.c_str());
  }
}

// ---------------------------------------------------------------- pagina local
const char PAGINA[] PROGMEM = R"HTML(<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Controlador de bombas</title>
<style>body{font-family:system-ui,sans-serif;margin:16px;max-width:760px}pre{background:#f3f3f3;padding:8px;overflow:auto}
button{margin:2px;padding:6px 10px}textarea{width:100%;height:9em}</style></head><body>
<h1>Controlador de bombas</h1><p id="cab"></p><pre id="est">carregando...</pre>
<h2>Comandos</h2><div id="cmds"></div>
<h2>Configuracao</h2><p>Uma linha por item, <code>chave=valor</code>. Grava e reinicia a placa (os reles soltam durante o reinicio).</p>
<pre id="cfg"></pre><textarea id="nova" placeholder="papel=baixo"></textarea><br><button onclick="salvar()">Gravar e reiniciar</button>
<script>
async function est(){const r=await fetch('/api/estado');const j=await r.json();
document.getElementById('est').textContent=JSON.stringify(j,null,1);
document.getElementById('cab').textContent='Papel: '+j.papel+' | fw '+j.fw+' | alertas: '+(j.alertas.join(', ')||'nenhum');
const c=document.getElementById('cmds');if(!c.dataset.ok){c.dataset.ok=1;for(const b of j.bombas){
for(const a of ['liga','desliga','auto']){const x=document.createElement('button');x.textContent=b.id+' '+a;
x.onclick=()=>cmd({cmd:'bomba',bomba:b.id,acao:a,minutos:10});c.appendChild(x);}
const y=document.createElement('button');y.textContent=b.id+' reset falha';y.onclick=()=>cmd({cmd:'reset_falha',bomba:b.id});c.appendChild(y);}}}
async function cmd(o){const r=await fetch('/api/cmd',{method:'POST',body:JSON.stringify(o)});alert(await r.text());est();}
async function cfg(){const r=await fetch('/api/config');document.getElementById('cfg').textContent=JSON.stringify(await r.json(),null,1);}
async function salvar(){const r=await fetch('/api/config',{method:'POST',body:document.getElementById('nova').value});alert(await r.text());}
est();cfg();setInterval(est,5000);
</script></body></html>)HTML";

bool autorizado(bool escrita) {
  if (cfg.pagina_senha.length() == 0) return modoAP || !escrita;  // sem senha: so leitura (ou primeiro uso no AP)
  if (web.authenticate("admin", cfg.pagina_senha.c_str())) return true;
  web.requestAuthentication();
  return false;
}

void iniciarWeb() {
  web.on("/", HTTP_GET, [] {
    if (autorizado(false)) web.send_P(200, "text/html; charset=utf-8", PAGINA);
  });
  web.on("/api/estado", HTTP_GET, [] {
    if (!autorizado(false)) return;
    JsonDocument d;
    jsonEstado(d);
    String s;
    serializeJson(d, s);
    web.send(200, "application/json", s);
  });
  web.on("/api/config", HTTP_GET, [] {
    if (autorizado(false)) web.send(200, "application/json", configJson(cfg, false));
  });
  web.on("/api/config", HTTP_POST, [] {
    if (!autorizado(true)) return;
    Config novo = cfg;
    String corpo = web.arg("plain");
    int ini = 0;
    while (ini < (int)corpo.length()) {
      int fim = corpo.indexOf('\n', ini);
      if (fim < 0) fim = corpo.length();
      String linha = corpo.substring(ini, fim);
      linha.trim();
      ini = fim + 1;
      int eq = linha.indexOf('=');
      if (linha.length() == 0 || eq < 1) continue;
      String err = configAplicar(novo, linha.substring(0, eq), linha.substring(eq + 1));
      if (err.length()) {
        web.send(400, "text/plain; charset=utf-8", err);
        return;
      }
    }
    if (!configSalvar(novo)) {
      web.send(500, "text/plain", "falha ao gravar");
      return;
    }
    web.send(200, "text/plain; charset=utf-8", "gravado; reiniciando");
    delay(300);
    ESP.restart();
  });
  web.on("/api/cmd", HTTP_POST, [] {
    if (!autorizado(true)) return;
    JsonDocument d;
    if (deserializeJson(d, web.arg("plain"))) {
      web.send(400, "text/plain", "JSON invalido");
      return;
    }
    String err = tratarComando(d);
    web.send(err.length() ? 400 : 200, "text/plain; charset=utf-8", err.length() ? err : "ok");
  });
  web.begin();
}

}  // namespace

bool ultimaMsgCima(cn::MsgCima& m, uint32_t& recebido_em) {
  portENTER_CRITICAL(&muxMsg);
  bool ok = temCima;
  m = msgCima;
  recebido_em = recCima;
  portEXIT_CRITICAL(&muxMsg);
  return ok;
}

bool ultimaMsgBaixo(cn::MsgBaixo& m, uint32_t& recebido_em) {
  portENTER_CRITICAL(&muxMsg);
  bool ok = temBaixo;
  m = msgBaixo;
  recebido_em = recBaixo;
  portEXIT_CRITICAL(&muxMsg);
  return ok;
}

void espnowEnviar(const uint8_t* dados, size_t n) {
  static const uint8_t bcast[6] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};
  esp_now_send(temPar ? macPar : bcast, dados, n);
}

int indiceBomba(const char* id) {
  if (cfg.papel == Papel::Cima) return strcmp(id, "B4") == 0 ? 0 : -1;
  if (!strcmp(id, "B1")) return 0;
  if (!strcmp(id, "B2")) return 1;
  if (!strcmp(id, "B3")) return 2;
  return -1;
}

uint32_t contadorBoot() { return bootAtual; }

void redeIniciar() {
  {  // contador de boot: persiste na NVS e so cresce (parte da anti-repeticao do ESP-NOW)
    Preferences p;
    p.begin("cn_msg", false);
    bootAtual = p.getUInt("boot", 0) + 1;
    p.putUInt("boot", bootAtual);
    p.end();
  }
  if (cfg.wifi_ssid.length() == 0) {
    // Primeiro uso: ponto de acesso proprio no canal configurado, para a pagina local.
    modoAP = true;
    WiFi.mode(WIFI_AP_STA);
    String nome = String("caixas-nivel-") + idPlaca;
    WiFi.softAP(nome.c_str(), "moronavila", cfg.canal);
  } else {
    WiFi.mode(WIFI_STA);
    WiFi.setAutoReconnect(true);
    WiFi.setSleep(false);
    WiFi.begin(cfg.wifi_ssid.c_str(), cfg.wifi_senha.c_str());
  }
  esp_wifi_set_channel(cfg.canal, WIFI_SECOND_CHAN_NONE);
  iniciarEspNow();
  mqtt.setServer(cfg.mqtt_host.c_str(), cfg.mqtt_porta);
  mqtt.setBufferSize(1536);
  mqtt.setSocketTimeout(3);
  mqtt.setCallback(aoMqtt);
  iniciarWeb();
}

void redeTarefa(void*) {
  for (;;) {
    web.handleClient();
    conectarMqtt();
    if (mqtt.connected()) {
      mqtt.loop();
      uint32_t versao;
      if (xSemaphoreTake(mtxEstado, pdMS_TO_TICKS(20)) == pdTRUE) {
        versao = estado.versao;
        xSemaphoreGive(mtxEstado);
        if (versao != versaoPublicada || ultimaTelemetria == 0 || millis() - ultimaTelemetria >= 60000) {
          versaoPublicada = versao;
          ultimaTelemetria = millis();
          publicarTelemetria();
        }
      }
      publicarEventos();
    }
    vTaskDelay(pdMS_TO_TICKS(10));
  }
}
