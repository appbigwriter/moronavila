// Testes da lógica pura do mini nobreak (rodam no PC: pio test -e native).
#include <math.h>
#include <unity.h>

#include "nobreak_logica.h"

using namespace nobreak;

void setUp() {}
void tearDown() {}

// ------------------------------------------------------------ contador de carga
void test_contador_descarga_integra_wh() {
  ContadorCarga c;
  c.iniciar(38.4f, true);
  // 12,8 V x 1 A por 1 h = 12,8 Wh
  for (int s = 0; s < 3600; s++) c.atualizar(12.8f, -1.0f, 1.0f, false);
  TEST_ASSERT_FLOAT_WITHIN(0.01f, 38.4f - 12.8f, c.energiaWh());
  TEST_ASSERT_FLOAT_WITHIN(0.01f, 12.8f, c.whDescarregados());
  TEST_ASSERT_FLOAT_WITHIN(0.1f, 66.67f, c.percentual());
}

void test_contador_carga_aplica_eficiencia_e_limita() {
  ContadorCarga c;
  c.iniciar(10.0f, true);
  for (int s = 0; s < 3600; s++) c.atualizar(14.0f, 1.0f, 1.0f, true);  // 14 Wh entram
  TEST_ASSERT_FLOAT_WITHIN(0.01f, 10.0f + 14.0f * 0.96f, c.energiaWh());
  TEST_ASSERT_FLOAT_WITHIN(0.01f, 14.0f, c.whCarregados());
  for (int s = 0; s < 3 * 3600; s++) c.atualizar(14.0f, 1.0f, 1.0f, true);
  TEST_ASSERT_EQUAL_FLOAT(38.4f, c.energiaWh());  // não passa da capacidade
  TEST_ASSERT_EQUAL_FLOAT(100.0f, c.percentual());
}

void test_contador_nao_fica_negativo() {
  ContadorCarga c;
  c.iniciar(1.0f, true);
  for (int s = 0; s < 3600; s++) c.atualizar(12.0f, -2.0f, 1.0f, false);
  TEST_ASSERT_EQUAL_FLOAT(0.0f, c.energiaWh());
}

void test_recalibra_em_100_quando_carregador_termina() {
  ContadorCarga c;
  c.iniciar(20.0f, false);
  TEST_ASSERT_FALSE(c.calibrado());
  bool recal = false;
  // 59 s na condição de cheia: ainda não
  for (int s = 0; s < 59; s++) recal |= c.atualizar(14.35f, 0.05f, 1.0f, true);
  TEST_ASSERT_FALSE(recal);
  recal = c.atualizar(14.35f, 0.05f, 1.0f, true);
  TEST_ASSERT_TRUE(recal);
  TEST_ASSERT_TRUE(c.calibrado());
  TEST_ASSERT_EQUAL_FLOAT(100.0f, c.percentual());
}

void test_recalibra_em_100_com_tensao_do_carregador_a_14v2() {
  ContadorCarga c;
  c.iniciar(20.0f, true, 5.0f, 0);
  bool recal = false;
  for (int s = 0; s < 60; s++) recal |= c.atualizar(14.1f, 0.05f, 1.0f, true);
  TEST_ASSERT_TRUE(recal);
  TEST_ASSERT_FLOAT_WITHIN(0.01f, 100.0f, c.percentual());
}

void test_nao_recalibra_com_corrente_alta_ou_carregador_desligado() {
  ContadorCarga c;
  c.iniciar(20.0f, false);
  bool recal = false;
  for (int s = 0; s < 300; s++) recal |= c.atualizar(14.35f, 0.5f, 1.0f, true);   // ainda em CC
  for (int s = 0; s < 300; s++) recal |= c.atualizar(14.35f, 0.0f, 1.0f, false);  // carga desligada
  for (int s = 0; s < 300; s++) recal |= c.atualizar(13.3f, 0.0f, 1.0f, true);    // tensão baixa
  TEST_ASSERT_FALSE(recal);
  TEST_ASSERT_FALSE(c.calibrado());
}

