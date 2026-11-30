#include "mapa.h"

#include <stdio.h>

namespace mapa {

bool ler(const char* texto, uint8_t saida[N_CANAIS]) {
  uint8_t novo[N_CANAIS] = {0};
  uint8_t canal = 0;
  int valor = -1;  // -1 = item vazio
  for (const char* p = texto;; p++) {
    const char c = *p;
    if (c >= '0' && c <= '9') {
      valor = (valor < 0 ? 0 : valor) * 10 + (c - '0');
      if (valor > 247) return false;
    } else if (c == ',' || c == '\0') {
      if (canal >= N_CANAIS) {
        if (valor > 0) return false;  // nono item com endereço
      } else {
        novo[canal] = static_cast<uint8_t>(valor < 0 ? 0 : valor);
      }
      canal++;
      valor = -1;
      if (c == '\0') break;
    } else if (c != ' ') {
      return false;
    }
  }
  for (uint8_t i = 0; i < N_CANAIS; i++) {
    for (uint8_t j = i + 1; j < N_CANAIS; j++) {
      if (novo[i] != 0 && novo[i] == novo[j]) return false;
    }
  }
  for (uint8_t i = 0; i < N_CANAIS; i++) saida[i] = novo[i];
  return true;
}

void escrever(const uint8_t m[N_CANAIS], char* buf, size_t tam) {
  int ultimo = -1;
  for (int i = 0; i < N_CANAIS; i++) {
    if (m[i] != 0) ultimo = i;
  }
  size_t pos = 0;
  buf[0] = '\0';
  for (int i = 0; i <= ultimo && pos < tam; i++) {
    int n = snprintf(buf + pos, tam - pos, i == 0 ? "%u" : ",%u", static_cast<unsigned>(m[i]));
    if (n < 0) break;
    pos += static_cast<size_t>(n);
  }
}

uint8_t ativos(const uint8_t m[N_CANAIS]) {
  uint8_t bits = 0;
  for (uint8_t i = 0; i < N_CANAIS; i++) {
    if (m[i] != 0) bits = static_cast<uint8_t>(bits | (1u << i));
  }
  return bits;
}

}  // namespace mapa
