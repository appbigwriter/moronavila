// Pinagem e constantes do mini nobreak rev. A (ver hardware/nobreak.py).
#pragma once

#include <stdint.h>

// ---------------------------------------------------------------- pinos
constexpr uint8_t PIN_NTC = 0;          // ADC: NTC do pacote (divisor 10k para 3,3 V)
constexpr uint8_t PIN_VIN = 1;          // ADC: VIN pelo divisor 100k/15k
constexpr uint8_t PIN_SAIDA_PWM = 3;    // PWM ~10 kHz = saída CORTADA; parado = ligada
constexpr uint8_t PIN_CARGA_DESL = 4;   // 1 = carregador desligado (pull-up na placa)
constexpr uint8_t PIN_SDA = 5;
constexpr uint8_t PIN_SCL = 6;
constexpr uint8_t PIN_INA_ALERT = 7;    // dreno aberto, ativo em 0
constexpr uint8_t PIN_BOOT = 9;
constexpr uint8_t PIN_BUCK_DESL = 10;   // 1 = U2 desligado (teste de autonomia)
constexpr uint8_t PIN_LED_VERDE = 20;
constexpr uint8_t PIN_LED_VERMELHO = 21;

// ---------------------------------------------------------------- medição
constexpr uint8_t INA226_ENDERECO = 0x40;
constexpr float SHUNT_OHM = 0.010f;
constexpr float CORRENTE_MAX_A = 8.0f;          // 81,9 mV / 10 mOhm
constexpr float DIVISOR_VIN = 115.0f / 15.0f;   // (100k + 15k) / 15k
constexpr float CORRENTE_ALERTA_A = 6.0f;       // descarga acima disso: alerta de sobrecorrente

// ---------------------------------------------------------------- tempos
constexpr uint32_t PERIODO_LEITURA_MS = 1000;
constexpr uint32_t PERIODO_SALVAR_MS = 10UL * 60UL * 1000UL;  // NVS: a cada 10 min
constexpr uint32_t PERIODO_HISTORICO_MS = 60UL * 1000UL;      // página: 1 ponto por minuto
constexpr uint32_t PWM_SAIDA_HZ = 10000;
constexpr uint32_t WDT_TIMEOUT_MS = 10000;

constexpr const char* VERSAO_FW = "0.1.0-revA";
