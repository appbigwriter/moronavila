// Valores de calibração da lógica do nobreak.
//
// Cada valor tem um padrão aqui. Para mudar sem editar o código, preencha
// include/calibracao.json e rode scripts/gerar_calibracao.py: ele valida os
// números e gera include/calibracao.h com os NOBREAK_CAL_* que valem no lugar
// dos padrões. include/calibracao.h está no .gitignore (é por placa).
//
// Os static_assert no fim repetem as regras de segurança do gerador: mesmo um
// calibracao.h escrito à mão não compila com valores que machucam a bateria.
#pragma once

#if defined(__has_include)
#if __has_include("calibracao.h")
#include "calibracao.h"
#endif
#endif

// Saída
#ifndef NOBREAK_CAL_V_CORTE
#define NOBREAK_CAL_V_CORTE 11.6f
#endif
#ifndef NOBREAK_CAL_V_RELIGA
#define NOBREAK_CAL_V_RELIGA 12.8f
#endif
#ifndef NOBREAK_CAL_T_CONFIRMA_S
#define NOBREAK_CAL_T_CONFIRMA_S 5.0f
#endif
// Rede
#ifndef NOBREAK_CAL_V_PRESENTE
#define NOBREAK_CAL_V_PRESENTE 13.0f
#endif
#ifndef NOBREAK_CAL_V_AUSENTE
#define NOBREAK_CAL_V_AUSENTE 12.0f
#endif
#ifndef NOBREAK_CAL_T_VOLTA_S
#define NOBREAK_CAL_T_VOLTA_S 2.0f
#endif
// Bateria
#ifndef NOBREAK_CAL_CAPACIDADE_WH
#define NOBREAK_CAL_CAPACIDADE_WH 38.4f
#endif
#ifndef NOBREAK_CAL_RESERVA_FRAC
#define NOBREAK_CAL_RESERVA_FRAC 0.10f
#endif
#ifndef NOBREAK_CAL_V_CHEIA
#define NOBREAK_CAL_V_CHEIA 14.0f
#endif
#ifndef NOBREAK_CAL_I_FIM_CARGA_A
#define NOBREAK_CAL_I_FIM_CARGA_A 0.10f
#endif
#ifndef NOBREAK_CAL_T_FIM_CARGA_S
#define NOBREAK_CAL_T_FIM_CARGA_S 60.0f
#endif
// Temperatura
#ifndef NOBREAK_CAL_T_MIN_CARGA
#define NOBREAK_CAL_T_MIN_CARGA 0.0f
#endif
#ifndef NOBREAK_CAL_T_MAX_CARGA
#define NOBREAK_CAL_T_MAX_CARGA 45.0f
#endif
#ifndef NOBREAK_CAL_T_ALERTA
#define NOBREAK_CAL_T_ALERTA 50.0f
#endif

// Regras de segurança (as mesmas de scripts/gerar_calibracao.py)
static_assert(NOBREAK_CAL_V_CORTE >= 10.8f && NOBREAK_CAL_V_CORTE <= 12.4f,
              "v_corte fora de 10,8 a 12,4 V (4S LiFePO4)");
static_assert(NOBREAK_CAL_V_RELIGA >= NOBREAK_CAL_V_CORTE + 0.5f && NOBREAK_CAL_V_RELIGA <= 13.4f,
              "v_religa precisa ficar 0,5 V ou mais acima do corte e em no maximo 13,4 V");
static_assert(NOBREAK_CAL_V_AUSENTE < NOBREAK_CAL_V_PRESENTE, "v_ausente precisa ser menor que v_presente");
static_assert(NOBREAK_CAL_V_CHEIA >= 13.6f && NOBREAK_CAL_V_CHEIA <= 14.2f,
              "v_cheia fora de 13,6 a 14,2 V (o carregador regula em 14,22 V)");
static_assert(NOBREAK_CAL_T_MIN_CARGA >= 0.0f, "nao carregar LiFePO4 abaixo de 0 C");
static_assert(NOBREAK_CAL_T_MAX_CARGA <= 45.0f, "nao carregar LiFePO4 acima de 45 C");
static_assert(NOBREAK_CAL_T_MIN_CARGA + 4.0f < NOBREAK_CAL_T_MAX_CARGA, "faixa de carga estreita demais para a histerese");
static_assert(NOBREAK_CAL_T_ALERTA > NOBREAK_CAL_T_MAX_CARGA && NOBREAK_CAL_T_ALERTA <= 60.0f,
              "t_alerta precisa ficar acima da carga maxima e em no maximo 60 C");
static_assert(NOBREAK_CAL_CAPACIDADE_WH >= 5.0f && NOBREAK_CAL_CAPACIDADE_WH <= 200.0f, "capacidade fora de 5 a 200 Wh");
static_assert(NOBREAK_CAL_RESERVA_FRAC >= 0.05f && NOBREAK_CAL_RESERVA_FRAC <= 0.30f, "reserva fora de 5 a 30 %");
