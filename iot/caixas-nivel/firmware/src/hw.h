// Acesso ao hardware da placa (pinagem de docs/projeto-placa.md, secao 4).
#pragma once
#include <Arduino.h>

#include "protocolos.h"

namespace hw {

// GPIO 1, 2, 4, 5, 6, 7 -> ULN2003A -> K1..K6. Pull-down de 10 k em cada um.
constexpr uint8_t PINO_RELE[6] = {1, 2, 4, 5, 6, 7};
constexpr uint8_t PINO_SDA = 8, PINO_SCL = 9, PINO_MCP_INT = 10, PINO_ADS_ALERT = 11;
constexpr uint8_t PINO_LED_OK = 14, PINO_LED_FALHA = 15;
constexpr uint8_t PINO_RS485_DE = 16, PINO_RS485_TX = 17, PINO_RS485_RX = 18;
constexpr uint8_t PINO_BOOT = 0;

// Primeira coisa no setup(): todos os reles soltos.
void relesSoltos();
void rele(int k, bool ligado);   // k = 0..5 (K1..K6)
bool estadoRele(int k);

bool iniciarBarramento();        // I2C + configura os MCP23017 e o ADS1115
// Le as 24 entradas cruas (bit n = entrada n+1; 1 = pino em nivel baixo).
// Retorna false se algum MCP nao respondeu.
bool lerEntradas(uint32_t& ativas);
// Tensao no AIN0/AIN1 do ADS1115 (volts). false se nao respondeu.
bool lerTensao(int canal, float& volts);

void iniciarRs485();
cn::LeituraPzem lerPzem(uint8_t endereco);

void leds(bool ok, bool falha);

}  // namespace hw
