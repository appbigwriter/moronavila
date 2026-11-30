// Testes da lógica pura do medidor de energia: pio test -e native
#include <string.h>
#include <unity.h>

#include <acumulado.h>
#include <fila.h>
#include <hora.h>
#include <mapa.h>
#include <modbus_pzem.h>

void setUp() {}
void tearDown() {}

// ------------------------------------------------------------------ Modbus / PZEM

// Exemplo do manual do PZEM-004T v3: leitura do escravo 0x01 = 01 04 00 00 00 0A 70 0D
void test_pedido_leitura_crc_do_manual() {
  uint8_t buf[8];
  TEST_ASSERT_EQUAL(8, pzem::montarLeitura(0x01, buf));
  const uint8_t esperado[8] = {0x01, 0x04, 0x00, 0x00, 0x00, 0x0A, 0x70, 0x0D};
  TEST_ASSERT_EQUAL_HEX8_ARRAY(esperado, buf, 8);
}

void test_pedido_endereco_invalido() {
  uint8_t buf[8];
  TEST_ASSERT_EQUAL(0, pzem::montarLeitura(0, buf));
  TEST_ASSERT_EQUAL(0, pzem::montarLeitura(0xF8, buf));
}

// Monta uma resposta com os registros dados e CRC certo.
static size_t resposta(uint8_t end, const uint16_t regs[10], uint8_t* buf) {
  buf[0] = end;
  buf[1] = 0x04;
  buf[2] = 20;
  for (int i = 0; i < 10; i++) {
    buf[3 + 2 * i] = static_cast<uint8_t>(regs[i] >> 8);
    buf[4 + 2 * i] = static_cast<uint8_t>(regs[i] & 0xFF);
  }
  uint16_t c = pzem::crc16(buf, 23);
  buf[23] = static_cast<uint8_t>(c & 0xFF);
  buf[24] = static_cast<uint8_t>(c >> 8);
  return 25;
}

void test_conversao_registros() {
  // 127,4 V; 45,123 A (0x0000B043); 5732,1 W (57321 = 0xDFE9); 1.234.567 Wh (0x0012D687);
  // 60,0 Hz; FP 0,98; sem alarme
  const uint16_t regs[10] = {1274, 0xB043, 0x0000, 0xDFE9, 0x0000, 0xD687, 0x0012, 600, 98, 0x0000};
  uint8_t buf[25];
  size_t n = resposta(3, regs, buf);
  pzem::Leitura l{};
  TEST_ASSERT_EQUAL(pzem::Erro::OK, pzem::interpretarLeitura(buf, n, 3, l));
  TEST_ASSERT_FLOAT_WITHIN(0.01f, 127.4f, l.tensao);
  TEST_ASSERT_FLOAT_WITHIN(0.0005f, 45.123f, l.corrente);
  TEST_ASSERT_FLOAT_WITHIN(0.05f, 5732.1f, l.potencia);
  TEST_ASSERT_EQUAL_UINT32(1234567u, l.energiaWh);
  TEST_ASSERT_FLOAT_WITHIN(0.01f, 60.0f, l.frequencia);
  TEST_ASSERT_FLOAT_WITHIN(0.001f, 0.98f, l.fatorPotencia);
  TEST_ASSERT_FALSE(l.alarme);
}

void test_conversao_palavra_alta_corrente_e_alarme() {
  // corrente 0x0001_0000 mA = 65,536 A; alarme 0xFFFF
  const uint16_t regs[10] = {2201, 0x0000, 0x0001, 0, 0, 0, 0, 500, 100, 0xFFFF};
  uint8_t buf[25];
  resposta(1, regs, buf);
  pzem::Leitura l{};
  TEST_ASSERT_EQUAL(pzem::Erro::OK, pzem::interpretarLeitura(buf, 25, 1, l));
  TEST_ASSERT_FLOAT_WITHIN(0.0005f, 65.536f, l.corrente);
  TEST_ASSERT_TRUE(l.alarme);
}

void test_resposta_com_erros() {
  const uint16_t regs[10] = {1270, 0, 0, 0, 0, 10, 0, 600, 100, 0};
  uint8_t buf[25];
  resposta(2, regs, buf);
  pzem::Leitura l{};
  TEST_ASSERT_EQUAL(pzem::Erro::CURTA, pzem::interpretarLeitura(buf, 0, 2, l));
  TEST_ASSERT_EQUAL(pzem::Erro::CURTA, pzem::interpretarLeitura(buf, 24, 2, l));
  TEST_ASSERT_EQUAL(pzem::Erro::ENDERECO, pzem::interpretarLeitura(buf, 25, 5, l));
  buf[10] ^= 0x01;  // corrompe um byte
  TEST_ASSERT_EQUAL(pzem::Erro::CRC, pzem::interpretarLeitura(buf, 25, 2, l));

  // exceção Modbus: 02 84 02 + CRC
  uint8_t exc[5] = {0x02, 0x84, 0x02, 0, 0};
  uint16_t c = pzem::crc16(exc, 3);
  exc[3] = static_cast<uint8_t>(c & 0xFF);
  exc[4] = static_cast<uint8_t>(c >> 8);
  TEST_ASSERT_EQUAL(pzem::Erro::EXCECAO, pzem::interpretarLeitura(exc, 5, 2, l));
}

