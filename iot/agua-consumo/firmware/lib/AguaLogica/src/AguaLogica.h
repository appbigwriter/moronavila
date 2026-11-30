// Logica pura do medidor de agua (sem Arduino): debounce, total acumulado,
// politica de gravacao, deteccao de vazamento e tensao da bateria.
// Compila no ESP32 e no PC (testes "native").
#pragma once

#include <stddef.h>
#include <stdint.h>

namespace agua {

constexpr uint8_t MAX_CANAIS = 8;
constexpr uint32_t DEBOUNCE_MS = 20;

// ---------------------------------------------------------------- debounce
// Debounce por estabilidade: uma mudanca de nivel so vale depois de ficar
// parada pelo tempo da janela. Um pulso e contado quando o nivel estavel
// passa para o nivel ativo (reed fechado). O repique na abertura do reed nao
// conta, porque o nivel estavel ja e o ativo ou volta a ser inativo.
// O tempo e em ms de um relogio que pode dar a volta (uint32_t).
class Debounce {
 public:
  explicit Debounce(uint32_t janela_ms = DEBOUNCE_MS, bool nivel_ativo = true)
      : janela_(janela_ms), ativo_(nivel_ativo) {}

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

// ---------------------------------------------------------------- acumulado
// Total do canal em mililitros (inteiro, sem erro de arredondamento) e numero
// de pulsos. Mudar os litros por pulso so afeta os pulsos seguintes.
class Acumulador {
 public:
  void configurar(uint32_t ml_por_pulso) { ml_por_pulso_ = ml_por_pulso ? ml_por_pulso : 1; }
  uint32_t ml_por_pulso() const { return ml_por_pulso_; }

  void pulso(uint32_t n = 1) {
    pulsos_ += n;
    ml_ += static_cast<uint64_t>(n) * ml_por_pulso_;
  }

  void restaurar(uint64_t ml, uint64_t pulsos) {
    ml_ = ml;
    pulsos_ = pulsos;
  }

  uint64_t mililitros() const { return ml_; }
  uint64_t pulsos() const { return pulsos_; }
  double litros() const { return static_cast<double>(ml_) / 1000.0; }

 private:
  uint32_t ml_por_pulso_ = 1000;  // 1 pulso = 1 L
  uint64_t ml_ = 0;
  uint64_t pulsos_ = 0;
};

// ---------------------------------------------------------------- gravacao
// Quando gravar o total na memoria (NVS): com energia, a cada envio (5 min);
// na bateria, a cada N pulsos ou a cada T minutos com pulso pendente, para
// perder pouco se a bateria acabar sem gravar menos vezes que o necessario.
struct ConfigGravacao {
  uint32_t intervalo_rede_ms = 5UL * 60UL * 1000UL;
  uint32_t pulsos_bateria = 20;
  uint32_t intervalo_bateria_ms = 30UL * 60UL * 1000UL;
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
// Cada intervalo com pelo menos 1 pulso conta como "com vazao". Com N
// intervalos seguidos com vazao (padrao 6, ou seja 1 h) e o fim do intervalo
// dentro da janela da madrugada, abre o alerta. Um intervalo sem vazao fecha.
struct ConfigVazamento {
  uint16_t inicio_min = 0;          // 00:00
  uint16_t fim_min = 5 * 60;        // 05:00 (exclusivo); pode cruzar a meia-noite
  uint16_t intervalo_min = 10;
  uint16_t intervalos_alerta = 6;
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
    if (pulsos == 0) {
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
inline double vazao_lpm(uint32_t pulsos, uint32_t ml_por_pulso, uint32_t minutos) {
  if (minutos == 0) return 0.0;
  return static_cast<double>(pulsos) * ml_por_pulso / 1000.0 / minutos;
}

}  // namespace agua
