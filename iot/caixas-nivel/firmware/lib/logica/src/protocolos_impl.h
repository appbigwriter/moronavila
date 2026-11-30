// Templates de protocolos.h
#pragma once
#include <string.h>

namespace cn {

template <typename M>
uint32_t assinatura(const M& m, const char* chave) {
  uint32_t c = crc32(reinterpret_cast<const uint8_t*>(&m), sizeof(M) - sizeof(uint32_t));
  return ~crc32(reinterpret_cast<const uint8_t*>(chave), strlen(chave), c);
}

template <typename M>
void assinar(M& m, const char* chave) {
  m.magico = MSG_MAGICO;
  m.crc = assinatura(m, chave);
}

template <typename M>
bool conferir(const M& m, uint16_t grupo, const char* chave) {
  return m.magico == MSG_MAGICO && m.grupo == grupo && m.crc == assinatura(m, chave);
}

}  // namespace cn
