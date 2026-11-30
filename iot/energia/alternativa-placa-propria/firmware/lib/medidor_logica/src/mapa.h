// Mapa canal -> endereço Modbus do PZEM (lógica pura). Texto da página de configuração:
// "1,2,3" = canal 1 no endereço 1, canal 2 no 2, canal 3 no 3; "0" ou vazio = canal sem PZEM.
#pragma once

#include <stddef.h>
#include <stdint.h>

#include "fila.h"

namespace mapa {

constexpr uint8_t N_CANAIS = fila::MAX_CANAIS;

// Interpreta o texto. Falha (sem mexer em `saida`) se houver mais de 8 itens, endereço fora
// de 0..247, lixo no texto ou o mesmo endereço em dois canais.
bool ler(const char* texto, uint8_t saida[N_CANAIS]);

// Escreve o mapa como texto ("1,2,0,0,0,0,0,0" vira "1,2"). `tam` >= 33.
void escrever(const uint8_t mapa[N_CANAIS], char* buf, size_t tam);

uint8_t ativos(const uint8_t mapa[N_CANAIS]);  // bit i = canal i+1 com PZEM

}  // namespace mapa