void test_troca_endereco_e_eco() {
  uint8_t pedido[8];
  TEST_ASSERT_EQUAL(8, pzem::montarTrocaEndereco(7, pedido));
  TEST_ASSERT_EQUAL_HEX8(0xF8, pedido[0]);
  TEST_ASSERT_EQUAL_HEX8(0x06, pedido[1]);
  TEST_ASSERT_EQUAL_HEX8(0x02, pedido[3]);
  TEST_ASSERT_EQUAL_HEX8(0x07, pedido[5]);
  TEST_ASSERT_EQUAL(pzem::Erro::OK, pzem::conferirEco(pedido, pedido, 8));
  uint8_t ruim[8];
  memcpy(ruim, pedido, 8);
  ruim[7] ^= 0xFF;
  TEST_ASSERT_EQUAL(pzem::Erro::CRC, pzem::conferirEco(pedido, ruim, 8));
  TEST_ASSERT_EQUAL(0, pzem::montarTrocaEndereco(0, pedido));
  TEST_ASSERT_EQUAL(0, pzem::montarTrocaEndereco(248, pedido));
}

// ------------------------------------------------------------------ acumulado

void test_primeira_leitura_so_marca_base() {
  acumulado::Canal c;
  TEST_ASSERT_EQUAL(acumulado::Evento::PRIMEIRA_LEITURA, acumulado::atualizar(c, 500000, 10));
  TEST_ASSERT_EQUAL_INT64(0, c.totalWh);
  TEST_ASSERT_EQUAL_UINT32(500000, c.ultimoBrutoWh);
}

void test_acumulado_soma_diferencas() {
  acumulado::Canal c;
  acumulado::atualizar(c, 1000, 10);
  TEST_ASSERT_EQUAL(acumulado::Evento::NORMAL, acumulado::atualizar(c, 1012, 10));
  TEST_ASSERT_EQUAL(acumulado::Evento::NORMAL, acumulado::atualizar(c, 1012, 10));
  TEST_ASSERT_EQUAL(acumulado::Evento::NORMAL, acumulado::atualizar(c, 1030, 10));
  TEST_ASSERT_EQUAL_INT64(30, c.totalWh);
  TEST_ASSERT_DOUBLE_WITHIN(1e-9, 0.030, acumulado::kWh(c));
}

void test_chuveiro_45A_em_10s_e_plausivel() {
  // 127 V x 45 A = 5715 W -> 15,9 Wh em 10 s
  acumulado::Canal c;
  acumulado::atualizar(c, 0, 10);
  TEST_ASSERT_EQUAL(acumulado::Evento::NORMAL, acumulado::atualizar(c, 16, 10));
  TEST_ASSERT_EQUAL_INT64(16, c.totalWh);
}

void test_reset_do_contador_soma_o_novo_valor() {
  acumulado::Canal c;
  acumulado::atualizar(c, 900000, 10);
  acumulado::atualizar(c, 900050, 10);  // +50
  // PZEM zerado (reset de energia) e já contou 3 Wh desde então
  TEST_ASSERT_EQUAL(acumulado::Evento::CONTADOR_ZEROU, acumulado::atualizar(c, 3, 10));
  TEST_ASSERT_EQUAL_INT64(53, c.totalWh);
  TEST_ASSERT_EQUAL(acumulado::Evento::NORMAL, acumulado::atualizar(c, 10, 10));
  TEST_ASSERT_EQUAL_INT64(60, c.totalWh);
}

void test_total_nunca_diminui_com_pzem_trocado() {
  acumulado::Canal c;
  acumulado::atualizar(c, 5000, 10);
  acumulado::atualizar(c, 5100, 10);
  // PZEM trocado por um usado com contador menor, mas alto demais para 10 s
  TEST_ASSERT_EQUAL(acumulado::Evento::SALTO_DESCARTADO, acumulado::atualizar(c, 4000, 10));
  TEST_ASSERT_EQUAL_INT64(100, c.totalWh);
  // a partir daí, conta normalmente sobre a nova base
  TEST_ASSERT_EQUAL(acumulado::Evento::NORMAL, acumulado::atualizar(c, 4005, 10));
  TEST_ASSERT_EQUAL_INT64(105, c.totalWh);
}

