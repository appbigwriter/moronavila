// Testes da logica pura (rodam no PC: pio test -e native)
#include <math.h>
#include <stdio.h>
#include <string.h>
#include <unity.h>

#include "bomba.h"
#include "controle.h"
#include "mapa.h"
#include "niveis.h"
#include "protocolos.h"

using namespace cn;

#define TEST_ASSERT_ENUM(esperado, real) TEST_ASSERT_EQUAL_INT((int)(esperado), (int)(real))

static const uint32_t S = 1000, MIN = 60 * S;

void setUp() {}
void tearDown() {}

// ---------------------------------------------------------------- filtro e faixas
void test_filtro_so_muda_apos_5s() {
  Filtro f(5 * S);
  f.atualiza(false, 0);
  f.atualiza(false, 5 * S);
  TEST_ASSERT_TRUE(f.valido());
  TEST_ASSERT_FALSE(f.estado());
  f.atualiza(true, 6 * S);
  f.atualiza(true, 10 * S);
  TEST_ASSERT_FALSE(f.estado());  // 4 s estavel: ainda nao
  f.atualiza(true, 11 * S);
  TEST_ASSERT_TRUE(f.estado());
}

void test_filtro_ignora_oscilacao() {
  Filtro f(5 * S);
  f.atualiza(false, 0);
  f.atualiza(false, 6 * S);
  for (uint32_t t = 6 * S; t < 30 * S; t += 2 * S) f.atualiza(((t / (2 * S)) % 2) == 0, t);
  TEST_ASSERT_FALSE(f.estado());
}

void test_filtro_invalido_no_boot() {
  Filtro f(5 * S);
  f.atualiza(true, 0);
  f.atualiza(true, 2 * S);
  TEST_ASSERT_FALSE(f.valido());
}

void test_faixa_caixa_e_coerencia() {
  TEST_ASSERT_ENUM(Faixa::Baixa, faixaCaixa(false, false));
  TEST_ASSERT_ENUM(Faixa::Normal, faixaCaixa(true, false));
  TEST_ASSERT_ENUM(Faixa::Cheia, faixaCaixa(true, true));
  TEST_ASSERT_ENUM(Faixa::Incoerente, faixaCaixa(false, true));  // cheia sem 30%: defeito
}

void test_nivel_r_e_coerencia() {
  TEST_ASSERT_ENUM(NivelR::Abaixo15, nivelR(false, false, false));
  TEST_ASSERT_ENUM(NivelR::Entre15e60, nivelR(true, false, false));
  TEST_ASSERT_ENUM(NivelR::Entre60e95, nivelR(true, true, false));
  TEST_ASSERT_ENUM(NivelR::Cheia, nivelR(true, true, true));
  TEST_ASSERT_ENUM(NivelR::Incoerente, nivelR(false, true, false));
  TEST_ASSERT_ENUM(NivelR::Incoerente, nivelR(true, false, true));
  TEST_ASSERT_ENUM(NivelR::Incoerente, nivelR(false, false, true));
}

void test_4_20ma() {
  LeituraNivel l = nivelDeTensao(0.6f);  // 4 mA
  TEST_ASSERT_TRUE(l.valida);
  TEST_ASSERT_FLOAT_WITHIN(0.1f, 0.0f, l.pct);
  l = nivelDeTensao(1.8f);  // 12 mA
  TEST_ASSERT_FLOAT_WITHIN(0.1f, 50.0f, l.pct);
  l = nivelDeTensao(3.0f);  // 20 mA
  TEST_ASSERT_FLOAT_WITHIN(0.1f, 100.0f, l.pct);
  TEST_ASSERT_FALSE(nivelDeTensao(0.0f).valida);   // laco aberto
  TEST_ASSERT_FALSE(nivelDeTensao(3.3f).valida);   // 22 mA: curto
}

// ---------------------------------------------------------------- B4 (cima)
static EntradasCima cimaNormal() {
  EntradasCima e;
  e.valido = true;
  for (int i = 0; i < N_CAIXAS; i++) {
    e.caixa_usada[i] = true;
    e.agua30[i] = true;
    e.agua90[i] = false;
  }
  e.r15 = e.r60 = true;
  e.r95 = false;
  e.corrente_valida = true;
  e.corrente_b4 = 0;
  return e;
}

static ControleCima novoCima() {
  ControleCima c;
  ConfigCima cfg;
  cfg.b4.i_parada_a = 0.5f;
  cfg.b4.i_seca_a = 2.0f;
  cfg.b4.i_max_a = 6.0f;
  c.configurar(cfg);
  c.iniciar(0);
  return c;
}

void test_b4_liga_so_depois_de_15min_baixa() {
  ControleCima c = novoCima();
  EntradasCima e = cimaNormal();
  uint32_t t = 10 * MIN;  // passou o intervalo do boot
  e.agua30[3] = false;    // caixa 4 baixa
  TEST_ASSERT_FALSE(c.passo(e, t).liga);
  TEST_ASSERT_FALSE(c.passo(e, t + 14 * MIN).liga);
  TEST_ASSERT_TRUE(c.passo(e, t + 15 * MIN).liga);
  TEST_ASSERT_ENUM(Motivo::PartidaAuto, c.b4.ultimoMotivo());
}

void test_b4_nao_liga_com_r_abaixo_15() {
  ControleCima c = novoCima();
  EntradasCima e = cimaNormal();
  e.agua30[0] = false;
  e.r15 = e.r60 = false;
  c.passo(e, 10 * MIN);
  Saida s = c.passo(e, 30 * MIN);
  TEST_ASSERT_FALSE(s.liga);
  TEST_ASSERT_TRUE(s.bloqueia);
  TEST_ASSERT_TRUE(c.alertas() & A_R_MINIMO);
}

void test_b4_desliga_quando_todas_cheias() {
  ControleCima c = novoCima();
  EntradasCima e = cimaNormal();
  e.agua30[0] = false;
  c.passo(e, 10 * MIN);
  TEST_ASSERT_TRUE(c.passo(e, 25 * MIN).liga);
  e.corrente_b4 = 4.0f;
  for (int i = 0; i < N_CAIXAS; i++) e.agua30[i] = e.agua90[i] = true;
  Saida s = c.passo(e, 27 * MIN);
  TEST_ASSERT_FALSE(s.liga);
  TEST_ASSERT_ENUM(Motivo::Concluido, c.b4.ultimoMotivo());
}

void test_b4_desliga_quando_r_cai_abaixo_15() {
  ControleCima c = novoCima();
  EntradasCima e = cimaNormal();
  e.agua30[0] = false;
  e.corrente_b4 = 4.0f;
  c.passo(e, 10 * MIN);
  TEST_ASSERT_TRUE(c.passo(e, 25 * MIN).liga);
  e.r15 = e.r60 = false;
  TEST_ASSERT_FALSE(c.passo(e, 26 * MIN).liga);
  TEST_ASSERT_ENUM(Motivo::Protecao, c.b4.ultimoMotivo());
}

void test_b4_tempo_maximo_30min() {
  ControleCima c = novoCima();
  EntradasCima e = cimaNormal();
  e.agua30[0] = false;
  e.corrente_b4 = 4.0f;
  c.passo(e, 10 * MIN);
  TEST_ASSERT_TRUE(c.passo(e, 25 * MIN).liga);
  TEST_ASSERT_TRUE(c.passo(e, 54 * MIN).liga);
  TEST_ASSERT_FALSE(c.passo(e, 55 * MIN).liga);
  TEST_ASSERT_ENUM(Motivo::TempoMaximo, c.b4.ultimoMotivo());
  TEST_ASSERT_TRUE(c.alertas() & A_TEMPO_MAXIMO);
}

void test_b4_duas_paradas_por_tempo_maximo_travam() {
  ControleCima c = novoCima();
  EntradasCima e = cimaNormal();
  e.agua30[0] = false;  // sensor de cheia travado: nunca fica cheia
  e.corrente_b4 = 4.0f;
  c.passo(e, 10 * MIN);
  TEST_ASSERT_TRUE(c.passo(e, 25 * MIN).liga);
  TEST_ASSERT_FALSE(c.passo(e, 55 * MIN).liga);  // 1a parada por tempo maximo
  TEST_ASSERT_ENUM(Falha::Nenhuma, c.b4.falha());
  TEST_ASSERT_TRUE(c.passo(e, 60 * MIN).liga);   // religa apos o intervalo
  TEST_ASSERT_FALSE(c.passo(e, 90 * MIN).liga);  // 2a parada seguida
  TEST_ASSERT_ENUM(Falha::TempoMaximoRepetido, c.b4.falha());
  TEST_ASSERT_TRUE(c.alertas() & A_FALHA_BOMBA);
  TEST_ASSERT_TRUE(c.alertas() & A_TEMPO_MAXIMO);
  TEST_ASSERT_FALSE(c.passo(e, 200 * MIN).liga);  // nao religa sozinha
  c.b4.resetarFalha();
  TEST_ASSERT_TRUE(c.passo(e, 201 * MIN).liga);
}

