#include "protocolos.h"

#include <string.h>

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

// ---------------------------------------------------------------------------
// SHA-256 e HMAC-SHA256
// ---------------------------------------------------------------------------
static const uint32_t K256[64] = {
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
    0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
    0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2};

static uint32_t rotd(uint32_t x, int n) { return (x >> n) | (x << (32 - n)); }

namespace {
struct Sha256 {
  uint32_t h[8] = {0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19};
  uint8_t buf[64];
  size_t nbuf = 0;
  uint64_t total = 0;

  void bloco(const uint8_t* p) {
    uint32_t w[64];
    for (int i = 0; i < 16; i++)
      w[i] = ((uint32_t)p[4 * i] << 24) | ((uint32_t)p[4 * i + 1] << 16) | ((uint32_t)p[4 * i + 2] << 8) | p[4 * i + 3];
    for (int i = 16; i < 64; i++) {
      uint32_t s0 = rotd(w[i - 15], 7) ^ rotd(w[i - 15], 18) ^ (w[i - 15] >> 3);
      uint32_t s1 = rotd(w[i - 2], 17) ^ rotd(w[i - 2], 19) ^ (w[i - 2] >> 10);
      w[i] = w[i - 16] + s0 + w[i - 7] + s1;
    }
    uint32_t a = h[0], b = h[1], c = h[2], d = h[3], e = h[4], f = h[5], g = h[6], hh = h[7];
    for (int i = 0; i < 64; i++) {
      uint32_t t1 = hh + (rotd(e, 6) ^ rotd(e, 11) ^ rotd(e, 25)) + ((e & f) ^ (~e & g)) + K256[i] + w[i];
      uint32_t t2 = (rotd(a, 2) ^ rotd(a, 13) ^ rotd(a, 22)) + ((a & b) ^ (a & c) ^ (b & c));
      hh = g; g = f; f = e; e = d + t1; d = c; c = b; b = a; a = t1 + t2;
    }
    h[0] += a; h[1] += b; h[2] += c; h[3] += d; h[4] += e; h[5] += f; h[6] += g; h[7] += hh;
  }

  void add(const uint8_t* d, size_t n) {
    total += n;
    while (n) {
      size_t k = 64 - nbuf < n ? 64 - nbuf : n;
      memcpy(buf + nbuf, d, k);
      nbuf += k; d += k; n -= k;
      if (nbuf == 64) {
        bloco(buf);
        nbuf = 0;
      }
    }
  }

  void fim(uint8_t out[32]) {
    const uint64_t bits = total * 8;
    uint8_t um = 0x80, zero = 0;
    add(&um, 1);
    while (nbuf != 56) add(&zero, 1);
    uint8_t len[8];
    for (int i = 0; i < 8; i++) len[i] = (uint8_t)(bits >> (56 - 8 * i));
    add(len, 8);
    for (int i = 0; i < 8; i++) {
      out[4 * i] = (uint8_t)(h[i] >> 24);
      out[4 * i + 1] = (uint8_t)(h[i] >> 16);
      out[4 * i + 2] = (uint8_t)(h[i] >> 8);
      out[4 * i + 3] = (uint8_t)h[i];
    }
  }
};
}  // namespace

void sha256(const uint8_t* d, size_t n, uint8_t out[32]) {
  Sha256 s;
  s.add(d, n);
  s.fim(out);
}

void hmacSha256(const uint8_t* chave, size_t nchave, const uint8_t* d, size_t n, uint8_t out[32]) {
  uint8_t k[64] = {0};
  if (nchave > 64) sha256(chave, nchave, k);
  else if (nchave) memcpy(k, chave, nchave);
  uint8_t ipad[64], opad[64];
  for (int i = 0; i < 64; i++) {
    ipad[i] = k[i] ^ 0x36;
    opad[i] = k[i] ^ 0x5c;
  }
  uint8_t interno[32];
  Sha256 a;
  a.add(ipad, 64);
  a.add(d, n);
  a.fim(interno);
  Sha256 b;
  b.add(opad, 64);
  b.add(interno, 32);
  b.fim(out);
}

}  // namespace cn
