// Logica pura do medidor de agua (sem Arduino): debounce, total acumulado,
// calibracao, politica de gravacao, deteccao de vazamento e bateria.
// Compila no ESP32 e no PC (testes "native").
//
// Sensor: modulo TCRT5000 + LM393 lendo a estrela (indicador de vazamento) de
// um hidrometro comum de 3/4". Cada ponta da estrela que passa gera um pulso.
// O fator e "pulsos por litro", decimal, por canal (depende do modelo do
// hidrometro); o modo de calibracao calcula esse fator com um volume conhecido.
#pragma once

#include <math.h>
#include <stddef.h>
#include <stdint.h>

namespace agua {

constexpr uint8_t MAX_CANAIS = 8;

// Janela padrao do debounce. A estrela gira rapido: com 30 L/min e, por
// exemplo, 100 pulsos por litro, sao 50 pulsos/s (meio periodo de 10 ms). Com
// 3 ms de estabilidade o filtro aceita ate ~160 pulsos/s e ainda descarta a
// oscilacao do comparador LM393 na transicao (alguns microssegundos a ~1 ms).
constexpr uint32_t DEBOUNCE_MS = 3;
constexpr double PPL_PADRAO = 10.0;  // pulsos por litro ate calibrar
constexpr double PPL_MIN = 0.01;
constexpr double PPL_MAX = 10000.0;

// ---------------------------------------------------------------- debounce
// Debounce por estabilidade: uma mudanca de nivel so vale depois de ficar
// parada pelo tempo da janela. Um pulso e contado quando o nivel estavel
// passa para o nivel ativo. Oscilacao na transicao nao conta, porque o nivel
// so e aceito depois de estavel. O tempo e em ms de um relogio que pode dar a
// volta (uint32_t).
class Debounce {
 public:
  explicit Debounce(uint32_t janela_ms = DEBOUNCE_MS, bool nivel_ativo = true)
      : janela_(janela_ms), ativo_(nivel_ativo) {}

  void configurar(uint32_t janela_ms) { janela_ = janela_ms; }
  uint32_t janela() const { return janela_; }

  // Sincroniza com o nivel atual, sem contar pulso.
  void reiniciar(bool nivel, uint32_t agora_ms) {
    bruto_ = nivel;
    estavel_ = nivel;
    t_borda_ = agora_ms;
  }

  // Registra uma borda (nivel novo lido no pino).
  void borda(bool nivel, uint32_t agora_ms) {
    if (nivel == bruto_) return;
    bruto_ = nivel;
    t_borda_ = agora_ms;
  }

  // Devolve true quando um pulso novo foi confirmado.
  bool atualizar(uint32_t agora_ms) {
    if (bruto_ == estavel_) return false;
    if (static_cast<uint32_t>(agora_ms - t_borda_) < janela_) return false;
    estavel_ = bruto_;
    return estavel_ == ativo_;
  }

  bool pendente() const { return bruto_ != estavel_; }
  bool nivel_estavel() const { return estavel_; }
  bool nivel_bruto() const { return bruto_; }

 private:
  uint32_t janela_;
  bool ativo_;
  bool bruto_ = false;
  bool estavel_ = false;
  uint32_t t_borda_ = 0;
};

// ---------------------------------------------------------------- fator
inline bool ppl_valido(double ppl) { return ppl >= PPL_MIN && ppl <= PPL_MAX && !isnan(ppl); }

// Microlitros por pulso (inteiro), a partir de pulsos por litro.
inline uint32_t ul_por_pulso(double ppl) {
  if (!ppl_valido(ppl)) ppl = PPL_PADRAO;
  double ul = 1e6 / ppl;
  if (ul < 1.0) ul = 1.0;
  return static_cast<uint32_t>(ul + 0.5);
}

// ---------------------------------------------------------------- acumulado
// Total do canal em microlitros (inteiro) e numero de pulsos. Com fator
// decimal (ex.: 37 pulsos/L = 27 027 uL por pulso) o erro de arredondamento e
// menor que 0,5 uL por pulso. Mudar o fator so afeta os pulsos seguintes.
class Acumulador {
 public:
  void configurar(double pulsos_por_litro) {
    ppl_ = ppl_valido(pulsos_por_litro) ? pulsos_por_litro : PPL_PADRAO;
    ul_por_pulso_ = ul_por_pulso(ppl_);
  }
  double pulsos_por_litro() const { return ppl_; }
  uint32_t microlitros_por_pulso() const { return ul_por_pulso_; }