void test_b4_parada_normal_zera_contagem_de_tempo_maximo() {
  ControleCima c = novoCima();
  EntradasCima e = cimaNormal();
  e.agua30[0] = false;
  e.corrente_b4 = 4.0f;
  c.passo(e, 10 * MIN);
  TEST_ASSERT_TRUE(c.passo(e, 25 * MIN).liga);
  TEST_ASSERT_FALSE(c.passo(e, 55 * MIN).liga);  // tempo maximo
  TEST_ASSERT_TRUE(c.passo(e, 60 * MIN).liga);
  for (int i = 0; i < N_CAIXAS; i++) e.agua30[i] = e.agua90[i] = true;  // enche de verdade
  TEST_ASSERT_FALSE(c.passo(e, 65 * MIN).liga);
  TEST_ASSERT_ENUM(Motivo::Concluido, c.b4.ultimoMotivo());
  for (int i = 0; i < N_CAIXAS; i++) e.agua30[i] = e.agua90[i] = false;
  c.passo(e, 70 * MIN);
  TEST_ASSERT_TRUE(c.passo(e, 90 * MIN).liga);
  TEST_ASSERT_FALSE(c.passo(e, 120 * MIN).liga);  // tempo maximo de novo, mas e a 1a seguida
  TEST_ASSERT_ENUM(Falha::Nenhuma, c.b4.falha());
}

void test_b4_intervalo_minimo_5min() {
  ControleCima c = novoCima();
  EntradasCima e = cimaNormal();
  e.agua30[0] = false;
  e.corrente_b4 = 4.0f;
  c.passo(e, 10 * MIN);
  c.passo(e, 25 * MIN);
  c.passo(e, 55 * MIN);  // para por tempo maximo, caixa ainda baixa
  TEST_ASSERT_FALSE(c.passo(e, 59 * MIN).liga);
  TEST_ASSERT_TRUE(c.passo(e, 60 * MIN).liga);
}

void test_b4_nao_liga_logo_apos_boot() {
  // Depois de reiniciar, a bomba conta como recem-desligada: intervalo de 5 min.
  ControleCima c = novoCima();  // iniciar(0)
  EntradasCima e = cimaNormal();
  c.b4.comandoLiga(1 * MIN, 5);
  TEST_ASSERT_FALSE(c.passo(e, 1 * MIN).liga);
  TEST_ASSERT_ENUM(Motivo::RecusadoIntervalo, c.b4.ultimoMotivo());
  c.b4.comandoLiga(5 * MIN, 5);
  TEST_ASSERT_TRUE(c.passo(e, 5 * MIN).liga);
}

void test_b4_pressostato_desliga() {
  ControleCima c = novoCima();
  EntradasCima e = cimaNormal();
  e.pressostato_mapeado = true;
  e.agua30[0] = false;
  e.corrente_b4 = 4.0f;
  c.passo(e, 10 * MIN);
  TEST_ASSERT_TRUE(c.passo(e, 25 * MIN).liga);
  e.pressao_alta = true;
  TEST_ASSERT_FALSE(c.passo(e, 26 * MIN).liga);
  TEST_ASSERT_ENUM(Motivo::Concluido, c.b4.ultimoMotivo());
}

void test_b4_boia_minima_bloqueia() {
  ControleCima c = novoCima();
  EntradasCima e = cimaNormal();
  e.boia_r_mapeada = true;
  e.boia_r_tem_agua = false;
  e.agua30[0] = false;
  c.passo(e, 10 * MIN);
  Saida s = c.passo(e, 30 * MIN);
  TEST_ASSERT_FALSE(s.liga);
  TEST_ASSERT_TRUE(s.bloqueia);
}

void test_b4_par_incoerente_fica_fora() {
  ControleCima c = novoCima();
  EntradasCima e = cimaNormal();
  e.agua30[2] = false;
  e.agua90[2] = true;  // impossivel
  c.passo(e, 10 * MIN);
  TEST_ASSERT_FALSE(c.passo(e, 40 * MIN).liga);  // par com defeito nao pede B4
  TEST_ASSERT_ENUM(Faixa::Incoerente, c.faixa(2));
  TEST_ASSERT_TRUE(c.alertas() & A_SENSOR_INCOERENTE);
}

void test_b4_r_incoerente_bloqueia() {
  ControleCima c = novoCima();
  EntradasCima e = cimaNormal();
  e.agua30[0] = false;
  e.r15 = false;  // 60 com agua e 15 sem: impossivel
  c.passo(e, 10 * MIN);
  TEST_ASSERT_FALSE(c.passo(e, 30 * MIN).liga);
  TEST_ASSERT_ENUM(NivelR::Incoerente, c.nivelR());
}

void test_b4_nao_partiu_pela_corrente() {
  ControleCima c = novoCima();
  EntradasCima e = cimaNormal();
  e.agua30[0] = false;
  e.corrente_b4 = 0.0f;
  c.passo(e, 10 * MIN);
  uint32_t t = 25 * MIN;
  TEST_ASSERT_TRUE(c.passo(e, t).liga);
  TEST_ASSERT_TRUE(c.passo(e, t + 4 * S).liga);  // ainda no tempo de partida
  Saida s = c.passo(e, t + 5 * S);
  TEST_ASSERT_FALSE(s.liga);
  TEST_ASSERT_TRUE(s.bloqueia);
  TEST_ASSERT_ENUM(Falha::NaoPartiu, c.b4.falha());
  // fica travada ate reset
  TEST_ASSERT_FALSE(c.passo(e, t + 20 * MIN).liga);
  c.b4.resetarFalha();
  TEST_ASSERT_TRUE(c.passo(e, t + 21 * MIN).liga);
}

void test_b4_rodando_a_seco() {
  ControleCima c = novoCima();
  EntradasCima e = cimaNormal();
  e.agua30[0] = false;
  e.corrente_b4 = 4.0f;
  c.passo(e, 10 * MIN);
  uint32_t t = 25 * MIN;
  c.passo(e, t);
  c.passo(e, t + 10 * S);
  e.corrente_b4 = 1.2f;  // acima de parada, abaixo de seca
  TEST_ASSERT_TRUE(c.passo(e, t + 20 * S).liga);
  TEST_ASSERT_TRUE(c.passo(e, t + 29 * S).liga);
  TEST_ASSERT_FALSE(c.passo(e, t + 30 * S).liga);
  TEST_ASSERT_ENUM(Falha::Seco, c.b4.falha());
}

void test_b4_sobrecorrente() {
  ControleCima c = novoCima();
  EntradasCima e = cimaNormal();
  e.agua30[0] = false;
  e.corrente_b4 = 8.0f;
  c.passo(e, 10 * MIN);
  uint32_t t = 25 * MIN;
  c.passo(e, t);
  c.passo(e, t + 5 * S);
  TEST_ASSERT_FALSE(c.passo(e, t + 15 * S).liga);
  TEST_ASSERT_ENUM(Falha::Sobrecorrente, c.b4.falha());
}

void test_b4_sem_medidor_nao_derruba() {
  ControleCima c = novoCima();
  EntradasCima e = cimaNormal();
  e.agua30[0] = false;
  e.corrente_valida = false;
  c.passo(e, 10 * MIN);
  TEST_ASSERT_TRUE(c.passo(e, 25 * MIN).liga);
  TEST_ASSERT_TRUE(c.passo(e, 26 * MIN).liga);
  TEST_ASSERT_TRUE(c.alertas() & A_MEDIDOR_SEM_COMUNICACAO);
}

void test_b4_entradas_invalidas_no_boot_bloqueiam() {
  ControleCima c = novoCima();
  EntradasCima e = cimaNormal();
  e.valido = false;
  e.agua30[0] = false;
  Saida s = c.passo(e, 30 * MIN);
  TEST_ASSERT_FALSE(s.liga);
}

void test_manual_liga_respeita_protecao_e_tempo() {
  ControleCima c = novoCima();
  EntradasCima e = cimaNormal();  // nenhuma caixa baixa
  e.corrente_b4 = 4.0f;
  c.passo(e, 10 * MIN);
  c.b4.comandoLiga(10 * MIN, 3);
  TEST_ASSERT_TRUE(c.passo(e, 10 * MIN).liga);
  TEST_ASSERT_ENUM(Motivo::PartidaManual, c.b4.ultimoMotivo());
  TEST_ASSERT_TRUE(c.passo(e, 12 * MIN).liga);
  TEST_ASSERT_FALSE(c.passo(e, 13 * MIN).liga);
  TEST_ASSERT_ENUM(Motivo::ManualFim, c.b4.ultimoMotivo());
  // pedido manual com a R no minimo: recusado
  e.r15 = e.r60 = false;
  c.b4.comandoLiga(20 * MIN, 3);
  TEST_ASSERT_FALSE(c.passo(e, 20 * MIN).liga);
  TEST_ASSERT_ENUM(Motivo::RecusadoProtecao, c.b4.ultimoMotivo());
}

void test_manual_desliga_bloqueia_ate_auto() {
  ControleCima c = novoCima();
  EntradasCima e = cimaNormal();
  e.agua30[0] = false;
  e.corrente_b4 = 4.0f;
  c.passo(e, 10 * MIN);
  TEST_ASSERT_TRUE(c.passo(e, 25 * MIN).liga);
  c.b4.comandoDesliga();
  Saida s = c.passo(e, 26 * MIN);
  TEST_ASSERT_FALSE(s.liga);
  TEST_ASSERT_TRUE(s.bloqueia);
  TEST_ASSERT_FALSE(c.passo(e, 40 * MIN).liga);
  c.b4.comandoAuto();
  TEST_ASSERT_TRUE(c.passo(e, 41 * MIN).liga);
}

