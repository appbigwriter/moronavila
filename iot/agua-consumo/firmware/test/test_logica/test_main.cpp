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

void test_estrela_rapida_janela_padrao() {
  // 50 pulsos/s (meio periodo de 10 ms) com oscilacao de 0,5 ms em cada borda
  Debounce d;  // DEBOUNCE_MS = 3
  d.reiniciar(false, 0);
  uint32_t n = 0;
  for (uint32_t k = 0; k < 50; k++) {
    uint32_t t0 = k * 20;
    d.borda(true, t0);
    d.borda(false, t0);
    d.borda(true, t0 + 1);
    for (uint32_t t = t0 + 1; t < t0 + 10; t++) n += d.atualizar(t);
    d.borda(false, t0 + 10);
    d.borda(true, t0 + 10);
    d.borda(false, t0 + 11);
    for (uint32_t t = t0 + 11; t < t0 + 20; t++) n += d.atualizar(t);
  }
  TEST_ASSERT_EQUAL_UINT32(50, n);
}

void test_nivel_ativo_baixo() {
  Debounce d(20, false);
  d.reiniciar(true, 0);
  d.borda(false, 10);
  TEST_ASSERT_TRUE(d.atualizar(30));
}

// ---------------------------------------------------------------- acumulado
void test_ul_por_pulso() {
  TEST_ASSERT_EQUAL_UINT32(1000000, ul_por_pulso(1.0));
  TEST_ASSERT_EQUAL_UINT32(100000, ul_por_pulso(10.0));
  TEST_ASSERT_EQUAL_UINT32(27027, ul_por_pulso(37.0));
  TEST_ASSERT_EQUAL_UINT32(ul_por_pulso(PPL_PADRAO), ul_por_pulso(0.0));  // invalido -> padrao
  TEST_ASSERT_EQUAL_UINT32(ul_por_pulso(PPL_PADRAO), ul_por_pulso(-3.0));
}

void test_acumulado_inteiro() {
  Acumulador a;
  a.configurar(1.0);  // 1 pulso por litro
  for (int i = 0; i < 1234; i++) a.pulso();
  TEST_ASSERT_EQUAL_UINT64(1234000000ULL, a.microlitros());
  TEST_ASSERT_EQUAL_UINT64(1234ULL, a.pulsos());
  TEST_ASSERT_DOUBLE_WITHIN(1e-9, 1234.0, a.litros());
}

void test_acumulado_fator_decimal() {
  Acumulador a;
  a.configurar(37.0);  // estrela: 37 pulsos por litro
  a.pulso(37000);      // 1000 L
  TEST_ASSERT_DOUBLE_WITHIN(0.05, 1000.0, a.litros());  // erro de arredondamento < 0,005 %
}

void test_acumulado_troca_de_fator() {
  Acumulador a;
  a.configurar(10.0);
  a.pulso(30);         // 3 L
  a.configurar(20.0);  // troca so vale para os proximos
  a.pulso(20);         // 1 L
  TEST_ASSERT_DOUBLE_WITHIN(1e-9, 4.0, a.litros());
  TEST_ASSERT_EQUAL_UINT64(50ULL, a.pulsos());
}

void test_acumulado_restaurar_continua() {
  Acumulador a;
  a.configurar(1.0);
  a.restaurar(15342500000ULL, 15342ULL);
  a.pulso();
  TEST_ASSERT_DOUBLE_WITHIN(1e-6, 15343.5, a.litros());
}

void test_acumulado_fator_invalido_usa_padrao() {
  Acumulador a;
  a.configurar(0.0);
  TEST_ASSERT_DOUBLE_WITHIN(1e-9, PPL_PADRAO, a.pulsos_por_litro());
}

// ---------------------------------------------------------------- calibracao
void test_calibracao_balde_10_litros() {
  Calibracao c;
  double ppl = 0;
  c.iniciar(5000);
  TEST_ASSERT_TRUE(c.ativa());
  TEST_ASSERT_EQUAL_UINT64(370, c.pulsos_desde_inicio(5370));
  TEST_ASSERT_TRUE(c.concluir(5370, 10.0, ppl) == ResultadoCalibracao::OK);
  TEST_ASSERT_DOUBLE_WITHIN(1e-9, 37.0, ppl);
  TEST_ASSERT_FALSE(c.ativa());
}

void test_calibracao_erros() {
  Calibracao c;
  double ppl = -1;
  TEST_ASSERT_TRUE(c.concluir(100, 10.0, ppl) == ResultadoCalibracao::NAO_INICIADA);
  c.iniciar(100);
  TEST_ASSERT_TRUE(c.concluir(200, 0.0, ppl) == ResultadoCalibracao::VOLUME_INVALIDO);
  TEST_ASSERT_TRUE(c.concluir(110, 10.0, ppl) == ResultadoCalibracao::POUCOS_PULSOS);
  TEST_ASSERT_TRUE(c.ativa());  // continua aberta para passar mais agua
  TEST_ASSERT_TRUE(c.concluir(150, 1e-6, ppl) == ResultadoCalibracao::FATOR_INVALIDO);
  TEST_ASSERT_DOUBLE_WITHIN(1e-9, -1, ppl);  // nao mexeu no fator
  c.cancelar();
  TEST_ASSERT_FALSE(c.ativa());
}