  void pulso(uint32_t n = 1) {
    pulsos_ += n;
    ul_ += static_cast<uint64_t>(n) * ul_por_pulso_;
  }

  void restaurar(uint64_t ul, uint64_t pulsos) {
    ul_ = ul;
    pulsos_ = pulsos;
  }

  uint64_t microlitros() const { return ul_; }
  uint64_t pulsos() const { return pulsos_; }
  double litros() const { return static_cast<double>(ul_) / 1e6; }

 private:
  double ppl_ = PPL_PADRAO;
  uint32_t ul_por_pulso_ = ul_por_pulso(PPL_PADRAO);
  uint64_t ul_ = 0;
  uint64_t pulsos_ = 0;
};

// ---------------------------------------------------------------- calibracao
// O instalador inicia a calibracao do canal, passa um volume conhecido (ex.:
// um balde de 10 L) e informa o volume. Fator = pulsos contados / litros.
// Os litros da calibracao entram no total normalmente (foi agua de verdade).
enum class ResultadoCalibracao : uint8_t { OK, NAO_INICIADA, VOLUME_INVALIDO, POUCOS_PULSOS, FATOR_INVALIDO };

class Calibracao {
 public:
  static constexpr uint64_t PULSOS_MINIMOS = 20;  // abaixo disso o erro passa de 5 %

  void iniciar(uint64_t pulsos_agora) {
    inicio_ = pulsos_agora;
    ativa_ = true;
  }
  void cancelar() { ativa_ = false; }
  bool ativa() const { return ativa_; }
  uint64_t pulsos_desde_inicio(uint64_t pulsos_agora) const { return ativa_ ? pulsos_agora - inicio_ : 0; }

  // Conclui e devolve o fator em `ppl`. So encerra a calibracao se der certo.
  ResultadoCalibracao concluir(uint64_t pulsos_agora, double litros, double& ppl) {
    if (!ativa_) return ResultadoCalibracao::NAO_INICIADA;
    if (!(litros > 0.0) || litros > 10000.0) return ResultadoCalibracao::VOLUME_INVALIDO;
    uint64_t n = pulsos_agora - inicio_;
    if (n < PULSOS_MINIMOS) return ResultadoCalibracao::POUCOS_PULSOS;
    double f = static_cast<double>(n) / litros;
    if (!ppl_valido(f)) return ResultadoCalibracao::FATOR_INVALIDO;
    ppl = f;
    ativa_ = false;
    return ResultadoCalibracao::OK;
  }

 private:
  bool ativa_ = false;
  uint64_t inicio_ = 0;
};

// ---------------------------------------------------------------- gravacao
// Quando gravar o total na memoria (NVS): com energia, a cada envio (5 min);
// na bateria, a cada N pulsos ou a cada T minutos com pulso pendente.
// Com a estrela sao muitos pulsos por litro, entao o limite na bateria e alto
// (padrao 2000 pulsos, ~20 L com 100 pulsos/L) para nao gastar a flash.
struct ConfigGravacao {
  uint32_t intervalo_rede_ms = 5UL * 60UL * 1000UL;
  uint32_t pulsos_bateria = 2000;
  uint32_t intervalo_bateria_ms = 10UL * 60UL * 1000UL;
};

class PoliticaGravacao {
 public:
  explicit PoliticaGravacao(ConfigGravacao c = ConfigGravacao()) : c_(c) {}

  void gravou(uint32_t agora_ms) {
    t_ultima_ = agora_ms;
    pendentes_ = 0;
  }
  void pulso() { pendentes_++; }
  uint32_t pendentes() const { return pendentes_; }

  bool deve_gravar(uint32_t agora_ms, bool na_bateria) const {
    if (pendentes_ == 0) return false;
    uint32_t passou = agora_ms - t_ultima_;
    if (na_bateria) {
      return pendentes_ >= c_.pulsos_bateria || passou >= c_.intervalo_bateria_ms;
    }
    return passou >= c_.intervalo_rede_ms;
  }