// ---------------------------------------------------------------- baixo
static EntradasBaixo baixoNormal(uint32_t agora, NivelR r) {
  EntradasBaixo e;
  e.valido = true;
  e.cist_a.valida = e.cist_b.valida = true;
  e.cist_a.pct = 80;
  e.cist_b.pct = 80;
  for (int i = 0; i < 3; i++) {
    e.corrente_valida[i] = true;
    e.corrente[i] = 0;
  }
  e.cima.recebida = true;
  e.cima.recebido_em = agora;
  e.cima.r = r;
  return e;
}

static ControleBaixo novoBaixo(Reserva res = Reserva::Nenhuma) {
  ControleBaixo c;
  ConfigBaixo cfg;
  cfg.reserva = res;
  ConfigBomba* todas[3] = {&cfg.b1, &cfg.b2, &cfg.b3};
  for (ConfigBomba* b : todas) {
    b->i_parada_a = 0.5f;
    b->i_seca_a = 3.0f;
    b->i_max_a = 9.0f;
  }
  c.configurar(cfg);
  c.iniciar(0);
  return c;
}

static void correntes(EntradasBaixo& e, const ControleBaixo& c, float a) {
  for (int i = 0; i < 3; i++) e.corrente[i] = c.b[i].ligada() ? a : 0.0f;
}

void test_b1_liga_com_r_abaixo_60_e_cisterna_ok() {
  ControleBaixo c = novoBaixo();
  Saida s[3];
  uint32_t t = 10 * MIN;
  c.passo(baixoNormal(t, NivelR::Entre60e95), t, s);
  TEST_ASSERT_FALSE(s[0].liga);
  c.passo(baixoNormal(t, NivelR::Entre15e60), t, s);
  TEST_ASSERT_TRUE(s[0].liga);
}

void test_b1_nao_liga_com_cisterna_b_baixa() {
  ControleBaixo c = novoBaixo();
  Saida s[3];
  uint32_t t = 10 * MIN;
  EntradasBaixo e = baixoNormal(t, NivelR::Abaixo15);
  e.cist_b.pct = 14;
  c.passo(e, t, s);
  TEST_ASSERT_FALSE(s[0].liga);
  TEST_ASSERT_FALSE(s[0].bloqueia);  // 14% ainda acima do corte de 10%
  e.cist_b.pct = 9;
  c.passo(e, t, s);
  TEST_ASSERT_TRUE(s[0].bloqueia);
}

void test_b1_desliga_com_r_cheia_ou_cisterna_10() {
  ControleBaixo c = novoBaixo();
  Saida s[3];
  uint32_t t = 10 * MIN;
  EntradasBaixo e = baixoNormal(t, NivelR::Entre15e60);
  c.passo(e, t, s);
  TEST_ASSERT_TRUE(s[0].liga);
  e = baixoNormal(t + MIN, NivelR::Cheia);
  correntes(e, c, 5);
  c.passo(e, t + MIN, s);
  TEST_ASSERT_FALSE(s[0].liga);
  TEST_ASSERT_ENUM(Motivo::Concluido, c.b[0].ultimoMotivo());

  ControleBaixo c2 = novoBaixo();
  e = baixoNormal(t, NivelR::Entre15e60);
  c2.passo(e, t, s);
  e.cist_b.pct = 10;
  correntes(e, c2, 5);
  c2.passo(e, t + MIN, s);
  TEST_ASSERT_FALSE(s[0].liga);
  TEST_ASSERT_ENUM(Motivo::Protecao, c2.b[0].ultimoMotivo());
}

void test_b1_tempo_maximo_20min() {
  ControleBaixo c = novoBaixo();
  Saida s[3];
  uint32_t t = 10 * MIN;
  EntradasBaixo e = baixoNormal(t, NivelR::Entre15e60);
  c.passo(e, t, s);
  correntes(e, c, 5);
  e.cima.recebido_em = t + 19 * MIN;
  c.passo(e, t + 19 * MIN, s);
  TEST_ASSERT_TRUE(s[0].liga);
  e.cima.recebido_em = t + 20 * MIN;
  c.passo(e, t + 20 * MIN, s);
  TEST_ASSERT_FALSE(s[0].liga);
  TEST_ASSERT_ENUM(Motivo::TempoMaximo, c.b[0].ultimoMotivo());
}

void test_b1_sem_noticia_de_cima_nao_liga_sozinha() {
  ControleBaixo c = novoBaixo();
  Saida s[3];
  uint32_t t = 30 * MIN;
  EntradasBaixo e = baixoNormal(t, NivelR::Abaixo15);
  e.cima.recebido_em = t - 10 * MIN - 1;  // noticia com mais de 10 min
  c.passo(e, t, s);
  TEST_ASSERT_FALSE(s[0].liga);
  TEST_ASSERT_FALSE(s[0].bloqueia);  // a boia antiga continua podendo encher a R
  TEST_ASSERT_TRUE(c.alertas() & A_SEM_NOTICIA_CIMA);
  e.cima.recebida = false;  // nunca recebeu
  c.passo(e, t, s);
  TEST_ASSERT_FALSE(s[0].liga);
}

void test_b1_noticia_de_9min_ainda_vale() {
  ControleBaixo c = novoBaixo();
  Saida s[3];
  uint32_t t = 30 * MIN;
  EntradasBaixo e = baixoNormal(t, NivelR::Abaixo15);
  e.cima.recebido_em = t - 9 * MIN;
  c.passo(e, t, s);
  TEST_ASSERT_TRUE(s[0].liga);
}

void test_b1_perde_comunicacao_ligada_desliga() {
  ControleBaixo c = novoBaixo();
  Saida s[3];
  uint32_t t = 10 * MIN;
  EntradasBaixo e = baixoNormal(t, NivelR::Entre15e60);
  c.passo(e, t, s);
  TEST_ASSERT_TRUE(s[0].liga);
  correntes(e, c, 5);  // recebido_em fica parado em t
  c.passo(e, t + 10 * MIN, s);
  TEST_ASSERT_TRUE(s[0].liga);
  c.passo(e, t + 10 * MIN + 1, s);
  TEST_ASSERT_FALSE(s[0].liga);
  TEST_ASSERT_ENUM(Motivo::SemPermissao, c.b[0].ultimoMotivo());
}

void test_b1_manual_sem_noticia_permitido_com_tempo() {
  ControleBaixo c = novoBaixo();
  Saida s[3];
  uint32_t t = 30 * MIN;
  EntradasBaixo e = baixoNormal(t, NivelR::Abaixo15);
  e.cima.recebida = false;
  c.b[0].comandoLiga(t, 5);
  c.passo(e, t, s);
  TEST_ASSERT_TRUE(s[0].liga);
  correntes(e, c, 5);
  c.passo(e, t + 5 * MIN, s);
  TEST_ASSERT_FALSE(s[0].liga);
  TEST_ASSERT_ENUM(Motivo::ManualFim, c.b[0].ultimoMotivo());
}

void test_b1_r_incoerente_nao_liga() {
  ControleBaixo c = novoBaixo();
  Saida s[3];
  uint32_t t = 30 * MIN;
  c.passo(baixoNormal(t, NivelR::Incoerente), t, s);
  TEST_ASSERT_FALSE(s[0].liga);
}

void test_b2_liga_e_desliga() {
  ControleBaixo c = novoBaixo();
  Saida s[3];
  uint32_t t = 10 * MIN;
  EntradasBaixo e = baixoNormal(t, NivelR::Cheia);
  e.cist_b.pct = 49;
  c.passo(e, t, s);
  TEST_ASSERT_TRUE(s[1].liga);
  correntes(e, c, 5);
  e.cist_b.pct = 94;
  c.passo(e, t + MIN, s);
  TEST_ASSERT_TRUE(s[1].liga);
  e.cist_b.pct = 95;
  c.passo(e, t + 2 * MIN, s);
  TEST_ASSERT_FALSE(s[1].liga);
  TEST_ASSERT_ENUM(Motivo::Concluido, c.b[1].ultimoMotivo());
}

void test_b2_protecao_cisterna_a() {
  ControleBaixo c = novoBaixo();
  Saida s[3];
  uint32_t t = 10 * MIN;
  EntradasBaixo e = baixoNormal(t, NivelR::Cheia);
  e.cist_b.pct = 40;
  e.cist_a.pct = 15;  // precisa estar acima de 15
  c.passo(e, t, s);
  TEST_ASSERT_FALSE(s[1].liga);
  e.cist_a.pct = 16;
  c.passo(e, t, s);
  TEST_ASSERT_TRUE(s[1].liga);
  correntes(e, c, 5);
  e.cist_a.pct = 10;
  c.passo(e, t + MIN, s);
  TEST_ASSERT_FALSE(s[1].liga);
  TEST_ASSERT_TRUE(s[1].bloqueia);
}

