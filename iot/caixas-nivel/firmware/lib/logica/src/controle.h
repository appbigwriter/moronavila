// Logica pura das duas montagens: cima (B4) e baixo (B1, B2, B3).
// Nada aqui conhece Arduino, GPIO ou rede: entra estado filtrado, sai comando dos reles.
#pragma once
#include <stdint.h>

#include "bomba.h"
#include "niveis.h"

namespace cn {

constexpr int N_CAIXAS = 8;

// Alertas (bits). Os nomes saem em nomeAlerta().
enum Alerta : uint32_t {
  A_CAIXA_BAIXA = 1u << 0,        // alguma caixa de servico abaixo do sensor de 30%
  A_SENSOR_INCOERENTE = 1u << 1,  // par/trio de sensores impossivel (ex.: cheia sem 30%)
  A_R_MINIMO = 1u << 2,           // caixa R abaixo do sensor de 15%
  A_CISTERNA_A_BAIXA = 1u << 3,   // abaixo de 25%
  A_CISTERNA_B_BAIXA = 1u << 4,
  A_SENSOR_4_20_FALHA = 1u << 5,  // laco aberto ou em curto
  A_SEM_NOTICIA_CIMA = 1u << 6,   // placa de baixo sem notícia da de cima ha mais de 10 min
  A_FALHA_BOMBA = 1u << 7,        // nao partiu, seco ou sobrecorrente (ver estado da bomba)
  A_TEMPO_MAXIMO = 1u << 8,       // alguma bomba parou por tempo maximo
  A_TROCA_RESERVA = 1u << 9,      // B3 assumiu a funcao de B1 ou B2
  A_RESERVA_INDISPONIVEL = 1u << 10,  // bomba falhou e a B3 nao pode (ou nao deve) assumir
  A_MEDIDOR_SEM_COMUNICACAO = 1u << 11,  // PZEM-016 sem resposta
  A_PRESSOSTATO = 1u << 12,       // pressostato da B4 atuou
  A_BOIA_MINIMA = 1u << 13,       // boia de nivel minimo da origem atuou
};
constexpr int N_ALERTAS = 14;
const char* nomeAlerta(int bit);

// ---------------------------------------------------------------------------
// Cima: 8 caixas de servico (30% e 90%), caixa R (15/60/95), B4
// ---------------------------------------------------------------------------
struct EntradasCima {
  bool valido = false;                 // filtros ja estabilizados depois do boot
  bool caixa_usada[N_CAIXAS] = {};
  bool agua30[N_CAIXAS] = {};
  bool agua90[N_CAIXAS] = {};
  bool r15 = false, r60 = false, r95 = false;
  bool boia_r_mapeada = false, boia_r_tem_agua = true;
  bool pressostato_mapeado = false, pressao_alta = false;
  bool corrente_valida = false;
  float corrente_b4 = 0;
};

struct ConfigCima {
  uint32_t espera_baixa_ms = 15UL * 60 * 1000;  // caixa baixa por mais de 15 min (a rua nao repos)
  ConfigBomba b4;
  ConfigCima() { b4.tempo_max_ms = 30UL * 60 * 1000; }
};

class ControleCima {
 public:
  void configurar(const ConfigCima& c) {
    _cfg = c;
    b4.configurar(c.b4);
  }
  void iniciar(uint32_t agora) { b4.iniciar(agora); }
  Saida passo(const EntradasCima& e, uint32_t agora);

  Faixa faixa(int i) const { return _faixa[i]; }
  NivelR nivelR() const { return _r; }
  uint32_t alertas() const { return _alertas; }

  Bomba b4;

 private:
  ConfigCima _cfg;
  Faixa _faixa[N_CAIXAS] = {};
  bool _em_baixa[N_CAIXAS] = {};
  uint32_t _baixa_desde[N_CAIXAS] = {};
  NivelR _r = NivelR::Desconhecido;
  uint32_t _alertas = 0;
};

// ---------------------------------------------------------------------------
// Baixo: cisternas A e B (4-20 mA), B1, B2, B3; nivel da R vem pelo radio
// ---------------------------------------------------------------------------
// Para quais funcoes a B3 pode assumir (depende da hidraulica; a definir no local)
enum class Reserva : uint8_t { Nenhuma, SoB1, SoB2, Ambas };
enum class FuncaoB3 : uint8_t { Parada, ComoB1, ComoB2 };

struct InfoCima {
  bool recebida = false;
  uint32_t recebido_em = 0;
  NivelR r = NivelR::Desconhecido;
};

struct EntradasBaixo {
  bool valido = false;
  LeituraNivel cist_a, cist_b;
  bool boia_a_mapeada = false, boia_a_tem_agua = true;
  bool boia_b_mapeada = false, boia_b_tem_agua = true;
  bool pressostato_b1_mapeado = false, pressao_b1_alta = false;  // linha da B1 fechada
  bool corrente_valida[3] = {};
  float corrente[3] = {};
  InfoCima cima;
};

struct ConfigBaixo {
  ConfigBomba b1, b2, b3;
  uint32_t noticia_max_ms = 10UL * 60 * 1000;
  Reserva reserva = Reserva::Nenhuma;   // padrao: troca manual, a placa so avisa
  bool exclusivas = true;               // B1, B2, B3 nunca ligadas juntas (circuito, a confirmar)
  uint32_t escalonamento_ms = 10000;    // entre duas partidas quaisquer
  float b1_liga_b_acima = 15, b1_para_b = 10;
  float b2_liga_b_abaixo = 50, b2_para_b = 95, b2_liga_a_acima = 15, b2_para_a = 10;
  float alerta_cisterna = 25;
  ConfigBaixo() {
    b1.tempo_max_ms = 20UL * 60 * 1000;
    b2.tempo_max_ms = 180UL * 60 * 1000;  // a definir: vazao real da B2
    b3.tempo_max_ms = 20UL * 60 * 1000;
  }
};

class ControleBaixo {
 public:
  void configurar(const ConfigBaixo& c);
  void iniciar(uint32_t agora);
  // saida[0..2] = B1, B2, B3
  void passo(const EntradasBaixo& e, uint32_t agora, Saida saida[3]);

  bool noticiaRecente() const { return _noticia; }
  FuncaoB3 funcaoB3() const { return _funcao_b3; }
  uint32_t alertas() const { return _alertas; }

  Bomba b[3];

 private:
  Condicoes condB1(const EntradasBaixo& e) const;
  Condicoes condB2(const EntradasBaixo& e) const;

  ConfigBaixo _cfg;
  bool _noticia = false;
  FuncaoB3 _funcao_b3 = FuncaoB3::Parada;
  uint32_t _ultima_partida = 0;
  bool _houve_partida = false;
  uint32_t _alertas = 0;
};

}  // namespace cn
