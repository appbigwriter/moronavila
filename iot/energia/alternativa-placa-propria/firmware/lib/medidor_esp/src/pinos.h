// Pinagem da placa concentradora rev. A (docs/projeto-placa.md, seção 2).
#pragma once

namespace pinos {
constexpr int LED_OK = 3;         // verde
constexpr int LED_ERRO = 4;       // vermelho
constexpr int I2C_SDA = 5;        // expansão (não usado na rev. A)
constexpr int I2C_SCL = 6;
constexpr int RS485_DE_RE = 7;    // alto = transmite; pull-down na placa
constexpr int BOTAO_BOOT = 9;     // ativo em nível baixo, pull-up na placa
constexpr int REDE_PRESENTE = 10; // alto = HLK-PM01 ligado (divisor 22k/33k)
constexpr int RS485_RX = 20;      // UART1 RX <- RO
constexpr int RS485_TX = 21;      // UART1 TX -> DI
}  // namespace pinos