void test_interrupcao_reinicia_contagem_de_cheia() {
  ContadorCarga c;
  c.iniciar(20.0f, false);
  bool recal = false;
  for (int s = 0; s < 40; s++) recal |= c.atualizar(14.35f, 0.05f, 1.0f, true);
  recal |= c.atualizar(14.35f, 0.5f, 1.0f, true);  // corrente subiu: zera
  for (int s = 0; s < 40; s++) recal |= c.atualizar(14.35f, 0.05f, 1.0f, true);
  TEST_ASSERT_FALSE(recal);
}

void test_corte_mede_capacidade_real() {
  ContadorCarga c;
  c.iniciar(0, false);
  c.recalibrarCheio();
  for (int s = 0; s < 3600; s++) c.atualizar(14.3f, 0.02f, 1.0f, true);  // flutuação antes da queda
  // pacote fraco: entrega 27 Wh entre 100 % e o corte -> 27 / 0,9 = 30 Wh
  for (int s = 0; s < 3600; s++) c.atualizar(13.5f, -2.0f, 1.0f, false);
  c.registrarCorte();
  TEST_ASSERT_FLOAT_WITHIN(0.05f, 30.0f, c.capacidadeMedidaWh());
  TEST_ASSERT_FLOAT_WITHIN(0.01f, 10.0f, c.percentual());  // recalibra na reserva
}

void test_fim_de_carga_nao_repete_ate_descarregar() {
  ContadorCarga c;
  c.iniciar(20.0f, false);
  int recal = 0;
  for (int s = 0; s < 600; s++) recal += c.atualizar(14.35f, 0.05f, 1.0f, true);
  TEST_ASSERT_EQUAL_INT(1, recal);  // 10 min em flutuação: uma vez só
  for (int s = 0; s < 60; s++) c.atualizar(13.2f, -1.0f, 1.0f, false);
  for (int s = 0; s < 60; s++) recal += c.atualizar(14.35f, 0.05f, 1.0f, true);
  TEST_ASSERT_EQUAL_INT(2, recal);  // depois de descarregar, rearma
}

void test_recarga_parcial_invalida_medicao_de_capacidade() {
  ContadorCarga c;
  c.iniciar(0, false);
  c.recalibrarCheio();
  for (int s = 0; s < 3600; s++) c.atualizar(14.3f, 0.02f, 1.0f, true);   // flutuação: não invalida
  for (int s = 0; s < 1800; s++) c.atualizar(13.0f, -2.0f, 1.0f, false);  // 13 Wh
  for (int s = 0; s < 600; s++) c.atualizar(14.0f, 1.0f, 1.0f, true);     // volta a carregar
  for (int s = 0; s < 3600; s++) c.atualizar(12.8f, -2.0f, 1.0f, false);
  c.registrarCorte();
  TEST_ASSERT_EQUAL_FLOAT(0.0f, c.capacidadeMedidaWh());
}

void test_medicao_sobrevive_a_reinicio() {
  ContadorCarga c;
  c.iniciar(20.0f, true, 10.0f, 35.0f);  // valores restaurados da memória
  TEST_ASSERT_EQUAL_FLOAT(35.0f, c.capacidadeMedidaWh());
  for (int s = 0; s < 3600; s++) c.atualizar(12.8f, -1.25f, 1.0f, false);  // +16 Wh
  c.registrarCorte();
  TEST_ASSERT_FLOAT_WITHIN(0.05f, 26.0f / 0.9f, c.capacidadeMedidaWh());
  ContadorCarga d;
  d.iniciar(20.0f, true);  // sem o acumulado: não mede
  for (int s = 0; s < 3600; s++) d.atualizar(12.8f, -1.25f, 1.0f, false);
  d.registrarCorte();
  TEST_ASSERT_EQUAL_FLOAT(0.0f, d.capacidadeMedidaWh());
}

void test_corte_sem_calibracao_nao_mede_capacidade() {
  ContadorCarga c;
  c.iniciarPorTensao(13.2f);
  for (int s = 0; s < 600; s++) c.atualizar(12.5f, -1.0f, 1.0f, false);
  c.registrarCorte();
  TEST_ASSERT_EQUAL_FLOAT(0.0f, c.capacidadeMedidaWh());
}

void test_percentual_por_tensao() {
  TEST_ASSERT_EQUAL_FLOAT(100.0f, ContadorCarga::percentualPorTensao(14.0f));
  TEST_ASSERT_EQUAL_FLOAT(0.0f, ContadorCarga::percentualPorTensao(9.5f));
  TEST_ASSERT_FLOAT_WITHIN(0.01f, 10.0f, ContadorCarga::percentualPorTensao(11.6f));
  TEST_ASSERT_FLOAT_WITHIN(0.01f, 70.0f, ContadorCarga::percentualPorTensao(13.25f));
}