void test_b2_sensor_4_20_falho_bloqueia() {
  ControleBaixo c = novoBaixo();
  Saida s[3];
  uint32_t t = 10 * MIN;
  EntradasBaixo e = baixoNormal(t, NivelR::Cheia);
  e.cist_b.valida = false;
  c.passo(e, t, s);
  TEST_ASSERT_FALSE(s[1].liga);
  TEST_ASSERT_FALSE(s[0].liga);
  TEST_ASSERT_TRUE(c.alertas() & A_SENSOR_4_20_FALHA);
}

void test_exclusivas_e_escalonamento() {
  ControleBaixo c = novoBaixo();
  Saida s[3];
  uint32_t t = 10 * MIN;
  EntradasBaixo e = baixoNormal(t, NivelR::Abaixo15);
  e.cist_b.pct = 40;  // B1 e B2 querem ligar
  c.passo(e, t, s);
  TEST_ASSERT_TRUE(s[0].liga);   // B1 tem prioridade
  TEST_ASSERT_FALSE(s[1].liga);  // B2 espera
  correntes(e, c, 5);
  c.passo(e, t + 30 * S, s);
  TEST_ASSERT_FALSE(s[1].liga);
}

void test_troca_para_b3_quando_b1_nao_parte() {
  ControleBaixo c = novoBaixo(Reserva::Ambas);
  Saida s[3];
  uint32_t t = 10 * MIN;
  EntradasBaixo e = baixoNormal(t, NivelR::Abaixo15);
  c.passo(e, t, s);
  TEST_ASSERT_TRUE(s[0].liga);
  // corrente nao aparece
  c.passo(e, t + 5 * S, s);
  TEST_ASSERT_FALSE(s[0].liga);
  TEST_ASSERT_ENUM(Falha::NaoPartiu, c.b[0].falha());
  // B3 assume a funcao de B1 depois do escalonamento
  c.passo(e, t + 20 * S, s);
  TEST_ASSERT_ENUM(FuncaoB3::ComoB1, c.funcaoB3());
  TEST_ASSERT_TRUE(s[2].liga);
  TEST_ASSERT_TRUE(c.alertas() & A_TROCA_RESERVA);
}

void test_sem_reserva_automatica_so_avisa() {
  ControleBaixo c = novoBaixo(Reserva::Nenhuma);
  Saida s[3];
  uint32_t t = 10 * MIN;
  EntradasBaixo e = baixoNormal(t, NivelR::Abaixo15);
  c.passo(e, t, s);
  c.passo(e, t + 5 * S, s);
  c.passo(e, t + 30 * S, s);
  TEST_ASSERT_FALSE(s[2].liga);
  TEST_ASSERT_ENUM(FuncaoB3::Parada, c.funcaoB3());
  TEST_ASSERT_TRUE(c.alertas() & A_RESERVA_INDISPONIVEL);
  TEST_ASSERT_TRUE(s[0].bloqueia);
}

// ---------------------------------------------------------------- protocolos
void test_crc_modbus_e_requisicao_pzem() {
  uint8_t r[8];
  pzemRequisicao(0x01, r);
  // Requisicao classica do PZEM: 01 04 00 00 00 0A 70 0D
  uint8_t esperado[8] = {0x01, 0x04, 0x00, 0x00, 0x00, 0x0A, 0x70, 0x0D};
  TEST_ASSERT_EQUAL_UINT8_ARRAY(esperado, r, 8);
}

void test_resposta_pzem() {
  uint8_t d[25] = {0x01, 0x04, 20,
                   0x08, 0x98,              // 220,0 V
                   0x13, 0x88, 0x00, 0x00,  // 5,000 A
                   0x2A, 0xF8, 0x00, 0x00,  // 1100,0 W
                   0x00, 0x64, 0x00, 0x00,  // 100 Wh
                   0x02, 0x58,              // 60,0 Hz
                   0x00, 0x55,              // 0,85
                   0x00, 0x00};
  uint16_t crc = crc16Modbus(d, 23);
  d[23] = crc & 0xFF;
  d[24] = crc >> 8;
  LeituraPzem l = pzemResposta(1, d, 25);
  TEST_ASSERT_TRUE(l.valida);
  TEST_ASSERT_FLOAT_WITHIN(0.01f, 220.0f, l.tensao_v);
  TEST_ASSERT_FLOAT_WITHIN(0.001f, 5.0f, l.corrente_a);
  TEST_ASSERT_FLOAT_WITHIN(0.1f, 1100.0f, l.potencia_w);
  TEST_ASSERT_FLOAT_WITHIN(0.1f, 60.0f, l.freq_hz);
  d[10] ^= 1;  // corrompe
  TEST_ASSERT_FALSE(pzemResposta(1, d, 25).valida);
}

void test_mensagem_espnow_assinada() {
  MsgCima m = {};
  m.grupo = 7;
  m.seq = 42;
  m.r15 = 1;
  m.nivel_r = (uint8_t)NivelR::Entre15e60;
  assinar(m, "chave-do-par");
  TEST_ASSERT_TRUE(conferir(m, 7, "chave-do-par"));
  TEST_ASSERT_FALSE(conferir(m, 8, "chave-do-par"));
  TEST_ASSERT_FALSE(conferir(m, 7, "outra-chave"));
  m.r60 = 1;  // alterada no caminho
  TEST_ASSERT_FALSE(conferir(m, 7, "chave-do-par"));
}

void test_b3_parada_manual_recusada_com_cisterna_baixa() {
  ControleBaixo c = novoBaixo();
  EntradasBaixo e = baixoNormal(0, NivelR::Entre60e95);
  Saida s[3];
  e.cist_b.pct = 5;  // cisterna B abaixo do limite da B1
  uint32_t t = 10 * MIN;
  e.cima.recebido_em = t;
  c.passo(e, t, s);
  c.b[2].comandoLiga(t, 5);
  e.cima.recebido_em = t + S;
  c.passo(e, t + S, s);
  TEST_ASSERT_FALSE(c.b[2].ligada());
  TEST_ASSERT_ENUM(Motivo::RecusadoProtecao, c.b[2].ultimoMotivo());
}

void test_b3_parada_manual_recusada_com_boia_vazia() {
  ControleBaixo c = novoBaixo();
  EntradasBaixo e = baixoNormal(0, NivelR::Entre60e95);
  Saida s[3];
  e.boia_a_mapeada = true;
  e.boia_a_tem_agua = false;
  uint32_t t = 10 * MIN;
  e.cima.recebido_em = t;
  c.passo(e, t, s);
  c.b[2].comandoLiga(t, 5);
  e.cima.recebido_em = t + S;
  c.passo(e, t + S, s);
  TEST_ASSERT_FALSE(c.b[2].ligada());
}

void test_b3_parada_manual_liga_com_cisternas_ok() {
  ControleBaixo c = novoBaixo();
  EntradasBaixo e = baixoNormal(0, NivelR::Entre60e95);
  Saida s[3];
  uint32_t t = 10 * MIN;
  e.cima.recebido_em = t;
  c.passo(e, t, s);
  c.b[2].comandoLiga(t, 5);
  e.cima.recebido_em = t + S;
  c.passo(e, t + S, s);
  TEST_ASSERT_TRUE(c.b[2].ligada());
}

static void hex(const uint8_t* d, size_t n, char* out) {
  for (size_t i = 0; i < n; i++) snprintf(out + 2 * i, 3, "%02x", d[i]);
}

void test_sha256_vetores_conhecidos() {
  uint8_t h[32];
  char s[65];
  sha256(reinterpret_cast<const uint8_t*>("abc"), 3, h);
  hex(h, 32, s);
  TEST_ASSERT_EQUAL_STRING("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad", s);
  const char* longa = "abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq";  // 2 blocos
  sha256(reinterpret_cast<const uint8_t*>(longa), strlen(longa), h);
  hex(h, 32, s);
  TEST_ASSERT_EQUAL_STRING("248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1", s);
}

void test_hmac_sha256_rfc4231() {
  uint8_t h[32];
  char s[65];
  uint8_t k1[20];
  memset(k1, 0x0b, sizeof k1);
  hmacSha256(k1, sizeof k1, reinterpret_cast<const uint8_t*>("Hi There"), 8, h);  // caso 1
  hex(h, 32, s);
  TEST_ASSERT_EQUAL_STRING("b0344c61d8db38535ca8afceaf0bf12b881dc200c9833da726e9376c2e32cff7", s);
  hmacSha256(reinterpret_cast<const uint8_t*>("Jefe"), 4,
             reinterpret_cast<const uint8_t*>("what do ya want for nothing?"), 28, h);  // caso 2
  hex(h, 32, s);
  TEST_ASSERT_EQUAL_STRING("5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843", s);
  uint8_t k6[131], d6[54];  // caso 6: chave maior que o bloco
  memset(k6, 0xaa, sizeof k6);
  memcpy(d6, "Test Using Larger Than Block-Size Key - Hash Key First", 54);
  hmacSha256(k6, sizeof k6, d6, 54, h);
  hex(h, 32, s);
  TEST_ASSERT_EQUAL_STRING("60e431591ee0b67f0d8a26aacbf5b77f8e0bc6213728c5140546040f0ee37f54", s);
}