 private:
  ConfigGravacao c_;
  uint32_t t_ultima_ = 0;
  uint32_t pendentes_ = 0;
};

// ---------------------------------------------------------------- vazamento
// Vazao continua de madrugada: o dia e dividido em intervalos (padrao 10 min).
// Um intervalo conta como "com vazao" quando tem pelo menos `pulsos_minimos`
// pulsos (padrao 3, para um pulso solto de ruido optico nao contar). Com N
// intervalos seguidos com vazao (padrao 6, ou seja 1 h) e o fim do intervalo
// dentro da janela da madrugada, abre o alerta. Um intervalo sem vazao fecha.
struct ConfigVazamento {
  uint16_t inicio_min = 0;          // 00:00
  uint16_t fim_min = 5 * 60;        // 05:00 (exclusivo); pode cruzar a meia-noite
  uint16_t intervalo_min = 10;
  uint16_t intervalos_alerta = 6;
  uint16_t pulsos_minimos = 3;
};

inline bool dentro_da_janela(uint16_t minuto, uint16_t inicio, uint16_t fim) {
  if (inicio == fim) return false;
  if (inicio < fim) return minuto >= inicio && minuto < fim;
  return minuto >= inicio || minuto < fim;  // cruza a meia-noite
}

class DetectorVazamento {
 public:
  explicit DetectorVazamento(ConfigVazamento c = ConfigVazamento()) : c_(c) {}
  void configurar(ConfigVazamento c) { c_ = c; }
  const ConfigVazamento& config() const { return c_; }

  // Chamar no fim de cada intervalo, com o minuto do dia (hora local) e os
  // pulsos do intervalo. Devolve true so quando o alerta acabou de abrir.
  bool registrar_intervalo(uint16_t minuto_do_dia, uint32_t pulsos) {
    uint32_t minimo = c_.pulsos_minimos ? c_.pulsos_minimos : 1;
    if (pulsos < minimo) {
      seguidos_ = 0;
      alerta_ = false;
      return false;
    }
    if (seguidos_ < 0xFFFF) seguidos_++;
    if (!alerta_ && seguidos_ >= c_.intervalos_alerta &&
        dentro_da_janela(minuto_do_dia, c_.inicio_min, c_.fim_min)) {
      alerta_ = true;
      return true;
    }
    return false;
  }

  bool em_alerta() const { return alerta_; }
  uint16_t intervalos_seguidos() const { return seguidos_; }

 private:
  ConfigVazamento c_;
  uint16_t seguidos_ = 0;
  bool alerta_ = false;
};

// ---------------------------------------------------------------- bateria
// Divisor 100 k / 100 k: tensao da celula = 2 x tensao no ADC.
constexpr uint16_t BATERIA_FRACA_MV = 3450;

inline uint16_t bateria_mv(uint16_t adc_mv) { return static_cast<uint16_t>(adc_mv * 2U); }

// Estimativa grosseira (linear 3,30 V = 0 %, 4,15 V = 100 %), so para a tela.
inline uint8_t bateria_pct(uint16_t mv) {
  if (mv <= 3300) return 0;
  if (mv >= 4150) return 100;
  return static_cast<uint8_t>((mv - 3300U) * 100U / (4150U - 3300U));
}

inline bool bateria_fraca(uint16_t mv) { return mv < BATERIA_FRACA_MV; }

// Vazao media do intervalo em L/min.
inline double vazao_lpm(uint32_t pulsos, double pulsos_por_litro, uint32_t minutos) {
  if (minutos == 0 || !ppl_valido(pulsos_por_litro)) return 0.0;
  return static_cast<double>(pulsos) / pulsos_por_litro / minutos;
}

// Autonomia estimada em horas (bateria em mAh utilizaveis, corrente em mA).
inline double autonomia_h(double capacidade_mah, double corrente_ma) {
  if (corrente_ma <= 0.0) return 0.0;
  return capacidade_mah / corrente_ma;
}

}  // namespace agua