// ------------------------------------------------------------ autonomia
void test_media_potencia_janela_de_5_min() {
  MediaPotencia m;
  TEST_ASSERT_EQUAL_FLOAT(0.0f, m.media());
  for (int s = 0; s < 300; s++) m.adicionar(10.0f);
  TEST_ASSERT_EQUAL_FLOAT(10.0f, m.media());
  TEST_ASSERT_EQUAL_UINT32(300, m.amostras());
  // mais 5 min a 4 W: a janela só deve ver os 4 W
  for (int s = 0; s < 300; s++) m.adicionar(4.0f);
  TEST_ASSERT_FLOAT_WITHIN(0.001f, 4.0f, m.media());
  TEST_ASSERT_EQUAL_UINT32(300, m.amostras());
}

void test_media_potencia_parcial() {
  MediaPotencia m;
  for (int s = 0; s < 15; s++) m.adicionar(s < 10 ? 6.0f : 12.0f);
  TEST_ASSERT_FLOAT_WITHIN(0.001f, (10 * 6.0f + 5 * 12.0f) / 15.0f, m.media());
}

void test_autonomia_minutos() {
  // 30 Wh acima da reserva a 10 W = 3 h
  TEST_ASSERT_EQUAL_INT(180, autonomiaMinutos(33.84f, 3.84f, 10.0f));
  TEST_ASSERT_EQUAL_INT(0, autonomiaMinutos(3.0f, 3.84f, 10.0f));
  TEST_ASSERT_EQUAL_INT(-1, autonomiaMinutos(30.0f, 3.84f, 0.1f));  // sem carga
}

// ------------------------------------------------------------ regras de corte
void test_corte_a_11v6_depois_de_confirmar() {
  ChaveSaida s;
  TEST_ASSERT_TRUE(s.ligada());
  for (int k = 0; k < 4; k++) TEST_ASSERT_EQUAL(Evento::Nenhum, s.atualizar(11.5f, false, 1.0f));
  TEST_ASSERT_EQUAL(Evento::Corte, s.atualizar(11.5f, false, 1.0f));
  TEST_ASSERT_FALSE(s.ligada());
}

void test_pico_de_carga_nao_corta() {
  ChaveSaida s;
  for (int k = 0; k < 20; k++) {
    s.atualizar(11.4f, false, 1.0f);  // 3 s abaixo
    s.atualizar(11.4f, false, 1.0f);
    s.atualizar(11.4f, false, 1.0f);
    s.atualizar(12.2f, false, 1.0f);  // volta: zera a contagem
  }
  TEST_ASSERT_TRUE(s.ligada());
}

void test_acima_do_corte_nao_corta() {
  ChaveSaida s;
  for (int k = 0; k < 100; k++) s.atualizar(11.61f, false, 1.0f);
  TEST_ASSERT_TRUE(s.ligada());
}

void test_com_rede_nao_corta() {
  ChaveSaida s;
  for (int k = 0; k < 100; k++) s.atualizar(11.0f, true, 1.0f);
  TEST_ASSERT_TRUE(s.ligada());
}

void test_com_rede_e_descarga_corta_a_11v6() {
  // buck queimado ou teste de autonomia: VIN presente, mas a bateria alimenta a carga
  ChaveSaida s;
  for (int k = 0; k < 4; k++) TEST_ASSERT_EQUAL(Evento::Nenhum, s.atualizar(11.5f, true, 1.0f, -1.0f));
  TEST_ASSERT_EQUAL(Evento::Corte, s.atualizar(11.5f, true, 1.0f, -1.0f));
  TEST_ASSERT_FALSE(s.ligada());
}

void test_com_rede_e_carga_positiva_nao_corta() {
  ChaveSaida s;
  for (int k = 0; k < 100; k++) s.atualizar(11.0f, true, 1.0f, 0.5f);
  TEST_ASSERT_TRUE(s.ligada());
}

void test_modo_economia_so_cortada_e_sem_rede() {
  TEST_ASSERT_TRUE(modoEconomia(false, false));
  TEST_ASSERT_FALSE(modoEconomia(false, true));
  TEST_ASSERT_FALSE(modoEconomia(true, false));
  TEST_ASSERT_FALSE(modoEconomia(true, true));
}