void test_salto_para_cima_impossivel_e_descartado() {
  acumulado::Canal c;
  acumulado::atualizar(c, 100, 10);
  // +10 kWh em 10 s: impossível (máximo ~72 Wh)
  TEST_ASSERT_EQUAL(acumulado::Evento::SALTO_DESCARTADO, acumulado::atualizar(c, 10100, 10));
  TEST_ASSERT_EQUAL_INT64(0, c.totalWh);
  TEST_ASSERT_EQUAL_UINT32(10100, c.ultimoBrutoWh);
}

void test_placa_desligada_por_horas_conta_o_que_o_pzem_mediu() {
  acumulado::Canal c;
  acumulado::atualizar(c, 1000, 10);
  // 6 h desligada (o PZEM continuou medindo): 6 h x 2 kW = 12 kWh
  TEST_ASSERT_EQUAL(acumulado::Evento::NORMAL, acumulado::atualizar(c, 13000, 6 * 3600));
  TEST_ASSERT_EQUAL_INT64(12000, c.totalWh);
  // sem hora certa: aceita até 7 dias de potência máxima
  TEST_ASSERT_EQUAL(acumulado::Evento::NORMAL, acumulado::atualizar(c, 113000, acumulado::SEM_TEMPO));
  TEST_ASSERT_EQUAL_INT64(112000, c.totalWh);
}

void test_limite_plausivel() {
  TEST_ASSERT_EQUAL_UINT32(2, acumulado::limitePlausivelWh(0));
  TEST_ASSERT_EQUAL_UINT32(26002, acumulado::limitePlausivelWh(3600));
  TEST_ASSERT_EQUAL_UINT32(acumulado::limitePlausivelWh(acumulado::TEMPO_MAX_S),
                           acumulado::limitePlausivelWh(acumulado::SEM_TEMPO));
}

void test_nova_base_mantem_total() {
  acumulado::Canal c;
  acumulado::atualizar(c, 10, 10);
  acumulado::atualizar(c, 20, 10);
  acumulado::novaBase(c);
  TEST_ASSERT_EQUAL(acumulado::Evento::PRIMEIRA_LEITURA, acumulado::atualizar(c, 777777, 10));
  TEST_ASSERT_EQUAL_INT64(10, c.totalWh);
}

// ------------------------------------------------------------------ fila

class Memoria : public fila::Armazenamento {
 public:
  bool temCab = false;
  fila::Cabecalho cab{};
  fila::Registro regs[16]{};
  bool lerCabecalho(fila::Cabecalho& c) override {
    if (!temCab) return false;
    c = cab;
    return true;
  }
  bool gravarCabecalho(const fila::Cabecalho& c) override {
    cab = c;
    temCab = true;
    return true;
  }
  bool lerRegistro(uint32_t p, fila::Registro& r) override {
    r = regs[p];
    return true;
  }
  bool gravarRegistro(uint32_t p, const fila::Registro& r) override {
    regs[p] = r;
    return true;
  }
};

static fila::Registro reg(uint32_t ts) {
  fila::Registro r{};
  r.ts = ts;
  r.ativos = 1;
  r.wh[0] = ts * 10;
  return r;
}

void test_fila_ordem_e_remocao() {
  Memoria m;
  fila::Fila f(m, 4);
  TEST_ASSERT_TRUE(f.iniciar());
  TEST_ASSERT_TRUE(f.vazia());
  f.inserir(reg(1));
  f.inserir(reg(2));
  fila::Registro r{};
  TEST_ASSERT_TRUE(f.frente(r));
  TEST_ASSERT_EQUAL_UINT32(1, r.ts);
  TEST_ASSERT_TRUE(f.remover());
  TEST_ASSERT_TRUE(f.frente(r));
  TEST_ASSERT_EQUAL_UINT32(2, r.ts);
  TEST_ASSERT_TRUE(f.remover());
  TEST_ASSERT_FALSE(f.remover());
  TEST_ASSERT_FALSE(f.frente(r));
}

void test_fila_cheia_descarta_o_mais_antigo() {
  Memoria m;
  fila::Fila f(m, 3);
  f.iniciar();
  for (uint32_t i = 1; i <= 5; i++) f.inserir(reg(i));
  TEST_ASSERT_EQUAL_UINT32(3, f.tamanho());
  TEST_ASSERT_EQUAL_UINT32(2, f.descartados());
  fila::Registro r{};
  for (uint32_t esperado = 3; esperado <= 5; esperado++) {
    TEST_ASSERT_TRUE(f.frente(r));
    TEST_ASSERT_EQUAL_UINT32(esperado, r.ts);
    TEST_ASSERT_EQUAL_INT64(esperado * 10, r.wh[0]);
    f.remover();
  }
  TEST_ASSERT_TRUE(f.vazia());
}

