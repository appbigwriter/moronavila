#include "acumulado.h"

namespace acumulado {

const char* nomeEvento(Evento e) {
  switch (e) {
    case Evento::PRIMEIRA_LEITURA: return "primeira_leitura";
    case Evento::NORMAL: return "normal";
    case Evento::CONTADOR_ZEROU: return "contador_zerou";
    case Evento::SALTO_DESCARTADO: return "salto_descartado";
  }
  return "?";
}

uint32_t limitePlausivelWh(uint32_t segundos) {
  if (segundos == SEM_TEMPO || segundos > TEMPO_MAX_S) segundos = TEMPO_MAX_S;
  uint64_t wh = static_cast<uint64_t>(POTENCIA_MAX_W) * segundos / 3600u;
  return static_cast<uint32_t>(wh + 2u);
}

Evento atualizar(Canal& canal, uint32_t brutoWh, uint32_t segundos) {
  if (!canal.temBase) {
    canal.ultimoBrutoWh = brutoWh;
    canal.temBase = true;
    return Evento::PRIMEIRA_LEITURA;
  }
  const uint32_t limite = limitePlausivelWh(segundos);
  Evento evento;
  uint32_t somar;
  if (brutoWh >= canal.ultimoBrutoWh) {
    somar = brutoWh - canal.ultimoBrutoWh;
    evento = Evento::NORMAL;
  } else {
    somar = brutoWh;
    evento = Evento::CONTADOR_ZEROU;
  }
  if (somar > limite) {
    somar = 0;
    evento = Evento::SALTO_DESCARTADO;
  }
  canal.totalWh += somar;
  canal.ultimoBrutoWh = brutoWh;
  return evento;
}

void novaBase(Canal& canal) { canal.temBase = false; }

}  // namespace acumulado