void test_religa_so_com_rede_e_bateria_acima_de_12v8() {
  ChaveSaida s;
  s.restaurar(true);
  TEST_ASSERT_EQUAL(Evento::Nenhum, s.atualizar(13.5f, false, 1.0f));  // sem rede
  TEST_ASSERT_EQUAL(Evento::Nenhum, s.atualizar(12.7f, true, 1.0f));   // bateria baixa
  TEST_ASSERT_FALSE(s.ligada());
  TEST_ASSERT_EQUAL(Evento::Religamento, s.atualizar(12.8f, true, 1.0f));
  TEST_ASSERT_TRUE(s.ligada());
}

void test_detector_de_rede() {
  DetectorRede r;
  r.iniciar(true);
  TEST_ASSERT_EQUAL(Evento::Nenhum, r.atualizar(15.0f, 1.0f));
  TEST_ASSERT_EQUAL(Evento::Queda, r.atualizar(2.0f, 1.0f));  // queda sem espera
  TEST_ASSERT_FALSE(r.presente());
  TEST_ASSERT_EQUAL(Evento::Nenhum, r.atualizar(15.0f, 1.0f));
  TEST_ASSERT_EQUAL(Evento::Nenhum, r.atualizar(12.5f, 1.0f));  // oscilou: zera
  TEST_ASSERT_EQUAL(Evento::Nenhum, r.atualizar(15.0f, 1.0f));
  TEST_ASSERT_EQUAL(Evento::Volta, r.atualizar(15.0f, 1.0f));
  TEST_ASSERT_TRUE(r.presente());
}

void test_temperatura_libera_carga_entre_0_e_45() {
  ControleTemperatura t;
  TEST_ASSERT_TRUE(t.atualizar(25.0f));
  TEST_ASSERT_FALSE(t.atualizar(45.5f));
  TEST_ASSERT_FALSE(t.atualizar(44.0f));  // histerese: só volta abaixo de 43
  TEST_ASSERT_TRUE(t.atualizar(42.9f));
  TEST_ASSERT_FALSE(t.atualizar(-0.5f));
  TEST_ASSERT_FALSE(t.atualizar(1.0f));
  TEST_ASSERT_TRUE(t.atualizar(2.0f));
}

void test_temperatura_sensor_invalido_bloqueia_carga() {
  ControleTemperatura t;
  t.atualizar(25.0f);
  TEST_ASSERT_FALSE(t.atualizar(NAN));
  TEST_ASSERT_FALSE(t.sensorValido());
  TEST_ASSERT_FALSE(t.atualizar(150.0f));
}

void test_alerta_de_temperatura_acima_de_50() {
  ControleTemperatura t;
  t.atualizar(50.0f);
  TEST_ASSERT_FALSE(t.alertaQuente());
  t.atualizar(50.5f);
  TEST_ASSERT_TRUE(t.alertaQuente());
  t.atualizar(48.5f);
  TEST_ASSERT_TRUE(t.alertaQuente());
  t.atualizar(47.9f);
  TEST_ASSERT_FALSE(t.alertaQuente());
}

void test_ntc_25_graus() {
  // 10k com 20k para 3,3 V: 1100 mV a 25 °C
  TEST_ASSERT_FLOAT_WITHIN(0.05f, 25.0f, temperaturaNtc(1100.0f));
  TEST_ASSERT_TRUE(isnan(temperaturaNtc(2600.0f)));  // NTC aberto (ADC saturado)
  TEST_ASSERT_TRUE(isnan(temperaturaNtc(3300.0f)));
  TEST_ASSERT_TRUE(isnan(temperaturaNtc(0.0f)));     // em curto
  // -10 °C (~42 kOhm) ainda dentro da faixa do ADC
  TEST_ASSERT_FALSE(isnan(temperaturaNtc(3300.0f * 42.0f / 62.0f)));
}

