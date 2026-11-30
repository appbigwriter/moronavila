#include "modbus_pzem.h"

namespace pzem {

namespace {

uint16_t registro(const uint8_t* dados, size_t i) {
  // registros em big-endian
  return static_cast<uint16_t>((dados[2 * i] << 8) | dados[2 * i + 1]);
}

uint32_t par32(const uint8_t* dados, size_t baixo) {
  return static_cast<uint32_t>(registro(dados, baixo)) |
         (static_cast<uint32_t>(registro(dados, baixo + 1)) << 16);
}

void anexarCrc(uint8_t* buf, size_t n) {
  uint16_t c = crc16(buf, n);
  buf[n] = static_cast<uint8_t>(c & 0xFF);
  buf[n + 1] = static_cast<uint8_t>(c >> 8);
}

bool crcConfere(const uint8_t* buf, size_t n) {
  if (n < 3) return false;
  uint16_t c = crc16(buf, n - 2);
  return buf[n - 2] == (c & 0xFF) && buf[n - 1] == (c >> 8);
}

}  // namespace

const char* nomeErro(Erro e) {
  switch (e) {
    case Erro::OK: return "ok";
    case Erro::CURTA: return "sem resposta";
    case Erro::ENDERECO: return "endereco";
    case Erro::FUNCAO: return "funcao";
    case Erro::EXCECAO: return "excecao";
    case Erro::TAMANHO: return "tamanho";
    case Erro::CRC: return "crc";
  }
  return "?";
}

uint16_t crc16(const uint8_t* dados, size_t n) {
  uint16_t crc = 0xFFFF;
  for (size_t i = 0; i < n; i++) {
    crc ^= dados[i];
    for (int b = 0; b < 8; b++) {
      if (crc & 1) {
        crc = static_cast<uint16_t>((crc >> 1) ^ 0xA001);
      } else {
        crc = static_cast<uint16_t>(crc >> 1);
      }
    }
  }
  return crc;
}

bool enderecoValido(uint8_t endereco) { return endereco >= 1 && endereco <= 0xF7; }

size_t montarLeitura(uint8_t endereco, uint8_t* buf) {
  if (!enderecoValido(endereco)) return 0;
  buf[0] = endereco;
  buf[1] = FUNC_LER_ENTRADA;
  buf[2] = 0x00;  // registro inicial 0x0000
  buf[3] = 0x00;
  buf[4] = 0x00;  // quantidade
  buf[5] = static_cast<uint8_t>(N_REGISTROS);
  anexarCrc(buf, 6);
  return TAM_PEDIDO;
}

Erro interpretarLeitura(const uint8_t* buf, size_t n, uint8_t endereco, Leitura& saida) {
  if (n >= TAM_RESPOSTA_EXCECAO && buf[1] == (FUNC_LER_ENTRADA | 0x80)) {
    if (!crcConfere(buf, TAM_RESPOSTA_EXCECAO)) return Erro::CRC;
    return buf[0] == endereco ? Erro::EXCECAO : Erro::ENDERECO;
  }
  if (n < TAM_RESPOSTA_LEITURA) return Erro::CURTA;
  if (!crcConfere(buf, TAM_RESPOSTA_LEITURA)) return Erro::CRC;
  if (buf[0] != endereco) return Erro::ENDERECO;
  if (buf[1] != FUNC_LER_ENTRADA) return Erro::FUNCAO;
  if (buf[2] != 2 * N_REGISTROS) return Erro::TAMANHO;

  const uint8_t* d = buf + 3;
  saida.tensao = registro(d, 0) / 10.0f;
  saida.corrente = par32(d, 1) / 1000.0f;
  saida.potencia = par32(d, 3) / 10.0f;
  saida.energiaWh = par32(d, 5);
  saida.frequencia = registro(d, 7) / 10.0f;
  saida.fatorPotencia = registro(d, 8) / 100.0f;
  saida.alarme = registro(d, 9) == 0xFFFF;
  return Erro::OK;
}

size_t montarTrocaEndereco(uint8_t novoEndereco, uint8_t* buf) {
  if (!enderecoValido(novoEndereco)) return 0;
  buf[0] = ENDERECO_GERAL;
  buf[1] = FUNC_ESCREVER_REGISTRO;
  buf[2] = static_cast<uint8_t>(REG_ENDERECO >> 8);
  buf[3] = static_cast<uint8_t>(REG_ENDERECO & 0xFF);
  buf[4] = 0x00;
  buf[5] = novoEndereco;
  anexarCrc(buf, 6);
  return TAM_PEDIDO;
}

Erro conferirEco(const uint8_t* pedido, const uint8_t* resposta, size_t n) {
  if (n >= TAM_RESPOSTA_EXCECAO && resposta[1] == (pedido[1] | 0x80)) return Erro::EXCECAO;
  if (n < TAM_PEDIDO) return Erro::CURTA;
  if (!crcConfere(resposta, TAM_PEDIDO)) return Erro::CRC;
  for (size_t i = 0; i < TAM_PEDIDO; i++) {
    if (pedido[i] != resposta[i]) return i == 0 ? Erro::ENDERECO : Erro::FUNCAO;
  }
  return Erro::OK;
}

}  // namespace pzem
