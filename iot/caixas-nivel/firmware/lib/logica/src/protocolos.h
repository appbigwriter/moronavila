// Protocolos sem hardware: Modbus RTU do PZEM-016 e mensagem ESP-NOW entre as placas.
#pragma once
#include <stddef.h>
#include <stdint.h>

#include "niveis.h"

namespace cn {

// ---------------------------------------------------------------------------
// Modbus RTU (PZEM-016: 9600 8N1, funcao 0x04, registradores 0x0000..0x0009)
// ---------------------------------------------------------------------------
uint16_t crc16Modbus(const uint8_t* d, size_t n);

// Monta a requisicao "ler 10 registradores de entrada a partir de 0" (8 bytes).
size_t pzemRequisicao(uint8_t endereco, uint8_t out[8]);

struct LeituraPzem {
  bool valida = false;
  float tensao_v = 0, corrente_a = 0, potencia_w = 0, energia_wh = 0, freq_hz = 0, fp = 0;
  bool alarme = false;
};

// Interpreta a resposta (25 bytes: end, 0x04, 20, 20 bytes de dados, CRC).
LeituraPzem pzemResposta(uint8_t endereco, const uint8_t* d, size_t n);

// ---------------------------------------------------------------------------
// ESP-NOW: placa de cima -> placa de baixo (nivel da caixa R)
// ---------------------------------------------------------------------------
constexpr uint32_t MSG_MAGICO = 0x4D564E31;  // "MVN1"

#pragma pack(push, 1)
struct MsgCima {
  uint32_t magico;
  uint16_t grupo;      // identifica o par de placas (configuracao)
  uint32_t seq;
  uint8_t r15, r60, r95;  // sensores filtrados da caixa R
  uint8_t nivel_r;        // NivelR
  uint8_t b4_ligada;
  uint32_t alertas;
  uint32_t crc;           // CRC32 do conteudo + chave do par
};
// Placa de baixo -> cima (resposta, so para o painel e o alerta de enlace)
struct MsgBaixo {
  uint32_t magico;
  uint16_t grupo;
  uint32_t seq;
  uint8_t bombas;      // bit0 B1, bit1 B2, bit2 B3 ligadas
  int16_t cist_a_dpct, cist_b_dpct;  // decimos de %, -1 = invalida
  uint32_t alertas;
  uint32_t crc;
};
#pragma pack(pop)

uint32_t crc32(const uint8_t* d, size_t n, uint32_t semente = 0xFFFFFFFFu);

// Assina com a chave do par (texto da configuracao). Nao e criptografia, so
// evita aceitar mensagem de outro aparelho ou corrompida.
template <typename M>
void assinar(M& m, const char* chave);
template <typename M>
bool conferir(const M& m, uint16_t grupo, const char* chave);

}  // namespace cn

#include "protocolos_impl.h"