void test_fila_sobrevive_a_reinicio() {
  Memoria m;
  {
    fila::Fila f(m, 4);
    f.iniciar();
    f.inserir(reg(7));
    f.inserir(reg(8));
    f.remover();
    f.inserir(reg(9));
  }
  fila::Fila depois(m, 4);
  TEST_ASSERT_TRUE(depois.iniciar());
  TEST_ASSERT_EQUAL_UINT32(2, depois.tamanho());
  fila::Registro r{};
  depois.frente(r);
  TEST_ASSERT_EQUAL_UINT32(8, r.ts);
  // capacidade diferente (firmware novo): recomeça vazia
  fila::Fila outra(m, 3);
  outra.iniciar();
  TEST_ASSERT_TRUE(outra.vazia());
}

void test_capacidade_7_dias() { TEST_ASSERT_EQUAL_UINT32(2016, fila::CAPACIDADE_7_DIAS); }

// ------------------------------------------------------------------ hora e mapa

void test_hora_brasilia() {
  char buf[32];
  // 2026-12-01T00:05:00Z = 2026-11-30T21:05:00-03:00
  TEST_ASSERT_TRUE(hora::formatarBrasilia(1796083500u, buf, sizeof(buf)));
  TEST_ASSERT_EQUAL_STRING("2026-11-30T21:05:00-03:00", buf);
  // virada de ano em Brasília: 2027-01-01T02:59:59Z = 2026-12-31T23:59:59-03:00
  TEST_ASSERT_TRUE(hora::formatarBrasilia(1798772399u, buf, sizeof(buf)));
  TEST_ASSERT_EQUAL_STRING("2026-12-31T23:59:59-03:00", buf);
  TEST_ASSERT_FALSE(hora::formatarBrasilia(1000, buf, sizeof(buf)));
}

void test_mapa_texto() {
  uint8_t m[8];
  TEST_ASSERT_TRUE(mapa::ler("1,2,3", m));
  TEST_ASSERT_EQUAL_UINT8(1, m[0]);
  TEST_ASSERT_EQUAL_UINT8(3, m[2]);
  TEST_ASSERT_EQUAL_UINT8(0, m[3]);
  TEST_ASSERT_EQUAL_HEX8(0x07, mapa::ativos(m));
  char buf[40];
  mapa::escrever(m, buf, sizeof(buf));
  TEST_ASSERT_EQUAL_STRING("1,2,3", buf);

  TEST_ASSERT_TRUE(mapa::ler("0, 5", m));
  TEST_ASSERT_EQUAL_HEX8(0x02, mapa::ativos(m));
  TEST_ASSERT_TRUE(mapa::ler("", m));
  TEST_ASSERT_EQUAL_HEX8(0x00, mapa::ativos(m));

  uint8_t antes[8] = {9, 0, 0, 0, 0, 0, 0, 0};
  memcpy(m, antes, 8);
  TEST_ASSERT_FALSE(mapa::ler("1,1", m));               // endereço repetido
  TEST_ASSERT_FALSE(mapa::ler("248", m));               // fora da faixa
  TEST_ASSERT_FALSE(mapa::ler("1,2,3,4,5,6,7,8,9", m));  // 9 canais
  TEST_ASSERT_FALSE(mapa::ler("1;2", m));               // lixo
  TEST_ASSERT_EQUAL_UINT8_ARRAY(antes, m, 8);           // falha não mexe no mapa
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_pedido_leitura_crc_do_manual);
  RUN_TEST(test_pedido_endereco_invalido);
  RUN_TEST(test_conversao_registros);
  RUN_TEST(test_conversao_palavra_alta_corrente_e_alarme);
  RUN_TEST(test_resposta_com_erros);
  RUN_TEST(test_troca_endereco_e_eco);
  RUN_TEST(test_primeira_leitura_so_marca_base);
  RUN_TEST(test_acumulado_soma_diferencas);
  RUN_TEST(test_chuveiro_45A_em_10s_e_plausivel);
  RUN_TEST(test_reset_do_contador_soma_o_novo_valor);
  RUN_TEST(test_total_nunca_diminui_com_pzem_trocado);
  RUN_TEST(test_salto_para_cima_impossivel_e_descartado);
  RUN_TEST(test_placa_desligada_por_horas_conta_o_que_o_pzem_mediu);
  RUN_TEST(test_limite_plausivel);
  RUN_TEST(test_nova_base_mantem_total);
  RUN_TEST(test_fila_ordem_e_remocao);
  RUN_TEST(test_fila_cheia_descarta_o_mais_antigo);
  RUN_TEST(test_fila_sobrevive_a_reinicio);
  RUN_TEST(test_capacidade_7_dias);
  RUN_TEST(test_hora_brasilia);
  RUN_TEST(test_mapa_texto);
  return UNITY_END();
}
