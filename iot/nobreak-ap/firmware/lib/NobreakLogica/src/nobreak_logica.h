// Lógica pura do mini nobreak: sem Arduino, sem hardware.
// Compila no ESP32 e no PC (testes `pio test -e native`).
//
// Convenção de sinal: corrente da bateria > 0 = carregando, < 0 = descarregando
// (mesmo sinal do JSON de telemetria).
#pragma once

#include <stddef.h>
#include <stdint.h>

#include "nobreak_calibracao.h"

namespace nobreak {

// ------------------------------------------------------------ parâmetros
struct ParamsBateria {
  float capacidade_wh = NOBREAK_CAL_CAPACIDADE_WH;    // 4S2P LiFePO4: 12,8 V x 3 Ah
  float reserva_frac = NOBREAK_CAL_RESERVA_FRAC;     // energia que sobra no corte a 11,6 V
  float eficiencia_carga = 0.96f; // Wh que entram no pacote x eficiência
  float v_cheia = NOBREAK_CAL_V_CHEIA;          // BQ24650 regula em 14,22 V (pior caso baixo ~14,1 V)
  float i_fim_carga_a = NOBREAK_CAL_I_FIM_CARGA_A;    // C/10: o BQ24650 termina abaixo disso
  float t_fim_carga_s = NOBREAK_CAL_T_FIM_CARGA_S;    // condição de cheia mantida por esse tempo
};

struct LimitesSaida {
  float v_corte = NOBREAK_CAL_V_CORTE;      // corta a saída (antes do BMS)
  float v_religa = NOBREAK_CAL_V_RELIGA;     // religa só com rede presente e bateria acima disso
  float t_confirma_s = NOBREAK_CAL_T_CONFIRMA_S;  // tensão abaixo do corte por esse tempo (ignora picos)
};

struct LimitesRede {
  float v_presente = NOBREAK_CAL_V_PRESENTE;   // VIN acima disso por t_volta_s = rede voltou
  float v_ausente = NOBREAK_CAL_V_AUSENTE;    // VIN abaixo disso = queda (sem espera)
  float t_volta_s = NOBREAK_CAL_T_VOLTA_S;
};

struct LimitesTemperatura {
  float t_min_carga = NOBREAK_CAL_T_MIN_CARGA;
  float t_max_carga = NOBREAK_CAL_T_MAX_CARGA;
  float histerese = 2.0f;
  float t_alerta = NOBREAK_CAL_T_ALERTA;
  float t_sensor_min = -30.0f;  // fora disso = NTC aberto/em curto
  float t_sensor_max = 100.0f;
};

// ------------------------------------------------------------ contador de carga
// Integra a energia que entra e sai do pacote (Wh) a partir de V x I do INA226.
// Recalibra em 100% quando o carregador termina (tensão alta, corrente < C/10)
// e em `reserva_frac` quando a saída é cortada a 11,6 V. Entre os dois pontos,
// mede a capacidade real do pacote.
class ContadorCarga {
 public:
  explicit ContadorCarga(const ParamsBateria& p = ParamsBateria());

  // wh_desde_cheio < 0: medição da capacidade em curso é descartada.
  void iniciar(float energia_wh, bool calibrado, float wh_desde_cheio = -1.0f, float cap_medida_wh = 0.0f);
  // Estimativa grosseira pela tensão em repouso (curva LiFePO4 é plana:
  // só serve até a primeira carga completa).
  void iniciarPorTensao(float v_repouso);
  // Bateria trocada: apaga energia, calibração, capacidade medida e os totais.
  // Com tensão válida (> 0) estima a carga pela tensão; sem ela, começa em 0.
  void zerar(float v_repouso = 0.0f);

  // Retorna true no ciclo em que recalibrou em 100%.
  bool atualizar(float v, float i, float dt_s, bool carregador_ativo);
  void recalibrarCheio();
  // Chamar quando a saída é cortada a 11,6 V. Se o contador estava calibrado
  // (passou por 100%), mede a capacidade real.
  void registrarCorte();

  float energiaWh() const { return _energia; }
  float percentual() const;
  bool calibrado() const { return _calibrado; }
  float capacidadeMedidaWh() const { return _cap_medida; }  // 0 = ainda não medida
  // Wh entregues desde o último 100 %; < 0 se a medição foi invalidada
  // (houve carga parcial no meio ou reinício sem esse valor).
  float whDesdeCheio() const { return _medindo ? _wh_out_desde_cheio : -1.0f; }
  float whCarregados() const { return _wh_in; }
  float whDescarregados() const { return _wh_out; }
  const ParamsBateria& params() const { return _p; }