void test_espnow_adulteracao_e_crc_forjado_recusados() {
  MsgCima m = {};
  m.grupo = 7;
  m.boot = 3;
  m.seq = 1;
  m.nivel_r = (uint8_t)NivelR::Entre15e60;
  assinar(m, "chave-do-par");
  MsgCima x = m;
  x.nivel_r = (uint8_t)NivelR::Cheia;  // atacante muda o nivel e tenta refazer a assinatura sem a chave
  assinar(x, "chave-errada");
  TEST_ASSERT_FALSE(conferir(x, 7, "chave-do-par"));
  x = m;
  x.tag[0] ^= 1;
  TEST_ASSERT_FALSE(conferir(x, 7, "chave-do-par"));
  x = m;
  x.seq = 99;  // seq e boot fazem parte do que e assinado
  TEST_ASSERT_FALSE(conferir(x, 7, "chave-do-par"));
  x = m;
  x.boot = 4;
  TEST_ASSERT_FALSE(conferir(x, 7, "chave-do-par"));
  x = m;
  x.magico = 0x4D564E31;  // formato antigo (CRC32)
  TEST_ASSERT_FALSE(conferir(x, 7, "chave-do-par"));
}

void test_espnow_anti_repeticao() {
  AntiRepeticao a;
  TEST_ASSERT_TRUE(a.aceitar(5, 1));
  TEST_ASSERT_TRUE(a.aceitar(5, 2));
  TEST_ASSERT_FALSE(a.aceitar(5, 2));  // repeticao
  TEST_ASSERT_FALSE(a.aceitar(5, 1));  // anterior
  TEST_ASSERT_FALSE(a.aceitar(4, 100));  // boot antigo
  TEST_ASSERT_TRUE(a.aceitar(6, 1));   // outra placa reiniciou: boot maior
  TEST_ASSERT_FALSE(a.aceitar(5, 3));  // mensagem velha de antes do reinicio nao volta
  TEST_ASSERT_FALSE(a.aceitar(6, 1));
}

// ---------------------------------------------------------------- bordas do HMAC e do anti-repeticao
void test_espnow_qualquer_byte_alterado_e_detectado() {
  MsgCima m = {};
  m.grupo = 7;
  m.boot = 3;
  m.seq = 1;
  m.r15 = 1;
  assinar(m, "chave-do-par");
  for (size_t i = 0; i < sizeof(MsgCima); i++) {
    MsgCima x = m;
    reinterpret_cast<uint8_t*>(&x)[i] ^= 0x01;
    TEST_ASSERT_FALSE_MESSAGE(conferir(x, 7, "chave-do-par"), "byte alterado passou");
  }
  TEST_ASSERT_TRUE(conferir(m, 7, "chave-do-par"));
}

void test_espnow_mensagem_da_placa_de_baixo_tambem_e_assinada() {
  MsgBaixo m = {};
  m.grupo = 7;
  m.boot = 2;
  m.seq = 9;
  m.bombas = 3;
  m.cist_a_dpct = 505;
  assinar(m, "chave-do-par");
  TEST_ASSERT_TRUE(conferir(m, 7, "chave-do-par"));
  m.bombas = 0;
  TEST_ASSERT_FALSE(conferir(m, 7, "chave-do-par"));
}

void test_espnow_chaves_vazia_longa_e_quase_igual() {
  MsgCima m = {};
  m.grupo = 1;
  assinar(m, "");
  TEST_ASSERT_TRUE(conferir(m, 1, ""));
  TEST_ASSERT_FALSE(conferir(m, 1, "a"));
  char longa[200];
  memset(longa, 'k', sizeof longa);
  longa[199] = 0;  // maior que o bloco de 64 bytes do HMAC
  assinar(m, longa);
  TEST_ASSERT_TRUE(conferir(m, 1, longa));
  longa[198] = 'x';  // so o ultimo caractere muda
  TEST_ASSERT_FALSE(conferir(m, 1, longa));
}

void test_espnow_assinaturas_diferem_entre_mensagens() {
  MsgCima a = {}, b = {};
  a.grupo = b.grupo = 7;
  a.seq = 1;
  b.seq = 2;
  assinar(a, "k");
  assinar(b, "k");
  TEST_ASSERT_TRUE(memcmp(a.tag, b.tag, TAG_BYTES) != 0);
}

void test_anti_repeticao_primeira_mensagem_pode_ter_boot_e_seq_zero() {
  AntiRepeticao a;
  TEST_ASSERT_TRUE(a.aceitar(0, 0));
  TEST_ASSERT_FALSE(a.aceitar(0, 0));
  TEST_ASSERT_TRUE(a.aceitar(0, 1));
}

void test_anti_repeticao_aceita_buracos_na_sequencia() {
  AntiRepeticao a;
  TEST_ASSERT_TRUE(a.aceitar(5, 1));
  TEST_ASSERT_TRUE(a.aceitar(5, 50));  // perdeu 48 mensagens: segue valendo
  TEST_ASSERT_FALSE(a.aceitar(5, 49));
}

void test_anti_repeticao_no_limite_do_contador() {
  AntiRepeticao a;
  TEST_ASSERT_TRUE(a.aceitar(5, 0xFFFFFFFFu));
  TEST_ASSERT_FALSE(a.aceitar(5, 0));            // nao da a volta: so um novo boot libera
  TEST_ASSERT_FALSE(a.aceitar(5, 0xFFFFFFFFu));
  TEST_ASSERT_TRUE(a.aceitar(6, 0));
  TEST_ASSERT_TRUE(a.aceitar(0xFFFFFFFFu, 0));
  TEST_ASSERT_FALSE(a.aceitar(0xFFFFFFFFu, 0));
}

void test_anti_repeticao_so_avanca_com_mensagem_valida() {
  // Fluxo do firmware: confere a assinatura antes de chamar aceitar().
  AntiRepeticao a;
  MsgCima ok = {};
  ok.grupo = 7;
  ok.boot = 4;
  ok.seq = 10;
  assinar(ok, "k");
  MsgCima falsa = ok;
  falsa.seq = 1000;  // atacante tenta "queimar" a sequencia; sem a chave a assinatura nao fecha
  TEST_ASSERT_FALSE(conferir(falsa, 7, "k"));
  TEST_ASSERT_TRUE(conferir(ok, 7, "k") && a.aceitar(ok.boot, ok.seq));
  MsgCima seguinte = ok;
  seguinte.seq = 11;
  assinar(seguinte, "k");
  TEST_ASSERT_TRUE(conferir(seguinte, 7, "k") && a.aceitar(seguinte.boot, seguinte.seq));
}

void test_b1_pressostato_desliga() {
  ControleBaixo c = novoBaixo();
  Saida s[3];
  uint32_t t = 10 * MIN;
  EntradasBaixo e = baixoNormal(t, NivelR::Entre15e60);
  e.pressostato_b1_mapeado = true;
  c.passo(e, t, s);
  TEST_ASSERT_TRUE(s[0].liga);
  correntes(e, c, 5);
  e.pressao_b1_alta = true;
  c.passo(e, t + MIN, s);
  TEST_ASSERT_FALSE(s[0].liga);
}

void test_mapa_padrao_e_invalido() {
  ItemMapa m[N_ENTRADAS];
  TEST_ASSERT_TRUE(lerMapa(MAPA_PADRAO_CIMA, m));
  TEST_ASSERT_ENUM(Func::Caixa30, m[0].func);
  TEST_ASSERT_ENUM(Func::Caixa90, m[15].func);
  TEST_ASSERT_EQUAL_INT(7, m[15].caixa);
  TEST_ASSERT_ENUM(Func::R95, m[18].func);
  TEST_ASSERT_ENUM(Func::PressB4, m[20].func);
  TEST_ASSERT_ENUM(Func::Nenhuma, m[23].func);
  TEST_ASSERT_TRUE(lerMapa(MAPA_PADRAO_BAIXO, m));
  TEST_ASSERT_ENUM(Func::BoiaA, m[0].func);
  TEST_ASSERT_FALSE(lerMapa("c1_30,c9_90", m));  // curto e caixa 9
  TEST_ASSERT_ENUM(Func::BoiaA, m[0].func);     // mapa anterior preservado
  char t[200] = "!boia_a, boia_b ,press_b1";
  for (int i = 3; i < N_ENTRADAS; i++) strcat(t, ",-");
  TEST_ASSERT_TRUE(lerMapa(t, m));
  TEST_ASSERT_TRUE(m[0].invertida);
  TEST_ASSERT_ENUM(Func::BoiaB, m[1].func);
}

// ---------------------------------------------------------------- casos de borda
void test_filtro_atravessa_virada_do_millis() {
  Filtro f(5 * S);
  const uint32_t t0 = 0xFFFFFFFFu - 2 * S;  // 2 s antes de o contador de 32 bits voltar a zero
  f.atualiza(true, t0);
  f.atualiza(true, t0 + 5 * S);  // passa pela virada; 5 s estavel
  TEST_ASSERT_TRUE(f.valido());
  TEST_ASSERT_TRUE(f.estado());
}

