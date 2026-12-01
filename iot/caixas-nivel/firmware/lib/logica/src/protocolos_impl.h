// Templates de protocolos.h
#pragma once
#include <string.h>

namespace cn {

template <typename M>
void calcularTag(const M& m, const char* chave, uint8_t tag[TAG_BYTES]) {
  uint8_t h[32];
  hmacSha256(reinterpret_cast<const uint8_t*>(chave), strlen(chave), reinterpret_cast<const uint8_t*>(&m),
             sizeof(M) - TAG_BYTES, h);
  memcpy(tag, h, TAG_BYTES);
}

template <typename M>
void assinar(M& m, const char* chave) {
  m.magico = MSG_MAGICO;
  calcularTag(m, chave, m.tag);
}

template <typename M>
bool conferir(const M& m, uint16_t grupo, const char* chave) {
  if (m.magico != MSG_MAGICO || m.grupo != grupo) return false;
  uint8_t t[TAG_BYTES];
  calcularTag(m, chave, t);
  uint8_t dif = 0;  // comparacao em tempo constante
  for (size_t i = 0; i < TAG_BYTES; i++) dif |= (uint8_t)(t[i] ^ m.tag[i]);
  return dif == 0;
}

}  // namespace cn