  static float percentualPorTensao(float v_repouso);

 private:
  ParamsBateria _p;
  float _energia = 0;
  bool _calibrado = false;
  float _t_cheia = 0;
  bool _cheio_travado = false;  // já recalibrou; só rearma depois de uma descarga
  bool _medindo = false;        // descarga desde 100 % sem recarga no meio
  float _wh_out_desde_cheio = 0;
  float _wh_in_desde_cheio = 0;
  float _cap_medida = 0;
  float _wh_in = 0;
  float _wh_out = 0;
};

// ------------------------------------------------------------ autonomia
// Média móvel da potência de descarga dos últimos 5 min (amostras de 1 s,
// agrupadas em 30 blocos de 10 s para não gastar memória).
class MediaPotencia {
 public:
  static const size_t kBlocos = 30;
  static const size_t kAmostrasPorBloco = 10;

  void adicionar(float potencia_w);
  void limpar();
  float media() const;          // 0 se vazia
  size_t amostras() const;

 private:
  float _blocos[kBlocos] = {0};
  size_t _n_blocos = 0;
  size_t _prox = 0;
  float _soma_atual = 0;
  size_t _n_atual = 0;
};

// Minutos até o corte (energia acima da reserva ÷ potência média).
// Retorna -1 quando a potência é pequena demais para estimar.
int autonomiaMinutos(float energia_wh, float reserva_wh, float potencia_w);

// ------------------------------------------------------------ regras
enum class Evento : uint8_t {
  Nenhum = 0,
  Queda,        // rede caiu
  Volta,        // rede voltou
  Corte,        // saída cortada a 11,6 V
  Religamento,  // saída religada
};

const char* nomeEvento(Evento e);

class DetectorRede {
 public:
  explicit DetectorRede(const LimitesRede& l = LimitesRede()) : _l(l) {}
  void iniciar(bool presente) { _presente = presente; _t = 0; }
  Evento atualizar(float vin, float dt_s);
  bool presente() const { return _presente; }

 private:
  LimitesRede _l;
  bool _presente = true;
  float _t = 0;
};

class ChaveSaida {
 public:
  explicit ChaveSaida(const LimitesSaida& l = LimitesSaida()) : _l(l) {}
  void restaurar(bool cortada) { _cortada = cortada; _t = 0; }
  // Corta a vbat <= v_corte quando a bateria alimenta a carga: sem rede, ou com
  // rede mas corrente de descarga (ibat < 0), caso do buck queimado ou do teste
  // de autonomia. ibat = 0 (padrao) significa "sem descarga conhecida".
  Evento atualizar(float vbat, bool rede, float dt_s, float ibat = 0.0f);
  bool ligada() const { return !_cortada; }

 private:
  LimitesSaida _l;
  bool _cortada = false;
  float _t = 0;
};

// Depois do corte e sem rede o ESP32 só precisa gerar o PWM do corte e medir:
// Wi-Fi e MQTT desligados para não gastar a reserva do pacote. (Deep sleep não
// serve: o PWM para e o hardware religa a saída; ver docs/pendencias.md.)
inline bool modoEconomia(bool saida_ligada, bool rede) { return !saida_ligada && !rede; }

// Carga permitida só entre 0 e 45 °C, com histerese. NTC fora da faixa
// plausível (aberto ou em curto) também bloqueia a carga.
class ControleTemperatura {
 public:
  explicit ControleTemperatura(const LimitesTemperatura& l = LimitesTemperatura()) : _l(l) {}
  bool atualizar(float t_c);
  bool cargaPermitida() const { return _permitida; }
  bool alertaQuente() const { return _quente; }
  bool sensorValido() const { return _valido; }

 private:
  LimitesTemperatura _l;
  bool _permitida = false;
  bool _quente = false;
  bool _valido = false;
};

// ------------------------------------------------------------ teste de autonomia
// Teste sob demanda: desliga o buck (U2) e o carregador por N minutos e mede a
// descarga, sem esperar uma queda real. Só começa com rede presente e bateria
// carregada; para sozinho se a bateria baixar demais ou se a rede cair de verdade.
struct ResultadoTeste {
  bool valido = false;
  const char* motivo_fim = "";
  float duracao_s = 0;
  float wh_consumidos = 0;
  float potencia_media_w = 0;
  float v_inicial = 0;
  float v_final = 0;
  float pct_inicial = 0;
  float pct_final = 0;
  int autonomia_projetada_min = -1;  // a partir do pct inicial
};

class TesteAutonomia {
 public:
  struct Limites {
    float pct_minimo_inicio = 80.0f;
    float pct_minimo = 50.0f;     // para antes disso: guarda energia para uma queda real
    float v_minimo = 12.4f;
    uint32_t duracao_max_s = 4UL * 3600UL;
  };