void test_4_20ma_limites_do_laco() {
  LeituraNivel l = nivelDeTensao(0.54f);  // 3,6 mA: ainda valido, abaixo do zero da escala
  TEST_ASSERT_TRUE(l.valida);
  TEST_ASSERT_FLOAT_WITHIN(0.01f, 0.0f, l.pct);  // nunca negativo
  TEST_ASSERT_FALSE(nivelDeTensao(0.53f).valida);  // 3,53 mA: laco aberto
  l = nivelDeTensao(3.15f);  // 21 mA: ainda valido, acima do fundo de escala
  TEST_ASSERT_TRUE(l.valida);
  TEST_ASSERT_FLOAT_WITHIN(0.01f, 100.0f, l.pct);  // nunca acima de 100
  TEST_ASSERT_FALSE(nivelDeTensao(3.16f).valida);  // 21,07 mA: curto
  TEST_ASSERT_FALSE(nivelDeTensao(-0.1f).valida);  // tensao negativa do ADC
}

void test_nivel_r_todas_as_combinacoes() {
  // 8 combinacoes de (15, 60, 95): so as 4 "empilhadas" fazem sentido fisico
  const NivelR esperado[8] = {NivelR::Abaixo15,   NivelR::Entre15e60, NivelR::Incoerente, NivelR::Entre60e95,
                              NivelR::Incoerente, NivelR::Incoerente, NivelR::Incoerente, NivelR::Cheia};
  for (int i = 0; i < 8; i++) {
    const bool a15 = i & 1, a60 = i & 2, a95 = i & 4;
    TEST_ASSERT_ENUM(esperado[i], nivelR(a15, a60, a95));
  }
}

void test_bomba_tempo_maximo_atravessa_virada_do_millis() {
  ControleCima c = novoCima();
  EntradasCima e = cimaNormal();
  e.agua30[0] = false;
  e.corrente_b4 = 4.0f;
  const uint32_t t0 = 0xFFFFFFFFu - 10 * MIN;  // 10 min antes da virada
  c.iniciar(t0 - 30 * MIN);
  c.passo(e, t0);
  TEST_ASSERT_TRUE(c.passo(e, t0 + 15 * MIN).liga);  // 15 min depois: ja virou
  TEST_ASSERT_TRUE(c.passo(e, t0 + 15 * MIN + 29 * MIN).liga);
  TEST_ASSERT_FALSE(c.passo(e, t0 + 15 * MIN + 30 * MIN).liga);
  TEST_ASSERT_ENUM(Motivo::TempoMaximo, c.b4.ultimoMotivo());
}

void test_b1_noticia_no_limite_de_10min() {
  ControleBaixo c = novoBaixo();
  Saida s[3];
  uint32_t t = 30 * MIN;
  EntradasBaixo e = baixoNormal(t, NivelR::Abaixo15);
  c.passo(e, t + 10 * MIN, s);  // exatamente 10 min: ainda vale
  TEST_ASSERT_TRUE(c.noticiaRecente());
  TEST_ASSERT_TRUE(s[0].liga);
  ControleBaixo c2 = novoBaixo();
  c2.passo(e, t + 10 * MIN + 1, s);  // 1 ms a mais: nao vale
  TEST_ASSERT_FALSE(c2.noticiaRecente());
  TEST_ASSERT_FALSE(s[0].liga);
  TEST_ASSERT_TRUE(c2.alertas() & A_SEM_NOTICIA_CIMA);
}

void test_b2_fronteiras_dos_limiares() {
  Saida s[3];
  uint32_t t = 10 * MIN;
  EntradasBaixo e = baixoNormal(t, NivelR::Entre60e95);  // R nao pede B1
  // Liga so com B estritamente abaixo de 50 % e A estritamente acima de 15 %
  ControleBaixo c1 = novoBaixo();
  e.cist_b.pct = 50;
  c1.passo(e, t, s);
  TEST_ASSERT_FALSE(s[1].liga);
  ControleBaixo c2 = novoBaixo();
  e.cist_b.pct = 49.9f;
  e.cist_a.pct = 15;
  c2.passo(e, t, s);
  TEST_ASSERT_FALSE(s[1].liga);
  TEST_ASSERT_FALSE(s[1].bloqueia);  // 15 % ainda acima do corte de protecao (10 %)
  ControleBaixo c3 = novoBaixo();
  e.cist_a.pct = 15.1f;
  c3.passo(e, t, s);
  TEST_ASSERT_TRUE(s[1].liga);
  // Origem em 10 % ou menos: protecao e rele de bloqueio
  ControleBaixo c4 = novoBaixo();
  e.cist_a.pct = 10;
  c4.passo(e, t, s);
  TEST_ASSERT_FALSE(s[1].liga);
  TEST_ASSERT_TRUE(s[1].bloqueia);
  // Destino em 95 %: nao liga
  e.cist_a.pct = 80;
  e.cist_b.pct = 95;
  ControleBaixo c5 = novoBaixo();
  c5.passo(e, t, s);
  TEST_ASSERT_FALSE(s[1].liga);
}

void test_reset_da_falha_nao_partiu_permite_nova_partida() {
  ControleBaixo c = novoBaixo();
  Saida s[3];
  uint32_t t = 10 * MIN;
  EntradasBaixo e = baixoNormal(t, NivelR::Abaixo15);
  c.passo(e, t, s);
  c.passo(e, t + 5 * S, s);  // corrente zero: nao partiu
  TEST_ASSERT_ENUM(Falha::NaoPartiu, c.b[0].falha());
  e.cima.recebido_em = t + 30 * MIN;
  c.passo(e, t + 30 * MIN, s);
  TEST_ASSERT_FALSE(s[0].liga);  // travada ate o reset
  TEST_ASSERT_TRUE(s[0].bloqueia);
  c.b[0].resetarFalha();
  c.passo(e, t + 30 * MIN + S, s);
  TEST_ASSERT_TRUE(s[0].liga);
  TEST_ASSERT_ENUM(Falha::Nenhuma, c.b[0].falha());
}

void test_escalonamento_vale_mesmo_sem_exclusivas() {
  ControleBaixo c;
  ConfigBaixo cfg;
  cfg.exclusivas = false;
  c.configurar(cfg);
  c.iniciar(0);
  Saida s[3];
  uint32_t t = 10 * MIN;
  EntradasBaixo e = baixoNormal(t, NivelR::Abaixo15);
  e.cist_b.pct = 40;  // B1 e B2 querem ligar
  c.passo(e, t, s);
  TEST_ASSERT_TRUE(s[0].liga);
  TEST_ASSERT_FALSE(s[1].liga);  // 10 s entre partidas
  e.corrente[0] = 5;
  c.passo(e, t + 9 * S, s);
  TEST_ASSERT_FALSE(s[1].liga);
  c.passo(e, t + 10 * S, s);
  TEST_ASSERT_TRUE(s[1].liga);  // sem exclusivas, as duas podem andar juntas
  TEST_ASSERT_TRUE(s[0].liga);
}

void test_manual_zero_minutos_usa_tempo_maximo_e_conta_como_parada_por_tempo() {
  // Documenta o comportamento atual: um comando manual "0 min" roda ate o tempo maximo e a
  // parada e registrada como tempo maximo (conta para o travamento de 2 seguidas).
  ControleBaixo c = novoBaixo();
  Saida s[3];
  uint32_t t = 30 * MIN;
  EntradasBaixo e = baixoNormal(t, NivelR::Abaixo15);
  c.b[0].comandoLiga(t, 0);
  c.passo(e, t, s);
  TEST_ASSERT_TRUE(s[0].liga);
  correntes(e, c, 5);
  e.cima.recebido_em = t + 20 * MIN;
  c.passo(e, t + 20 * MIN, s);
  TEST_ASSERT_FALSE(s[0].liga);
  TEST_ASSERT_ENUM(Motivo::TempoMaximo, c.b[0].ultimoMotivo());
  TEST_ASSERT_ENUM(Modo::Auto, c.b[0].modo());
}

void test_manual_acima_do_maximo_e_limitado() {
  ControleBaixo c = novoBaixo();
  Saida s[3];
  uint32_t t = 30 * MIN;
  EntradasBaixo e = baixoNormal(t, NivelR::Entre60e95);  // automatico nao pede
  c.b[1].comandoLiga(t, 600);  // pede 10 h; maximo da B2 e 180 min
  c.passo(e, t, s);
  TEST_ASSERT_TRUE(s[1].liga);
  correntes(e, c, 5);
  c.passo(e, t + 179 * MIN, s);
  TEST_ASSERT_TRUE(s[1].liga);
  c.passo(e, t + 180 * MIN, s);
  TEST_ASSERT_FALSE(s[1].liga);
}

void test_comando_desliga_prevalece_sobre_o_automatico() {
  ControleBaixo c = novoBaixo();
  Saida s[3];
  uint32_t t = 30 * MIN;
  EntradasBaixo e = baixoNormal(t, NivelR::Abaixo15);
  c.b[0].comandoDesliga();
  for (int i = 0; i < 5; i++) {
    e.cima.recebido_em = t + i * MIN;
    c.passo(e, t + i * MIN, s);
    TEST_ASSERT_FALSE(s[0].liga);
    TEST_ASSERT_TRUE(s[0].bloqueia);
  }
}