void test_calibracao_fator_fora_da_faixa() {
  Calibracao c;
  double ppl = 0;
  c.iniciar(0);
  TEST_ASSERT_TRUE(c.concluir(100000, 0.001, ppl) == ResultadoCalibracao::FATOR_INVALIDO);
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
  for (int i = 0; i < 1999; i++) g.pulso();
  TEST_ASSERT_FALSE(g.deve_gravar(1000, true));
  g.pulso();
  TEST_ASSERT_TRUE(g.deve_gravar(1000, true));
  g.gravou(1000);
  g.pulso();
  TEST_ASSERT_FALSE(g.deve_gravar(1000 + 9UL * 60 * 1000, true));
  TEST_ASSERT_TRUE(g.deve_gravar(1000 + 10UL * 60 * 1000, true));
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
  for (int k = 1; k <= 5; k++) abriu |= v.registrar_intervalo(static_cast<uint16_t>(60 + 10 * k), 5);
  TEST_ASSERT_FALSE(abriu);
  TEST_ASSERT_TRUE(v.registrar_intervalo(120, 5));  // sexto intervalo
  TEST_ASSERT_TRUE(v.em_alerta());
  TEST_ASSERT_FALSE(v.registrar_intervalo(130, 9));  // ja aberto: nao repete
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
  for (int k = 0; k < 6; k++) abriu |= v.registrar_intervalo(static_cast<uint16_t>(1390 + 10 * k - (k >= 5 ? 1440 : 0)), 4);
  // 23:10 ... 23:50 e 00:00: o sexto cai na janela
  TEST_ASSERT_TRUE(abriu);
}

void test_ruido_abaixo_do_minimo_nao_conta() {
  DetectorVazamento v;  // pulsos_minimos = 3
  bool abriu = false;
  for (int k = 0; k < 12; k++) abriu |= v.registrar_intervalo(static_cast<uint16_t>(10 * k), 2);
  TEST_ASSERT_FALSE(abriu);
  TEST_ASSERT_EQUAL_UINT16(0, v.intervalos_seguidos());
}

void test_intervalo_sem_vazao_zera() {
  DetectorVazamento v;
  for (int k = 0; k < 5; k++) v.registrar_intervalo(static_cast<uint16_t>(10 * k), 3);
  v.registrar_intervalo(50, 0);
  TEST_ASSERT_EQUAL_UINT16(0, v.intervalos_seguidos());
  TEST_ASSERT_FALSE(v.registrar_intervalo(60, 3));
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
  TEST_ASSERT_DOUBLE_WITHIN(1e-9, 2.0, vazao_lpm(200, 10.0, 10));   // 20 L em 10 min
  TEST_ASSERT_DOUBLE_WITHIN(1e-9, 0.0, vazao_lpm(5, 10.0, 0));
  TEST_ASSERT_DOUBLE_WITHIN(1e-9, 0.0, vazao_lpm(5, 0.0, 10));
}

void test_autonomia() {
  // 2200 mAh uteis, 8 sensores a 17,5 mA + ESP32 ~5 mA = 145 mA -> ~15 h
  TEST_ASSERT_DOUBLE_WITHIN(0.1, 15.2, autonomia_h(2200, 8 * 17.5 + 5));
  TEST_ASSERT_DOUBLE_WITHIN(1e-9, 0.0, autonomia_h(2200, 0));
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
  RUN_TEST(test_estrela_rapida_janela_padrao);
  RUN_TEST(test_ul_por_pulso);
  RUN_TEST(test_acumulado_inteiro);
  RUN_TEST(test_acumulado_fator_decimal);
  RUN_TEST(test_acumulado_troca_de_fator);
  RUN_TEST(test_acumulado_restaurar_continua);
  RUN_TEST(test_acumulado_fator_invalido_usa_padrao);
  RUN_TEST(test_calibracao_balde_10_litros);
  RUN_TEST(test_calibracao_erros);
  RUN_TEST(test_calibracao_fator_fora_da_faixa);
  RUN_TEST(test_gravacao_rede_a_cada_5_min);
  RUN_TEST(test_gravacao_bateria_por_pulsos_e_tempo);
  RUN_TEST(test_janela_madrugada);
  RUN_TEST(test_vazamento_uma_hora_de_madrugada);
  RUN_TEST(test_sem_alerta_de_dia);
  RUN_TEST(test_vazao_desde_a_noite_alerta_a_meia_noite);
  RUN_TEST(test_ruido_abaixo_do_minimo_nao_conta);
  RUN_TEST(test_intervalo_sem_vazao_zera);
  RUN_TEST(test_bateria);
  RUN_TEST(test_vazao_lpm);
  RUN_TEST(test_autonomia);
  return UNITY_END();
}