  TesteAutonomia() {}
  explicit TesteAutonomia(const Limites& l) : _l(l) {}

  // Retorna "" se começou, ou o motivo da recusa.
  const char* iniciar(uint32_t duracao_s, bool rede, float vbat, float pct);
  void cancelar() { if (_ativo) terminar("cancelado"); }
  // Medidor (INA226) sem resposta: sem medição não há como proteger a bateria,
  // então o teste termina e o buck volta a alimentar a carga.
  bool falhaMedidor() { if (_ativo) terminar("medidor_falhou"); return !_ativo; }
  // Chamar a cada amostra enquanto ativo. Retorna true no ciclo em que terminou.
  bool atualizar(float dt_s, float vbat, float i, float pct, bool rede, float reserva_pct);

  bool ativo() const { return _ativo; }
  float decorrido() const { return _t; }
  uint32_t duracao() const { return _duracao; }
  const ResultadoTeste& resultado() const { return _res; }

 private:
  void terminar(const char* motivo);

  Limites _l;
  bool _ativo = false;
  uint32_t _duracao = 0;
  float _t = 0;
  float _wh = 0;
  float _v_ultima = 0;
  float _pct_ultimo = 0;
  float _reserva_pct = 10.0f;
  ResultadoTeste _res;
};

// ------------------------------------------------------------ publicação
// 1 min com rede, 10 s na queda, imediata em cada evento.
class PoliticaPublicacao {
 public:
  uint32_t intervalo_rede_ms = 60000;
  uint32_t intervalo_queda_ms = 10000;

  bool devePublicar(uint32_t agora_ms, bool rede, bool ha_evento) const;
  void publicado(uint32_t agora_ms) { _ultima = agora_ms; _primeira = false; }

 private:
  uint32_t _ultima = 0;
  bool _primeira = true;
};

// ------------------------------------------------------------ alertas
// Flags com histerese; `mudou` indica que alguma flag mudou no último ciclo.
struct Alertas {
  bool bateria_baixa = false;     // < 30 %
  bool temperatura_alta = false;  // > 50 °C
  bool saida_cortada = false;
  bool trocar_celulas = false;    // capacidade medida < 70 % da nominal
  bool sensor_temp = false;       // NTC aberto/em curto
};

class AvaliadorAlertas {
 public:
  bool atualizar(float pct, const ControleTemperatura& temp, bool saida_ligada,
                 float cap_medida_wh, float cap_nominal_wh);
  const Alertas& atual() const { return _a; }

 private:
  Alertas _a;
};

// ------------------------------------------------------------ histórico em memória
// Anel de 24 h com 1 ponto por minuto, 4 bytes por ponto (5,6 KB). A página local
// lê do mais antigo ao mais novo. Não sobrevive a reinício.
struct PontoHistorico {
  uint16_t v_cv;   // tensão da bateria em 10 mV; kVInvalida se o INA226 não respondeu
  uint8_t pct;     // 0 a 100
  uint8_t rede;    // 1 = rede presente
};

class HistoricoCircular {
 public:
  static const size_t kCapacidade = 1440;
  static const uint16_t kVInvalida = 0xFFFF;

  // vbat NAN ou fora de 0 a 20 V vira inválida; pct é limitado a 0 a 100.
  void adicionar(float vbat, float pct, bool rede);
  size_t tamanho() const { return _n; }
  // k = 0 é o ponto mais antigo guardado; k >= tamanho() devolve zeros.
  PontoHistorico ponto(size_t k) const;

 private:
  PontoHistorico _p[kCapacidade] = {};
  size_t _n = 0;
  size_t _prox = 0;
};

// Temperatura de um NTC 10k (B 3435) para GND, com resistor fixo de 20k para
// 3,3 V: mv_ntc = tensão no NTC. Retorna NAN acima de mv_max (NTC aberto: o ADC
// do ESP32-C3 satura perto de 2,5 V) ou abaixo de 20 mV (em curto).
float temperaturaNtc(float mv_ntc, float mv_ref = 3300.0f, float r_fixo = 20000.0f,
                     float r25 = 10000.0f, float beta = 3435.0f, float mv_max = 2450.0f);

}  // namespace nobreak