// ---------------------------------------------------------------- cenarios extremos (US-36)
// A B3 cobria a B1; a B1 foi consertada (reset). Sem funcao de reserva, a B3 em automatico
// nao tem por que ficar ligada: tem de parar e deixar a B1 voltar.
void test_b3_para_quando_a_funcao_de_reserva_acaba() {
  ControleBaixo c = novoBaixo(Reserva::Ambas);
  Saida s[3];
  uint32_t t = 10 * MIN;
  EntradasBaixo e = baixoNormal(t, NivelR::Abaixo15);
  c.passo(e, t, s);
  c.passo(e, t + 5 * S, s);   // B1 nao partiu
  c.passo(e, t + 20 * S, s);  // B3 assume
  TEST_ASSERT_TRUE(s[2].liga);
  c.b[0].resetarFalha();
  c.passo(e, t + 30 * S, s);
  TEST_ASSERT_ENUM(FuncaoB3::Parada, c.funcaoB3());
  TEST_ASSERT_FALSE(s[2].liga);
  TEST_ASSERT_ENUM(Motivo::Concluido, c.b[2].ultimoMotivo());
  // A B1 pode partir de novo (o intertravamento nao a prende mais)
  e.cima.recebido_em = t + 6 * MIN;
  c.passo(e, t + 6 * MIN, s);  // passado o intervalo minimo da B1
  TEST_ASSERT_TRUE(s[0].liga);
}

void test_b3_manual_nao_e_parada_pela_falta_de_funcao() {
  ControleBaixo c = novoBaixo(Reserva::Ambas);
  Saida s[3];
  uint32_t t = 10 * MIN;
  EntradasBaixo e = baixoNormal(t, NivelR::Entre60e95);
  c.b[2].comandoLiga(t, 10);
  c.passo(e, t, s);
  TEST_ASSERT_TRUE(s[2].liga);
  for (int i = 1; i <= 8; i++) {
    e.cima.recebido_em = t + i * MIN;
    correntes(e, c, 5);
    c.passo(e, t + i * MIN, s);
    TEST_ASSERT_TRUE(s[2].liga);
  }
  e.cima.recebido_em = t + 10 * MIN;
  c.passo(e, t + 10 * MIN, s);
  TEST_ASSERT_FALSE(s[2].liga);
  TEST_ASSERT_ENUM(Motivo::ManualFim, c.b[2].ultimoMotivo());
}

void test_reserva_so_b1_nao_cobre_a_b2() {
  ControleBaixo c = novoBaixo(Reserva::SoB1);
  Saida s[3];
  uint32_t t = 10 * MIN;
  EntradasBaixo e = baixoNormal(t, NivelR::Entre60e95);
  e.cist_b.pct = 30;
  c.passo(e, t, s);
  TEST_ASSERT_TRUE(s[1].liga);
  c.passo(e, t + 5 * S, s);  // sem corrente: nao partiu
  TEST_ASSERT_ENUM(Falha::NaoPartiu, c.b[1].falha());
  c.passo(e, t + 30 * S, s);
  TEST_ASSERT_ENUM(FuncaoB3::Parada, c.funcaoB3());
  TEST_ASSERT_FALSE(s[2].liga);
  TEST_ASSERT_TRUE(c.alertas() & A_RESERVA_INDISPONIVEL);
  TEST_ASSERT_FALSE(c.alertas() & A_TROCA_RESERVA);
}

void test_b1_e_b2_em_falha_b3_cobre_so_a_b1() {
  ControleBaixo c;
  ConfigBaixo cfg;
  cfg.reserva = Reserva::Ambas;
  cfg.exclusivas = false;  // a B2 tambem tenta partir com a B3 ocupada
  ConfigBomba* todas[3] = {&cfg.b1, &cfg.b2, &cfg.b3};
  for (ConfigBomba* b : todas) {
    b->i_parada_a = 0.5f;
    b->i_seca_a = 3.0f;
    b->i_max_a = 9.0f;
  }
  c.configurar(cfg);
  c.iniciar(0);
  Saida s[3];
  uint32_t t = 10 * MIN;
  EntradasBaixo e = baixoNormal(t, NivelR::Abaixo15);
  e.cist_b.pct = 30;
  c.passo(e, t, s);
  c.passo(e, t + 15 * S, s);  // B1 e B2 ligaram (escalonamento de 10 s) sem corrente
  c.passo(e, t + 21 * S, s);
  c.passo(e, t + 40 * S, s);
  TEST_ASSERT_ENUM(Falha::NaoPartiu, c.b[0].falha());
  TEST_ASSERT_ENUM(Falha::NaoPartiu, c.b[1].falha());
  TEST_ASSERT_ENUM(FuncaoB3::ComoB1, c.funcaoB3());  // a B1 tem prioridade
  TEST_ASSERT_TRUE(c.alertas() & A_TROCA_RESERVA);
  TEST_ASSERT_TRUE(c.alertas() & A_RESERVA_INDISPONIVEL);  // ninguem cobre a B2
}

void test_b3_em_falha_nao_assume_a_funcao() {
  ControleBaixo c = novoBaixo(Reserva::Ambas);
  Saida s[3];
  uint32_t t = 10 * MIN;
  EntradasBaixo e = baixoNormal(t, NivelR::Abaixo15);
  c.passo(e, t, s);
  c.passo(e, t + 5 * S, s);
  c.passo(e, t + 20 * S, s);  // B3 assume
  c.passo(e, t + 26 * S, s);  // sem corrente: a B3 tambem nao parte
  TEST_ASSERT_ENUM(Falha::NaoPartiu, c.b[2].falha());
  c.passo(e, t + 40 * S, s);
  TEST_ASSERT_ENUM(FuncaoB3::Parada, c.funcaoB3());
  TEST_ASSERT_FALSE(s[2].liga);
  TEST_ASSERT_TRUE(s[2].bloqueia);
  TEST_ASSERT_TRUE(c.alertas() & A_RESERVA_INDISPONIVEL);
}

void test_b1_fronteiras_dos_limiares() {
  Saida s[3];
  uint32_t t = 10 * MIN;
  EntradasBaixo e = baixoNormal(t, NivelR::Abaixo15);
  // Liga so com B estritamente acima de 15 %
  ControleBaixo c1 = novoBaixo();
  e.cist_b.pct = 15;
  c1.passo(e, t, s);
  TEST_ASSERT_FALSE(s[0].liga);
  TEST_ASSERT_FALSE(s[0].bloqueia);
  ControleBaixo c2 = novoBaixo();
  e.cist_b.pct = 15.1f;
  c2.passo(e, t, s);
  TEST_ASSERT_TRUE(s[0].liga);
  // Protecao em 10 % ou menos
  ControleBaixo c3 = novoBaixo();
  e.cist_b.pct = 10;
  c3.passo(e, t, s);
  TEST_ASSERT_FALSE(s[0].liga);
  TEST_ASSERT_TRUE(s[0].bloqueia);
  ControleBaixo c4 = novoBaixo();
  e.cist_b.pct = 10.1f;
  c4.passo(e, t, s);
  TEST_ASSERT_FALSE(s[0].bloqueia);
  // R em 60 a 95 %: a B1 nao e chamada
  ControleBaixo c5 = novoBaixo();
  e.cist_b.pct = 80;
  e.cima.r = NivelR::Entre60e95;
  c5.passo(e, t, s);
  TEST_ASSERT_FALSE(s[0].liga);
}

void test_baixo_nada_liga_com_entradas_invalidas_no_boot() {
  ControleBaixo c = novoBaixo(Reserva::Ambas);
  Saida s[3];
  uint32_t t = 10 * MIN;
  EntradasBaixo e = baixoNormal(t, NivelR::Abaixo15);
  e.cist_b.pct = 30;
  e.valido = false;
  for (int i = 0; i < 20; i++) {
    c.passo(e, t + i * S, s);
    for (int k = 0; k < 3; k++) {
      TEST_ASSERT_FALSE(s[k].liga);
      TEST_ASSERT_TRUE(s[k].bloqueia);
    }
  }
}

void test_baixo_as_duas_cisternas_invalidas_bloqueiam_e_alertam() {
  ControleBaixo c = novoBaixo();
  Saida s[3];
  uint32_t t = 10 * MIN;
  EntradasBaixo e = baixoNormal(t, NivelR::Abaixo15);
  e.cist_a.valida = false;
  e.cist_b.valida = false;
  c.passo(e, t, s);
  TEST_ASSERT_FALSE(s[0].liga);
  TEST_ASSERT_FALSE(s[1].liga);
  TEST_ASSERT_TRUE(c.alertas() & A_SENSOR_4_20_FALHA);
  TEST_ASSERT_TRUE(s[0].bloqueia);
  TEST_ASSERT_TRUE(s[1].bloqueia);
}

void test_4_20ma_nan_e_infinito_sao_invalidos() {
  const float nan = NAN;
  const float inf = INFINITY;
  TEST_ASSERT_FALSE(nivelDeTensao(nan).valida);
  TEST_ASSERT_FALSE(nivelDeTensao(inf).valida);
  TEST_ASSERT_FALSE(nivelDeTensao(-inf).valida);
  TEST_ASSERT_FALSE(nivelDeTensao(-0.5f).valida);
}

