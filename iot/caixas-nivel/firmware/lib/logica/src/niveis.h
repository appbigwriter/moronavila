// Logica pura (sem Arduino): filtro das entradas e faixas das caixas.
#pragma once
#include <stdint.h>

namespace cn {

// Uma entrada so muda de estado depois de ficar estavel pela janela (5 s):
// a agua balanca quando a torneira de boia esta aberta.
class Filtro {
 public:
  explicit Filtro(uint32_t janela_ms = 5000) : _janela(janela_ms) {}
  // Retorna o estado filtrado.
  bool atualiza(bool bruto, uint32_t agora) {
    if (!_iniciado) {  // no boot o primeiro valor ja vale como estavel... depois da janela
      _iniciado = true;
      _bruto = bruto;
      _desde = agora;
      _valido = false;
      return _estavel;
    }
    if (bruto != _bruto) {
      _bruto = bruto;
      _desde = agora;
    } else if ((uint32_t)(agora - _desde) >= _janela) {
      _estavel = _bruto;
      _valido = true;
    }
    return _estavel;
  }
  bool estado() const { return _estavel; }
  // Falso ate a primeira leitura estavel (logo depois do boot).
  bool valido() const { return _valido; }

 private:
  uint32_t _janela;
  uint32_t _desde = 0;
  bool _bruto = false;
  bool _estavel = false;
  bool _iniciado = false;
  bool _valido = false;
};

// Caixa de servico: sensor a 30% ("precisa de agua") e a 90% ("cheia").
// true = tem agua naquela altura.
enum class Faixa : uint8_t { Desconhecida, Baixa, Normal, Cheia, Incoerente };

inline Faixa faixaCaixa(bool agua30, bool agua90) {
  if (agua90 && !agua30) return Faixa::Incoerente;  // "cheia" sem "precisa de agua": impossivel
  if (!agua30) return Faixa::Baixa;
  if (agua90) return Faixa::Cheia;
  return Faixa::Normal;
}

// Caixa R: sensores a 15%, 60% e 95%.
enum class NivelR : uint8_t { Desconhecido, Abaixo15, Entre15e60, Entre60e95, Cheia, Incoerente };

inline NivelR nivelR(bool a15, bool a60, bool a95) {
  if ((a95 && !a60) || (a60 && !a15)) return NivelR::Incoerente;
  if (a95) return NivelR::Cheia;
  if (a60) return NivelR::Entre60e95;
  if (a15) return NivelR::Entre15e60;
  return NivelR::Abaixo15;
}

const char* nomeFaixa(Faixa f);
const char* nomeNivelR(NivelR n);

// Laco 4-20 mA com shunt de 150 ohm. Converte tensao em porcentagem.
struct LeituraNivel {
  bool valida = false;
  float mA = 0;
  float pct = 0;
};

inline LeituraNivel nivelDeTensao(float volts, float shunt_ohm = 150.0f) {
  LeituraNivel l;
  l.mA = volts / shunt_ohm * 1000.0f;
  // Abaixo de 3,6 mA: laco aberto ou transdutor sem alimentacao. Acima de 21 mA: curto.
  // (a forma negada tambem recusa NaN, que passaria por "< 3,6 || > 21")
  if (!(l.mA >= 3.6f && l.mA <= 21.0f)) {
    l.valida = false;
    return l;
  }
  float pct = (l.mA - 4.0f) / 16.0f * 100.0f;
  if (pct < 0) pct = 0;
  if (pct > 100) pct = 100;
  l.pct = pct;
  l.valida = true;
  return l;
}

}  // namespace cn
