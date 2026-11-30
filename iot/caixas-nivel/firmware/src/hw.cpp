#include "hw.h"

#include <Wire.h>

namespace hw {

static bool _rele[6] = {};

void relesSoltos() {
  for (int k = 0; k < 6; k++) {
    digitalWrite(PINO_RELE[k], LOW);
    pinMode(PINO_RELE[k], OUTPUT);
    digitalWrite(PINO_RELE[k], LOW);
    _rele[k] = false;
  }
}

void rele(int k, bool ligado) {
  if (k < 0 || k > 5) return;
  digitalWrite(PINO_RELE[k], ligado ? HIGH : LOW);
  _rele[k] = ligado;
}

bool estadoRele(int k) { return k >= 0 && k < 6 && _rele[k]; }

// ------------------------------------------------------------------ MCP23017
static const uint8_t MCP[2] = {0x20, 0x21};
enum : uint8_t { IODIRA = 0x00, IODIRB = 0x01, GPINTENA = 0x04, GPINTENB = 0x05, IOCON = 0x0A,
                 GPPUA = 0x0C, GPPUB = 0x0D, GPIOA = 0x12, OLATA = 0x14, OLATB = 0x15 };

static bool escreve(uint8_t end, uint8_t reg, uint8_t v) {
  Wire.beginTransmission(end);
  Wire.write(reg);
  Wire.write(v);
  return Wire.endTransmission() == 0;
}

static bool configurarMcp(uint8_t end) {
  bool ok = escreve(end, IOCON, 0x44);  // MIRROR (INTA = A ou B) e INT em dreno aberto (wired-OR)
  // GPA7/GPB7 sao so saida nas revisoes atuais do MCP23017: ficam como saida em nivel baixo.
  ok &= escreve(end, OLATA, 0x00);
  ok &= escreve(end, OLATB, 0x00);
  ok &= escreve(end, IODIRA, 0x7F);
  ok &= escreve(end, IODIRB, 0x7F);
  ok &= escreve(end, GPPUA, 0x7F);      // pull-up interno tambem (sobras do U7 nao ficam soltas)
  ok &= escreve(end, GPPUB, 0x7F);
  ok &= escreve(end, GPINTENA, 0x7F);   // interrupcao na mudanca (o firmware tambem le a cada 100 ms)
  ok &= escreve(end, GPINTENB, 0x7F);
  return ok;
}

static bool _mcp_ok[2] = {};

bool iniciarBarramento() {
  Wire.begin(PINO_SDA, PINO_SCL, 400000);
  Wire.setTimeOut(20);
  pinMode(PINO_MCP_INT, INPUT);
  pinMode(PINO_ADS_ALERT, INPUT);
  _mcp_ok[0] = configurarMcp(MCP[0]);
  _mcp_ok[1] = configurarMcp(MCP[1]);
  return _mcp_ok[0] && _mcp_ok[1];
}

static bool lerPortas(uint8_t end, uint8_t& a, uint8_t& b) {
  Wire.beginTransmission(end);
  Wire.write(GPIOA);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom((int)end, 2) != 2) return false;
  a = Wire.read();
  b = Wire.read();
  return true;
}

bool lerEntradas(uint32_t& ativas) {
  uint8_t a0, b0, a1, b1;
  bool ok0 = lerPortas(MCP[0], a0, b0);
  bool ok1 = lerPortas(MCP[1], a1, b1);
  if (!ok0 || !ok1) {
    // MCP pode ter reiniciado (queda de tensao): reconfigura na proxima
    if (!ok0) _mcp_ok[0] = configurarMcp(MCP[0]);
    if (!ok1) _mcp_ok[1] = configurarMcp(MCP[1]);
    return false;
  }
  // entradas 1-7: U6 GPA0-6; 8-14: U6 GPB0-6; 15-21: U7 GPA0-6; 22-24: U7 GPB0-2
  uint32_t baixo = (uint32_t)(~a0 & 0x7F) | ((uint32_t)(~b0 & 0x7F) << 7) |
                   ((uint32_t)(~a1 & 0x7F) << 14) | ((uint32_t)(~b1 & 0x07) << 21);
  ativas = baixo;
  return true;
}

// ------------------------------------------------------------------ ADS1115
static const uint8_t ADS = 0x48;

bool lerTensao(int canal, float& volts) {
  if (canal < 0 || canal > 1) return false;
  // OS=1, MUX=AINx-GND, PGA=+-4,096 V, single-shot, 128 SPS, comparador desligado
  uint16_t cfg = 0x8000 | (uint16_t)((4 + canal) << 12) | 0x0200 | 0x0100 | 0x0080 | 0x0003;
  Wire.beginTransmission(ADS);
  Wire.write(0x01);
  Wire.write(cfg >> 8);
  Wire.write(cfg & 0xFF);
  if (Wire.endTransmission() != 0) return false;
  delay(9);
  Wire.beginTransmission(ADS);
  Wire.write(0x00);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom((int)ADS, 2) != 2) return false;
  int16_t bruto = (int16_t)((Wire.read() << 8) | Wire.read());
  volts = bruto * 4.096f / 32768.0f;
  return true;
}

// ------------------------------------------------------------------ RS485 / PZEM-016
void iniciarRs485() {
  pinMode(PINO_RS485_DE, OUTPUT);
  digitalWrite(PINO_RS485_DE, LOW);
  Serial1.begin(9600, SERIAL_8N1, PINO_RS485_RX, PINO_RS485_TX);
}

cn::LeituraPzem lerPzem(uint8_t endereco) {
  uint8_t req[8];
  cn::pzemRequisicao(endereco, req);
  while (Serial1.available()) Serial1.read();
  digitalWrite(PINO_RS485_DE, HIGH);
  Serial1.write(req, sizeof req);
  Serial1.flush();
  digitalWrite(PINO_RS485_DE, LOW);
  uint8_t resp[25];
  size_t n = 0;
  uint32_t inicio = millis();
  while (n < sizeof resp && millis() - inicio < 200) {
    if (Serial1.available()) resp[n++] = (uint8_t)Serial1.read();
    else delay(1);
  }
  return cn::pzemResposta(endereco, resp, n);
}

void leds(bool ok, bool falha) {
  pinMode(PINO_LED_OK, OUTPUT);
  pinMode(PINO_LED_FALHA, OUTPUT);
  digitalWrite(PINO_LED_OK, ok ? HIGH : LOW);
  digitalWrite(PINO_LED_FALHA, falha ? HIGH : LOW);
}

}  // namespace hw
