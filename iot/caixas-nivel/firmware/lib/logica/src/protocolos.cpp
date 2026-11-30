#include "protocolos.h"

namespace cn {

uint16_t crc16Modbus(const uint8_t* d, size_t n) {
  uint16_t crc = 0xFFFF;
  for (size_t i = 0; i < n; i++) {
    crc ^= d[i];
    for (int b = 0; b < 8; b++) crc = (crc & 1) ? (uint16_t)((crc >> 1) ^ 0xA001) : (uint16_t)(crc >> 1);
  }
  return crc;
}

size_t pzemRequisicao(uint8_t endereco, uint8_t out[8]) {
  out[0] = endereco;
  out[1] = 0x04;
  out[2] = 0x00;
  out[3] = 0x00;
  out[4] = 0x00;
  out[5] = 0x0A;
  uint16_t crc = crc16Modbus(out, 6);
  out[6] = (uint8_t)(crc & 0xFF);
  out[7] = (uint8_t)(crc >> 8);
  return 8;
}

static uint16_t reg(const uint8_t* dados, int i) { return (uint16_t)((dados[2 * i] << 8) | dados[2 * i + 1]); }
// Valores de 32 bits do PZEM: palavra baixa primeiro
static uint32_t reg32(const uint8_t* dados, int i) { return (uint32_t)reg(dados, i) | ((uint32_t)reg(dados, i + 1) << 16); }

LeituraPzem pzemResposta(uint8_t endereco, const uint8_t* d, size_t n) {
  LeituraPzem l;
  if (n < 25 || d[0] != endereco || d[1] != 0x04 || d[2] != 20) return l;
  uint16_t crc = crc16Modbus(d, 23);
  if (d[23] != (crc & 0xFF) || d[24] != (crc >> 8)) return l;
  const uint8_t* r = d + 3;
  l.tensao_v = reg(r, 0) / 10.0f;
  l.corrente_a = reg32(r, 1) / 1000.0f;
  l.potencia_w = reg32(r, 3) / 10.0f;
  l.energia_wh = (float)reg32(r, 5);
  l.freq_hz = reg(r, 7) / 10.0f;
  l.fp = reg(r, 8) / 100.0f;
  l.alarme = reg(r, 9) != 0;
  l.valida = true;
  return l;
}

uint32_t crc32(const uint8_t* d, size_t n, uint32_t semente) {
  uint32_t c = semente;
  for (size_t i = 0; i < n; i++) {
    c ^= d[i];
    for (int b = 0; b < 8; b++) c = (c & 1) ? (c >> 1) ^ 0xEDB88320u : c >> 1;
  }
  return c;
}

}  // namespace cn