// ------------------------------------------------------------ teste de autonomia
void test_teste_autonomia_recusa_sem_rede_ou_bateria_baixa() {
  TesteAutonomia t;
  TEST_ASSERT_EQUAL_STRING("sem_rede", t.iniciar(600, false, 13.3f, 95));
  TEST_ASSERT_EQUAL_STRING("bateria_insuficiente", t.iniciar(600, true, 13.1f, 60));
  TEST_ASSERT_EQUAL_STRING("duracao_invalida", t.iniciar(0, true, 13.3f, 95));
  TEST_ASSERT_FALSE(t.ativo());
}

void test_teste_autonomia_concluido() {
  TesteAutonomia t;
  TEST_ASSERT_EQUAL_STRING("", t.iniciar(600, true, 13.3f, 100));
  TEST_ASSERT_EQUAL_STRING("teste_em_andamento", t.iniciar(600, true, 13.3f, 100));
  bool fim = false;
  float pct = 100;
  for (int s = 0; s < 600 && !fim; s++) {
    pct -= 10.0f / 3600.0f / 38.4f * 100.0f;  // 10 W durante 1 s
    fim = t.atualizar(1.0f, 13.0f, -10.0f / 13.0f, pct, true, 10.0f);
  }
  TEST_ASSERT_TRUE(fim);
  const ResultadoTeste& r = t.resultado();
  TEST_ASSERT_TRUE(r.valido);
  TEST_ASSERT_EQUAL_STRING("concluido", r.motivo_fim);
  TEST_ASSERT_FLOAT_WITHIN(0.05f, 10.0f, r.potencia_media_w);
  TEST_ASSERT_FLOAT_WITHIN(0.01f, 10.0f * 600 / 3600.0f, r.wh_consumidos);
  // (100 % - 10 %) de 38,4 Wh a 10 W = ~207 min
  TEST_ASSERT_INT_WITHIN(3, 207, r.autonomia_projetada_min);
}

void test_teste_autonomia_para_na_queda_real_e_na_tensao_minima() {
  TesteAutonomia t;
  t.iniciar(3600, true, 13.3f, 100);
  t.atualizar(1.0f, 13.0f, -0.5f, 99, true, 10);
  TEST_ASSERT_TRUE(t.atualizar(1.0f, 13.0f, -0.5f, 99, false, 10));
  TEST_ASSERT_EQUAL_STRING("queda_real", t.resultado().motivo_fim);
  TEST_ASSERT_FALSE(t.resultado().valido);  // durou menos de 1 min

  TesteAutonomia t2;
  t2.iniciar(3600, true, 13.3f, 100);
  TEST_ASSERT_TRUE(t2.atualizar(1.0f, 12.4f, -1.0f, 90, true, 10));
  TEST_ASSERT_EQUAL_STRING("tensao_minima", t2.resultado().motivo_fim);

  TesteAutonomia t3;
  t3.iniciar(3600, true, 13.3f, 100);
  TEST_ASSERT_TRUE(t3.atualizar(1.0f, 13.0f, -1.0f, 50, true, 10));
  TEST_ASSERT_EQUAL_STRING("carga_minima", t3.resultado().motivo_fim);

  TesteAutonomia t4;
  t4.iniciar(3600, true, 13.3f, 100);
  t4.cancelar();
  TEST_ASSERT_FALSE(t4.ativo());
  TEST_ASSERT_EQUAL_STRING("cancelado", t4.resultado().motivo_fim);
}

void test_teste_autonomia_termina_se_medidor_falha() {
  TesteAutonomia t;
  t.iniciar(3600, true, 13.3f, 100);
  t.atualizar(1.0f, 13.0f, -1.0f, 99, true, 10);
  TEST_ASSERT_TRUE(t.ativo());
  TEST_ASSERT_TRUE(t.falhaMedidor());
  TEST_ASSERT_FALSE(t.ativo());
  TEST_ASSERT_EQUAL_STRING("medidor_falhou", t.resultado().motivo_fim);
  // sem teste ativo não muda nada
  TEST_ASSERT_TRUE(t.falhaMedidor());
  TEST_ASSERT_EQUAL_STRING("medidor_falhou", t.resultado().motivo_fim);
}

