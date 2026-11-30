// Quadros Modbus RTU do PZEM-016 (lógica pura, sem Arduino: testada no ambiente native).
//
// Mapa de registros: o mesmo do PZEM-004T v3 (manual Peacefair), que o PZEM-016
// declara seguir. CONFERIR no manual do PZEM-016 antes da bancada (docs/pendencias.md).
//   Função 0x04 (registros de entrada), a partir de 0x0000, 10 registros:
//     0 tensão        0,1 V
//     1-2 corrente    0,001 A   (1 = 16 bits baixos, 2 = 16 bits altos)
//     3-4 potência    0,1 W     (idem)
//     5-6 energia     1 Wh      (idem)
//     7 frequência    0,1 Hz
//     8 fator de pot. 0,01
//     9 alarme        0xFFFF = alarme, 0x0000 = normal
//   Função 0x06 (escrever um registro), registro 0x0002 = endereço Modbus (1 a 247).
//   Endereço 0xF8 = "geral": só com um PZEM ligado no barramento.
#pragma once

#include <stddef.h>
#include <stdint.h>

namespace pzem {

constexpr uint8_t FUNC_LER_ENTRADA = 0x04;
constexpr uint8_t FUNC_ESCREVER_REGISTRO = 0x06;
constexpr uint8_t ENDERECO_GERAL = 0xF8;
constexpr uint16_t REG_ENDERECO = 0x0002;
constexpr uint16_t N_REGISTROS = 10;
constexpr size_t TAM_PEDIDO = 8;
constexpr size_t TAM_RESPOSTA_LEITURA = 3 + 2 * N_REGISTROS + 2;  // 25 bytes
constexpr size_t TAM_RESPOSTA_EXCECAO = 5;

struct Leitura {
  float tensao;         // V
  float corrente;       // A
  float potencia;       // W
  uint32_t energiaWh;   // contador interno do PZEM, Wh
  float frequencia;     // Hz
  float fatorPotencia;  // 0 a 1
  bool alarme;
};

enum class Erro : uint8_t {
  OK = 0,
  CURTA,      // menos bytes que o esperado (inclui "sem resposta")
  ENDERECO,   // resposta de outro escravo
  FUNCAO,     // função diferente da pedida
  EXCECAO,    // o PZEM respondeu com exceção Modbus
  TAMANHO,    // contagem de bytes diferente de 20
  CRC,
};

const char* nomeErro(Erro e);

// CRC-16/MODBUS (polinômio 0xA001, início 0xFFFF). Vai no quadro com o byte baixo primeiro.
uint16_t crc16(const uint8_t* dados, size_t n);

bool enderecoValido(uint8_t endereco);

// Pedido de leitura dos 10 registros. Retorna o tamanho (8) ou 0 se o endereço for inválido.
size_t montarLeitura(uint8_t endereco, uint8_t* buf);

// Interpreta a resposta da leitura. `n` é quantos bytes chegaram.
Erro interpretarLeitura(const uint8_t* buf, size_t n, uint8_t endereco, Leitura& saida);

// Pedido de troca de endereço, enviado ao endereço geral (0xF8). Retorna 8 ou 0.
size_t montarTrocaEndereco(uint8_t novoEndereco, uint8_t* buf);

// A resposta da função 0x06 é o eco do pedido.
Erro conferirEco(const uint8_t* pedido, const uint8_t* resposta, size_t n);

}  // namespace pzem