void test_cima_sem_caixa_usada_nao_liga_e_nao_alerta() {
  ControleCima c = novoCima();
  EntradasCima e = cimaNormal();
  for (int i = 0; i < N_CAIXAS; i++) e.caixa_usada[i] = false;
  e.agua30[0] = false;
  c.passo(e, 10 * MIN);
  Saida s = c.passo(e, 60 * MIN);
  TEST_ASSERT_FALSE(s.liga);
  TEST_ASSERT_FALSE(c.alertas() & A_CAIXA_BAIXA);
}

void test_cima_oito_caixas_baixas_ligam_uma_vez_so() {
  ControleCima c = novoCima();
  EntradasCima e = cimaNormal();
  for (int i = 0; i < N_CAIXAS; i++) e.agua30[i] = false;
  uint32_t t = 10 * MIN;
  c.passo(e, t);
  TEST_ASSERT_TRUE(c.passo(e, t + 15 * MIN).liga);
  const uint32_t eventos = c.b4.contadorEventos();
  e.corrente_b4 = 4;
  for (int m = 16; m < 25; m++) {
    TEST_ASSERT_TRUE(c.passo(e, t + m * MIN).liga);
    TEST_ASSERT_EQUAL_UINT32(eventos, c.b4.contadorEventos());  // nenhuma partida extra
  }
}

void test_cima_pressostato_desde_o_boot_impede_a_partida() {
  ControleCima c = novoCima();
  EntradasCima e = cimaNormal();
  e.pressostato_mapeado = true;
  e.pressao_alta = true;
  e.agua30[0] = false;
  c.passo(e, 10 * MIN);
  TEST_ASSERT_FALSE(c.passo(e, 40 * MIN).liga);
}

void test_corrente_no_limite_da_sobrecorrente_nao_e_falha() {
  ControleCima c = novoCima();
  EntradasCima e = cimaNormal();
  e.agua30[0] = false;
  uint32_t t = 10 * MIN;
  c.passo(e, t);
  c.passo(e, t + 15 * MIN);
  const uint32_t t0 = t + 15 * MIN;
  e.corrente_b4 = 6.0f;  // exatamente o limite: nao e sobrecorrente
  for (int i = 1; i <= 40; i++) c.passo(e, t0 + i * S);
  TEST_ASSERT_ENUM(Falha::Nenhuma, c.b4.falha());
  e.corrente_b4 = 6.1f;
  for (int i = 41; i <= 60; i++) c.passo(e, t0 + i * S);
  TEST_ASSERT_ENUM(Falha::Sobrecorrente, c.b4.falha());
}

int main(int, char**) {
  UNITY_BEGIN();
  RUN_TEST(test_filtro_so_muda_apos_5s);
  RUN_TEST(test_filtro_ignora_oscilacao);
  RUN_TEST(test_filtro_invalido_no_boot);
  RUN_TEST(test_faixa_caixa_e_coerencia);
  RUN_TEST(test_nivel_r_e_coerencia);
  RUN_TEST(test_4_20ma);
  RUN_TEST(test_b4_liga_so_depois_de_15min_baixa);
  RUN_TEST(test_b4_nao_liga_com_r_abaixo_15);
  RUN_TEST(test_b4_desliga_quando_todas_cheias);
  RUN_TEST(test_b4_desliga_quando_r_cai_abaixo_15);
  RUN_TEST(test_b4_tempo_maximo_30min);
  RUN_TEST(test_b4_duas_paradas_por_tempo_maximo_travam);
  RUN_TEST(test_b4_parada_normal_zera_contagem_de_tempo_maximo);
  RUN_TEST(test_b4_intervalo_minimo_5min);
  RUN_TEST(test_b4_nao_liga_logo_apos_boot);
  RUN_TEST(test_b4_pressostato_desliga);
  RUN_TEST(test_b4_boia_minima_bloqueia);
  RUN_TEST(test_b4_par_incoerente_fica_fora);
  RUN_TEST(test_b4_r_incoerente_bloqueia);
  RUN_TEST(test_b4_nao_partiu_pela_corrente);
  RUN_TEST(test_b4_rodando_a_seco);
  RUN_TEST(test_b4_sobrecorrente);
  RUN_TEST(test_b4_sem_medidor_nao_derruba);
  RUN_TEST(test_b4_entradas_invalidas_no_boot_bloqueiam);
  RUN_TEST(test_manual_liga_respeita_protecao_e_tempo);
  RUN_TEST(test_manual_desliga_bloqueia_ate_auto);
  RUN_TEST(test_b1_liga_com_r_abaixo_60_e_cisterna_ok);
  RUN_TEST(test_b1_nao_liga_com_cisterna_b_baixa);
  RUN_TEST(test_b1_desliga_com_r_cheia_ou_cisterna_10);
  RUN_TEST(test_b1_tempo_maximo_20min);
  RUN_TEST(test_b1_sem_noticia_de_cima_nao_liga_sozinha);
  RUN_TEST(test_b1_noticia_de_9min_ainda_vale);
  RUN_TEST(test_b1_perde_comunicacao_ligada_desliga);
  RUN_TEST(test_b1_manual_sem_noticia_permitido_com_tempo);
  RUN_TEST(test_b1_r_incoerente_nao_liga);
  RUN_TEST(test_b1_pressostato_desliga);
  RUN_TEST(test_b3_parada_manual_recusada_com_cisterna_baixa);
  RUN_TEST(test_b3_parada_manual_recusada_com_boia_vazia);
  RUN_TEST(test_b3_parada_manual_liga_com_cisternas_ok);
  RUN_TEST(test_b2_liga_e_desliga);
  RUN_TEST(test_b2_protecao_cisterna_a);
  RUN_TEST(test_b2_sensor_4_20_falho_bloqueia);
  RUN_TEST(test_exclusivas_e_escalonamento);
  RUN_TEST(test_troca_para_b3_quando_b1_nao_parte);
  RUN_TEST(test_sem_reserva_automatica_so_avisa);
  RUN_TEST(test_crc_modbus_e_requisicao_pzem);
  RUN_TEST(test_resposta_pzem);
  RUN_TEST(test_mensagem_espnow_assinada);
  RUN_TEST(test_sha256_vetores_conhecidos);
  RUN_TEST(test_hmac_sha256_rfc4231);
  RUN_TEST(test_espnow_adulteracao_e_crc_forjado_recusados);
  RUN_TEST(test_espnow_anti_repeticao);
  RUN_TEST(test_espnow_qualquer_byte_alterado_e_detectado);
  RUN_TEST(test_espnow_mensagem_da_placa_de_baixo_tambem_e_assinada);
  RUN_TEST(test_espnow_chaves_vazia_longa_e_quase_igual);
  RUN_TEST(test_espnow_assinaturas_diferem_entre_mensagens);
  RUN_TEST(test_anti_repeticao_primeira_mensagem_pode_ter_boot_e_seq_zero);
  RUN_TEST(test_anti_repeticao_aceita_buracos_na_sequencia);
  RUN_TEST(test_anti_repeticao_no_limite_do_contador);
  RUN_TEST(test_anti_repeticao_so_avanca_com_mensagem_valida);
  RUN_TEST(test_mapa_padrao_e_invalido);
  RUN_TEST(test_filtro_atravessa_virada_do_millis);
  RUN_TEST(test_4_20ma_limites_do_laco);
  RUN_TEST(test_nivel_r_todas_as_combinacoes);
  RUN_TEST(test_bomba_tempo_maximo_atravessa_virada_do_millis);
  RUN_TEST(test_b1_noticia_no_limite_de_10min);
  RUN_TEST(test_b2_fronteiras_dos_limiares);
  RUN_TEST(test_reset_da_falha_nao_partiu_permite_nova_partida);
  RUN_TEST(test_escalonamento_vale_mesmo_sem_exclusivas);
  RUN_TEST(test_manual_zero_minutos_usa_tempo_maximo_e_conta_como_parada_por_tempo);
  RUN_TEST(test_manual_acima_do_maximo_e_limitado);
  RUN_TEST(test_comando_desliga_prevalece_sobre_o_automatico);
  RUN_TEST(test_b3_para_quando_a_funcao_de_reserva_acaba);
  RUN_TEST(test_b3_manual_nao_e_parada_pela_falta_de_funcao);
  RUN_TEST(test_reserva_so_b1_nao_cobre_a_b2);
  RUN_TEST(test_b1_e_b2_em_falha_b3_cobre_so_a_b1);
  RUN_TEST(test_b3_em_falha_nao_assume_a_funcao);
  RUN_TEST(test_b1_fronteiras_dos_limiares);
  RUN_TEST(test_baixo_nada_liga_com_entradas_invalidas_no_boot);
  RUN_TEST(test_baixo_as_duas_cisternas_invalidas_bloqueiam_e_alertam);
  RUN_TEST(test_4_20ma_nan_e_infinito_sao_invalidos);
  RUN_TEST(test_cima_sem_caixa_usada_nao_liga_e_nao_alerta);
  RUN_TEST(test_cima_oito_caixas_baixas_ligam_uma_vez_so);
  RUN_TEST(test_cima_pressostato_desde_o_boot_impede_a_partida);
  RUN_TEST(test_corrente_no_limite_da_sobrecorrente_nao_e_falha);
  return UNITY_END();
}
