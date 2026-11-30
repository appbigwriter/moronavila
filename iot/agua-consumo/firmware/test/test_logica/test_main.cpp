// Testes da logica pura do medidor de agua (pio test -e native).
#include <unity.h>

#include <AguaLogica.h>

using namespace agua;

void setUp() {}
void tearDown() {}

// ---------------------------------------------------------------- debounce
void test_pulso_limpo_conta_um() {
  Debounce d(20, true);
  d.reiniciar(false, 0);
  d.borda(true, 100);
  TEST_ASSERT_FALSE(d.atualizar(110));  // ainda dentro da janela
  TEST_ASSERT_TRUE(d.atualizar(120));   // 20 ms estavel: conta
  TEST_ASSERT_FALSE(d.atualizar(500));  // nao conta de novo
}

void test_repique_no_fechamento_conta_um() {
  Debounce d(20, true);
  d.reiniciar(false, 0);
  uint32_t n = 0;
  // fecha com repique de 5 ms
  d.borda(true, 100);
  n += d.atualizar(101);
  d.borda(false, 102);
  n += d.atualizar(103);
  d.borda(true, 104);
  n += d.atualizar(110);
  d.borda(false, 105);
  d.borda(true, 106);
  for (uint32_t t = 107; t < 200; t++) n += d.atualizar(t);
  TEST_ASSERT_EQUAL_UINT32(1, n);
}

void test_repique_na_abertura_nao_conta() {
  Debounce d(20, true);
  d.reiniciar(false, 0);
  uint32_t n = 0;
  d.borda(true, 0);
  for (uint32_t t = 1; t < 1000; t++) n += d.atualizar(t);  // fechado 1 s
  // abre com repique depois de muito tempo fechado
  d.borda(false, 1000);
  n += d.atualizar(1001);
  d.borda(true, 1002);
  n += d.atualizar(1003);
  d.borda(false, 1004);
  for (uint32_t t = 1005; t < 1100; t++) n += d.atualizar(t);
  TEST_ASSERT_EQUAL_UINT32(1, n);
  TEST_ASSERT_FALSE(d.nivel_estavel());
}

void test_pulso_curto_demais_ignorado() {
  Debounce d(20, true);
  d.reiniciar(false, 0);
  d.borda(true, 100);
  d.borda(false, 110);  // 10 ms: ruido
  uint32_t n = 0;
  for (uint32_t t = 111; t < 300; t++) n += d.atualizar(t);
  TEST_ASSERT_EQUAL_UINT32(0, n);
}

void test_varios_pulsos() {
  Debounce d(20, true);
  d.reiniciar(false, 0);
  uint32_t n = 0;
  for (uint32_t k = 0; k < 10; k++) {
    uint32_t t0 = k * 2000;
    d.borda(true, t0);
    n += d.atualizar(t0 + 25);
    d.borda(false, t0 + 1000);
    n += d.atualizar(t0 + 1025);
  }
  TEST_ASSERT_EQUAL_UINT32(10, n);
}

void test_debounce_volta_do_relogio() {
  Debounce d(20, true);
  d.reiniciar(false, 0xFFFFFFF0u);
  d.borda(true, 0xFFFFFFF5u);
  TEST_ASSERT_FALSE(d.atualizar(0x00000002u));  // 13 ms depois
  TEST_ASSERT_TRUE(d.atualizar(0x00000010u));   // 27 ms depois
}

void test_nivel_ativo_baixo() {
  Debounce d(20, false);
  d.reiniciar(true, 0);
  d.borda(false, 10);
  TEST_ASSERT_TRUE(d.atualizar(30));
}

// ---------------------------------------------------------------- acumulado
void test_acumulado_um_litro_por_pulso() {
  Acumulador a;
  for (int i = 0; i < 1234; i++) a.pulso();
  TEST_ASSERT_EQUAL_UINT64(1234000ULL, a.mililitros());
  TEST_ASSERT_EQUAL_UINT64(1234ULL, a.pulsos());
  TEST_ASSERT_DOUBLE_WITHIN(1e-9, 1234.0, a.litros());
}

void test_acumulado_dez_litros_e_troca() {
  Acumulador a;
  a.configurar(10000);
  a.pulso(3);
  a.configurar(1000);  // troca so vale para os proximos
  a.pulso(2);
  TEST_ASSERT_EQUAL_UINT64(32000ULL, a.mililitros());
  TEST_ASSERT_EQUAL_UINT64(5ULL, a.pulsos());
}

void test_acumulado_restaurar_continua() {
  Acumulador a;
  a.restaurar(15342500ULL, 15342ULL);
  a.pulso();
  TEST_ASSERT_DOUBLE_WITHIN(1e-6, 15343.5, a.litros());
}

void test_acumulado_zero_ml_vira_um() {
  Acumulador a;
  a.configurar(0);
  TEST_ASSERT_EQUAL_UINT32(1, a.ml_por_pulso());
}

void test_acumulado_nao_estoura_32_bits() {
  Acumulador a;
  a.restaurar(4294967000ULL, 0);
  a.pulso(1);
  TEST_ASSERT_EQUAL_UINT64(4294968000ULL, a.mililitros());
}

// ---------------------------------------------------------------- gravacao
void test_gravacao_rede_a_cada_5_min() {
  PoliticaGravacao g;
  g.gravou(0);
  TEST_ASSERT_FALSE(g.deve_gravar(10UL * 60 * 1000, false));  // nada pendente
  g.pulso();
  TEST_ASSERT_FALSE(g.deve_gravar(4UL * 60 * 1000, false));
  TEST_ASSERT_TRUE(g.deve_gravar(5UL * 60 * 1000, false));
}

