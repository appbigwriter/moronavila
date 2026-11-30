#include "barramento.h"

namespace {
constexpr uint32_t BAUD = 9600;
constexpr uint32_t TIMEOUT_MS = 300;    // resposta do PZEM chega em ~30 ms
constexpr uint32_t SILENCIO_MS = 20;    // folga entre quadros (> 3,5 caracteres a 9600)
}  // namespace

void BarramentoPzem::begin(HardwareSerial& serial, int rx, int tx, int pinoDeRe) {
  _serial = &serial;
  _de = pinoDeRe;
  pinMode(_de, OUTPUT);
  digitalWrite(_de, LOW);  // receptor ligado
  _serial->begin(BAUD, SERIAL_8N1, rx, tx);
}

size_t BarramentoPzem::transacao(const uint8_t* pedido, size_t n, uint8_t* resposta, size_t esperado,
                                 size_t tamExcecao) {
  while (_serial->available()) _serial->read();  // descarta lixo
  digitalWrite(_de, HIGH);
  _serial->write(pedido, n);
  _serial->flush();  // espera o último bit sair antes de soltar o barramento
  digitalWrite(_de, LOW);

  size_t lidos = 0;
  uint32_t inicio = millis();
  while (lidos < esperado && millis() - inicio < TIMEOUT_MS) {
    if (_serial->available()) {
      resposta[lidos++] = static_cast<uint8_t>(_serial->read());
      // exceção Modbus: quadro curto (função com o bit 0x80)
      if (lidos == tamExcecao && (resposta[1] & 0x80)) break;
    } else {
      delay(1);
    }
  }
  delay(SILENCIO_MS);
  return lidos;
}

pzem::Erro BarramentoPzem::ler(uint8_t endereco, pzem::Leitura& saida) {
  uint8_t pedido[pzem::TAM_PEDIDO];
  if (pzem::montarLeitura(endereco, pedido) == 0) return pzem::Erro::ENDERECO;
  uint8_t resposta[pzem::TAM_RESPOSTA_LEITURA];
  size_t n = transacao(pedido, sizeof(pedido), resposta, sizeof(resposta), pzem::TAM_RESPOSTA_EXCECAO);
  return pzem::interpretarLeitura(resposta, n, endereco, saida);
}

pzem::Erro BarramentoPzem::trocarEndereco(uint8_t novo) {
  uint8_t pedido[pzem::TAM_PEDIDO];
  if (pzem::montarTrocaEndereco(novo, pedido) == 0) return pzem::Erro::ENDERECO;
  uint8_t resposta[pzem::TAM_PEDIDO];
  size_t n = transacao(pedido, sizeof(pedido), resposta, sizeof(resposta), pzem::TAM_RESPOSTA_EXCECAO);
  return pzem::conferirEco(pedido, resposta, n);
}