// ------------------------------------------------------------ publicação e alertas
void test_politica_de_publicacao() {
  PoliticaPublicacao p;
  TEST_ASSERT_TRUE(p.devePublicar(0, true, false));  // primeira
  p.publicado(1000);
  TEST_ASSERT_FALSE(p.devePublicar(60999, true, false));
  TEST_ASSERT_TRUE(p.devePublicar(61000, true, false));    // 1 min com rede
  TEST_ASSERT_FALSE(p.devePublicar(10999, false, false));
  TEST_ASSERT_TRUE(p.devePublicar(11000, false, false));   // 10 s na queda
  TEST_ASSERT_TRUE(p.devePublicar(1001, true, true));      // evento: na hora
  p.publicado(0xFFFFF000u);                                // virada do millis()
  TEST_ASSERT_FALSE(p.devePublicar(0x00001000u, false, false));  // 8,2 s
  TEST_ASSERT_TRUE(p.devePublicar(0x00001800u, false, false));   // 10,2 s
}

void test_alerta_bateria_baixa_com_histerese() {
  AvaliadorAlertas a;
  ControleTemperatura t;
  t.atualizar(25);
  TEST_ASSERT_FALSE(a.atualizar(50, t, true, 0, 38.4f));
  TEST_ASSERT_TRUE(a.atualizar(29, t, true, 0, 38.4f));
  TEST_ASSERT_TRUE(a.atual().bateria_baixa);
  TEST_ASSERT_FALSE(a.atualizar(33, t, true, 0, 38.4f));
  TEST_ASSERT_TRUE(a.atual().bateria_baixa);
  TEST_ASSERT_TRUE(a.atualizar(36, t, true, 0, 38.4f));
  TEST_ASSERT_FALSE(a.atual().bateria_baixa);
  TEST_ASSERT_TRUE(a.atualizar(36, t, true, 25.0f, 38.4f));  // 25 < 0,7 x 38,4
  TEST_ASSERT_TRUE(a.atual().trocar_celulas);
}

int main(int, char**) {
  UNITY_BEGIN();
  RUN_TEST(test_contador_descarga_integra_wh);
  RUN_TEST(test_contador_carga_aplica_eficiencia_e_limita);
  RUN_TEST(test_contador_nao_fica_negativo);
  RUN_TEST(test_recalibra_em_100_quando_carregador_termina);
  RUN_TEST(test_recalibra_em_100_com_tensao_do_carregador_a_14v2);
  RUN_TEST(test_nao_recalibra_com_corrente_alta_ou_carregador_desligado);
  RUN_TEST(test_interrupcao_reinicia_contagem_de_cheia);
  RUN_TEST(test_corte_mede_capacidade_real);
  RUN_TEST(test_corte_sem_calibracao_nao_mede_capacidade);
  RUN_TEST(test_fim_de_carga_nao_repete_ate_descarregar);
  RUN_TEST(test_recarga_parcial_invalida_medicao_de_capacidade);
  RUN_TEST(test_medicao_sobrevive_a_reinicio);
  RUN_TEST(test_percentual_por_tensao);
  RUN_TEST(test_media_potencia_janela_de_5_min);
  RUN_TEST(test_media_potencia_parcial);
  RUN_TEST(test_autonomia_minutos);
  RUN_TEST(test_corte_a_11v6_depois_de_confirmar);
  RUN_TEST(test_pico_de_carga_nao_corta);
  RUN_TEST(test_acima_do_corte_nao_corta);
  RUN_TEST(test_com_rede_nao_corta);
  RUN_TEST(test_com_rede_e_descarga_corta_a_11v6);
  RUN_TEST(test_com_rede_e_carga_positiva_nao_corta);
  RUN_TEST(test_modo_economia_so_cortada_e_sem_rede);
  RUN_TEST(test_religa_so_com_rede_e_bateria_acima_de_12v8);
  RUN_TEST(test_detector_de_rede);
  RUN_TEST(test_temperatura_libera_carga_entre_0_e_45);
  RUN_TEST(test_temperatura_sensor_invalido_bloqueia_carga);
  RUN_TEST(test_alerta_de_temperatura_acima_de_50);
  RUN_TEST(test_ntc_25_graus);
  RUN_TEST(test_teste_autonomia_recusa_sem_rede_ou_bateria_baixa);
  RUN_TEST(test_teste_autonomia_concluido);
  RUN_TEST(test_teste_autonomia_para_na_queda_real_e_na_tensao_minima);
  RUN_TEST(test_teste_autonomia_termina_se_medidor_falha);
  RUN_TEST(test_politica_de_publicacao);
  RUN_TEST(test_alerta_bateria_baixa_com_histerese);
  return UNITY_END();
}
