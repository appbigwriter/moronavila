// Total acumulado por canal a partir do contador de energia do PZEM (lógica pura).
//
// O PZEM guarda o próprio contador (Wh) mesmo sem energia. A placa soma as diferenças
// entre leituras num total próprio, que nunca diminui. Regras:
//  - primeira leitura de um canal (instalação ou PZEM trocado no mapa): só marca a base;
//  - contador subiu: soma a diferença, se ela for possível no tempo decorrido;
//  - contador desceu (PZEM zerado, trocado ou contador estourou): soma a leitura nova
//    (o que ele contou desde o zero), se for possível no tempo decorrido;
//  - salto impossível (mais que 100 A x 260 V no intervalo): não soma, só troca a base.
// O sistema faz a mesma proteção do lado dele (medicao-por-unidade.md, "Antifraude").
#pragma once

#include <stdint.h>

namespace acumulado {

// 100 A x 260 V: o máximo que um PZEM-016 mede.
constexpr uint32_t POTENCIA_MAX_W = 26000;
// Tempo desconhecido (placa religada sem hora certa): limita a 7 dias de potência máxima.
constexpr uint32_t SEM_TEMPO = 0xFFFFFFFFu;
constexpr uint32_t TEMPO_MAX_S = 7u * 24u * 3600u;

struct Canal {
  int64_t totalWh = 0;         // total da placa, nunca diminui
  uint32_t ultimoBrutoWh = 0;  // último contador lido do PZEM
  bool temBase = false;
};

enum class Evento : uint8_t {
  PRIMEIRA_LEITURA,  // só marcou a base
  NORMAL,            // somou a diferença
  CONTADOR_ZEROU,    // contador desceu; somou a leitura nova
  SALTO_DESCARTADO,  // diferença impossível; nada somado, base trocada
};

const char* nomeEvento(Evento e);

// Maior consumo possível (Wh) em `segundos`, com 2 Wh de folga pela resolução do PZEM.
uint32_t limitePlausivelWh(uint32_t segundos);

// Atualiza o canal com uma leitura nova. `segundos` = tempo desde a leitura anterior
// bem-sucedida desse canal, ou SEM_TEMPO.
Evento atualizar(Canal& canal, uint32_t brutoWh, uint32_t segundos);

// Canal trocou de PZEM (mapa alterado): mantém o total, esquece a base.
void novaBase(Canal& canal);

inline double kWh(const Canal& c) { return static_cast<double>(c.totalWh) / 1000.0; }

}  // namespace acumulado
