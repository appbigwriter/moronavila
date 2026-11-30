// Barramento RS485 dos PZEM-016 (UART1 + DE/RE do SP3485), 9600 8N1.
#pragma once

#include <Arduino.h>
#include <modbus_pzem.h>

class BarramentoPzem {
 public:
  void begin(HardwareSerial& serial, int rx, int tx, int pinoDeRe);
  pzem::Erro ler(uint8_t endereco, pzem::Leitura& saida);
  // Só com UM PZEM ligado no barramento (modo instalação).
  pzem::Erro trocarEndereco(uint8_t novo);

 private:
  size_t transacao(const uint8_t* pedido, size_t n, uint8_t* resposta, size_t esperado, size_t tamExcecao);
  HardwareSerial* _serial = nullptr;
  int _de = -1;
};
