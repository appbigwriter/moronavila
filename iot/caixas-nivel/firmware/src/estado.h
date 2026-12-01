// Estado compartilhado entre a tarefa de controle (nucleo 1) e a de rede (nucleo 0).
#pragma once
#include <Arduino.h>
#include <freertos/FreeRTOS.h>
#include <freertos/queue.h>
#include <freertos/semphr.h>

#include "config.h"
#include "controle.h"
#include "protocolos.h"

#define FW_VERSAO "A.1"

struct EstadoBomba {
  const char* id = "";
  bool usada = false;
  bool ligada = false;
  cn::Modo modo = cn::Modo::Auto;
  cn::Falha falha = cn::Falha::Nenhuma;
  cn::Motivo motivo = cn::Motivo::Nenhum;
  bool medidor_ok = false;
  float corrente_a = 0, potencia_w = 0, energia_wh = 0, tensao_v = 0;
  bool rele_liga = false, rele_bloqueio = false;
};

struct Estado {
  bool valido = false;
  bool mcp_ok = false;
  uint32_t entradas = 0;            // 24 bits filtrados (1 = ativo)
  // cima
  cn::Faixa faixa[cn::N_CAIXAS] = {};
  bool caixa_usada[cn::N_CAIXAS] = {};
  cn::NivelR nivel_r = cn::NivelR::Desconhecido;
  bool r15 = false, r60 = false, r95 = false;
  // baixo
  cn::LeituraNivel cist[2];
  bool cima_recebida = false;
  uint32_t cima_idade_s = 0;
  cn::NivelR cima_nivel_r = cn::NivelR::Desconhecido;
  cn::FuncaoB3 funcao_b3 = cn::FuncaoB3::Parada;
  // enlace visto da placa de cima
  bool baixo_recebido = false;
  uint32_t baixo_idade_s = 0;
  // bombas: cima usa [0] = B4; baixo usa [0..2] = B1..B3
  EstadoBomba bomba[3];
  uint32_t alertas = 0;
  uint32_t versao = 0;              // incrementa quando algo relevante muda
};

struct Evento {
  char bomba[4];
  bool ligou;
  cn::Motivo motivo;
  uint32_t duracao_s;
  float corrente_media_a;
  float kwh;
};

enum class TipoCmd : uint8_t { Liga, Desliga, Auto, ResetFalha };
struct Comando {
  TipoCmd tipo;
  int8_t bomba;      // indice local (cima: 0 = B4; baixo: 0..2 = B1..B3)
  uint16_t minutos;
};

extern Config cfg;
extern String idPlaca;
extern SemaphoreHandle_t mtxEstado;
extern Estado estado;              // protegido por mtxEstado
extern QueueHandle_t filaEventos;  // Evento
extern QueueHandle_t filaComandos; // Comando

// Recebidos por ESP-NOW (protegidos por spinlock em rede.cpp)
bool ultimaMsgCima(cn::MsgCima& m, uint32_t& recebido_em);
bool ultimaMsgBaixo(cn::MsgBaixo& m, uint32_t& recebido_em);

// rede.cpp
void redeIniciar();
void redeTarefa(void*);
uint32_t contadorBoot();           // incrementa a cada boot (NVS); vai nas mensagens ESP-NOW
void espnowEnviar(const uint8_t* dados, size_t n);
int indiceBomba(const char* id);   // "B4"/"B1".. -> indice local, -1 se nao existe nesta placa
