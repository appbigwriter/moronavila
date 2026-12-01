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
constexpr uint32_t MSG_MAGICO = 0x4D564E32;  // "MVN2" (v2: HMAC-SHA256 + boot/seq)
constexpr size_t TAG_BYTES = 8;              // HMAC-SHA256 truncado em 64 bits

#pragma pack(push, 1)
struct MsgCima {
  uint32_t magico;
  uint16_t grupo;      // identifica o par de placas (configuracao)
  uint32_t boot;       // contador de boot do remetente (NVS, so cresce)
  uint32_t seq;        // cresce a cada mensagem dentro do mesmo boot
  uint8_t r15, r60, r95;  // sensores filtrados da caixa R
  uint8_t nivel_r;        // NivelR
  uint8_t b4_ligada;
  uint32_t alertas;
  uint8_t tag[TAG_BYTES]; // HMAC-SHA256 (truncado) de tudo acima, com a chave do par
};
// Placa de baixo -> cima (resposta, so para o painel e o alerta de enlace)
struct MsgBaixo {
  uint32_t magico;
  uint16_t grupo;
  uint32_t boot;
  uint32_t seq;
  uint8_t bombas;      // bit0 B1, bit1 B2, bit2 B3 ligadas
  int16_t cist_a_dpct, cist_b_dpct;  // decimos de %, -1 = invalida
  uint32_t alertas;
  uint8_t tag[TAG_BYTES];
};
#pragma pack(pop)

uint32_t crc32(const uint8_t* d, size_t n, uint32_t semente = 0xFFFFFFFFu);

// SHA-256 e HMAC-SHA256 (FIPS 180-4 / RFC 2104), sem dependencia de hardware.
void sha256(const uint8_t* d, size_t n, uint8_t out[32]);
void hmacSha256(const uint8_t* chave, size_t nchave, const uint8_t* d, size_t n, uint8_t out[32]);

// Anti-repeticao por par: aceita so (boot, seq) estritamente maior que o ultimo aceito.
// O boot vem de um contador gravado na NVS do remetente, entao uma mensagem gravada
// antes de um reinicio nunca vale depois dele.
struct AntiRepeticao {
  bool tem = false;
  uint32_t boot = 0, seq = 0;
  bool aceitar(uint32_t b, uint32_t s) {
    if (tem && (b < boot || (b == boot && s <= seq))) return false;
    tem = true;
    boot = b;
    seq = s;
    return true;
  }
};

// Assina com a chave do par (texto da configuracao): HMAC-SHA256 truncado, autentica
// o remetente e a integridade. Nao cifra o conteudo.
template <typename M>
void assinar(M& m, const char* chave);
template <typename M>
bool conferir(const M& m, uint16_t grupo, const char* chave);

}  // namespace cn

#include "protocolos_impl.h"
