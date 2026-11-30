// Hora no formato do contrato MQTT (medicao-por-unidade.md): "2026-11-30T21:05:00-03:00".
// Brasília sem horário de verão (UTC-3). Lógica pura, sem depender da libc do alvo.
#pragma once

#include <stddef.h>
#include <stdint.h>

namespace hora {

constexpr int32_t FUSO_BRASILIA_S = -3 * 3600;
// Qualquer hora antes disto é "placa sem hora certa" (NTP ainda não respondeu).
constexpr uint32_t EPOCH_MINIMO = 1764547200u;  // 2025-12-01T00:00:00Z

inline bool horaValida(uint32_t epoch) { return epoch >= EPOCH_MINIMO; }

// Escreve a hora em `buf` (precisa de 26 bytes). Retorna false se a hora não for válida.
bool formatarBrasilia(uint32_t epochUtc, char* buf, size_t tam);

}  // namespace hora