void test_gravacao_bateria_por_pulsos_e_tempo() {
  PoliticaGravacao g;
  g.gravou(0);
  for (int i = 0; i < 19; i++) g.pulso();
  TEST_ASSERT_FALSE(g.deve_gravar(1000, true));
  g.pulso();
  TEST_ASSERT_TRUE(g.deve_gravar(1000, true));
  g.gravou(1000);
  g.pulso();
  TEST_ASSERT_FALSE(g.deve_gravar(1000 + 29UL * 60 * 1000, true));
  TEST_ASSERT_TRUE(g.deve_gravar(1000 + 30UL * 60 * 1000, true));
}

// ---------------------------------------------------------------- vazamento
void test_janela_madrugada() {
  TEST_ASSERT_TRUE(dentro_da_janela(0, 0, 300));
  TEST_ASSERT_TRUE(dentro_da_janela(299, 0, 300));
  TEST_ASSERT_FALSE(dentro_da_janela(300, 0, 300));
  TEST_ASSERT_TRUE(dentro_da_janela(1400, 1380, 300));  // 23:00 a 05:00
  TEST_ASSERT_TRUE(dentro_da_janela(60, 1380, 300));
  TEST_ASSERT_FALSE(dentro_da_janela(720, 1380, 300));
  TEST_ASSERT_FALSE(dentro_da_janela(10, 5, 5));
}

void test_vazamento_uma_hora_de_madrugada() {
  DetectorVazamento v;  // 00:00-05:00, intervalos de 10 min, 6 seguidos
  bool abriu = false;
  for (int k = 1; k <= 5; k++) abriu |= v.registrar_intervalo(static_cast<uint16_t>(60 + 10 * k), 1);
  TEST_ASSERT_FALSE(abriu);
  TEST_ASSERT_TRUE(v.registrar_intervalo(120, 1));  // sexto intervalo
  TEST_ASSERT_TRUE(v.em_alerta());
  TEST_ASSERT_FALSE(v.registrar_intervalo(130, 2));  // ja aberto: nao repete
  TEST_ASSERT_FALSE(v.registrar_intervalo(140, 0));  // parou: fecha
  TEST_ASSERT_FALSE(v.em_alerta());
}

void test_sem_alerta_de_dia() {
  DetectorVazamento v;
  bool abriu = false;
  for (int k = 0; k < 30; k++) abriu |= v.registrar_intervalo(static_cast<uint16_t>(600 + 10 * k), 3);
  TEST_ASSERT_FALSE(abriu);
  TEST_ASSERT_FALSE(v.em_alerta());
  TEST_ASSERT_EQUAL_UINT16(30, v.intervalos_seguidos());
}

void test_vazao_desde_a_noite_alerta_a_meia_noite() {
  DetectorVazamento v;
  bool abriu = false;
  for (int k = 0; k < 6; k++) abriu |= v.registrar_intervalo(static_cast<uint16_t>(1390 + 10 * k - (k >= 5 ? 1440 : 0)), 1);
  // 23:10 ... 23:50 e 00:00: o sexto cai na janela
  TEST_ASSERT_TRUE(abriu);
}

void test_intervalo_sem_vazao_zera() {
  DetectorVazamento v;
  for (int k = 0; k < 5; k++) v.registrar_intervalo(static_cast<uint16_t>(10 * k), 1);
  v.registrar_intervalo(50, 0);
  TEST_ASSERT_EQUAL_UINT16(0, v.intervalos_seguidos());
  TEST_ASSERT_FALSE(v.registrar_intervalo(60, 1));
}

// ---------------------------------------------------------------- bateria
void test_bateria() {
  TEST_ASSERT_EQUAL_UINT16(4100, bateria_mv(2050));
  TEST_ASSERT_EQUAL_UINT8(0, bateria_pct(3200));
  TEST_ASSERT_EQUAL_UINT8(100, bateria_pct(4200));
  TEST_ASSERT_EQUAL_UINT8(50, bateria_pct(3725));
  TEST_ASSERT_TRUE(bateria_fraca(3400));
  TEST_ASSERT_FALSE(bateria_fraca(3700));
}

void test_vazao_lpm() {
  TEST_ASSERT_DOUBLE_WITHIN(1e-9, 2.0, vazao_lpm(20, 1000, 10));
  TEST_ASSERT_DOUBLE_WITHIN(1e-9, 0.0, vazao_lpm(5, 1000, 0));
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_pulso_limpo_conta_um);
  RUN_TEST(test_repique_no_fechamento_conta_um);
  RUN_TEST(test_repique_na_abertura_nao_conta);
  RUN_TEST(test_pulso_curto_demais_ignorado);
  RUN_TEST(test_varios_pulsos);
  RUN_TEST(test_debounce_volta_do_relogio);
  RUN_TEST(test_nivel_ativo_baixo);
  RUN_TEST(test_acumulado_um_litro_por_pulso);
  RUN_TEST(test_acumulado_dez_litros_e_troca);
  RUN_TEST(test_acumulado_restaurar_continua);
  RUN_TEST(test_acumulado_zero_ml_vira_um);
  RUN_TEST(test_acumulado_nao_estoura_32_bits);
  RUN_TEST(test_gravacao_rede_a_cada_5_min);
  RUN_TEST(test_gravacao_bateria_por_pulsos_e_tempo);
  RUN_TEST(test_janela_madrugada);
  RUN_TEST(test_vazamento_uma_hora_de_madrugada);
  RUN_TEST(test_sem_alerta_de_dia);
  RUN_TEST(test_vazao_desde_a_noite_alerta_a_meia_noite);
  RUN_TEST(test_intervalo_sem_vazao_zera);
  RUN_TEST(test_bateria);
  RUN_TEST(test_vazao_lpm);
  return UNITY_END();
}
