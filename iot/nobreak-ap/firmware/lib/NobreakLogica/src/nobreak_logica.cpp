#include "nobreak_logica.h"

#include <math.h>

namespace nobreak {

static float limitar(float x, float lo, float hi) { return x < lo ? lo : (x > hi ? hi : x); }

// ============================================================ ContadorCarga
ContadorCarga::ContadorCarga(const ParamsBateria& p) : _p(p) {}

void ContadorCarga::iniciar(float energia_wh, bool calibrado, float wh_desde_cheio, float cap_medida_wh) {
  _energia = limitar(energia_wh, 0, _p.capacidade_wh);
  _calibrado = calibrado;
  _t_cheia = 0;
  _medindo = calibrado && wh_desde_cheio >= 0;
  _wh_out_desde_cheio = _medindo ? wh_desde_cheio : 0;
  _wh_in_desde_cheio = 0;
  _cap_medida = cap_medida_wh > 0 ? cap_medida_wh : 0;
}

float ContadorCarga::percentualPorTensao(float v) {
  // Tensão de repouso do pacote 4S LiFePO4 x carga (%), aproximada.
  static const float tab[][2] = {
      {11.6f, 10}, {12.0f, 12}, {12.8f, 20}, {13.0f, 30}, {13.1f, 40},
      {13.2f, 60}, {13.3f, 80}, {13.4f, 95}, {13.6f, 100},
  };
  const size_t n = sizeof(tab) / sizeof(tab[0]);
  if (v <= tab[0][0]) return v <= 10.0f ? 0.0f : tab[0][1] * (v - 10.0f) / (tab[0][0] - 10.0f);
  for (size_t k = 1; k < n; k++) {
    if (v <= tab[k][0]) {
      float f = (v - tab[k - 1][0]) / (tab[k][0] - tab[k - 1][0]);
      return tab[k - 1][1] + f * (tab[k][1] - tab[k - 1][1]);
    }
  }
  return 100.0f;
}

void ContadorCarga::iniciarPorTensao(float v_repouso) {
  iniciar(_p.capacidade_wh * percentualPorTensao(v_repouso) / 100.0f, false);
}

void ContadorCarga::zerar(float v_repouso) {
  iniciar(0, false);
  _t_cheia = 0;
  _cheio_travado = false;
  _wh_in = 0;
  _wh_out = 0;
  if (v_repouso > 0) iniciarPorTensao(v_repouso);
}

bool ContadorCarga::atualizar(float v, float i, float dt_s, bool carregador_ativo) {
  if (dt_s <= 0) return false;
  float wh = v * i * dt_s / 3600.0f;
  if (wh >= 0) {
    _wh_in += wh;
    _energia += wh * _p.eficiencia_carga;
    // Recarga parcial no meio da descarga: a medição da capacidade deixa de
    // valer (somaria energia que entrou de novo).
    // (a flutuação logo depois do 100 %, antes de descarregar, não conta)
    if (_wh_out_desde_cheio > 0.2f) {
      _wh_in_desde_cheio += wh;
      if (_wh_in_desde_cheio > 0.2f) _medindo = false;
    }
  } else {
    _wh_out += -wh;
    _wh_out_desde_cheio += -wh;
    _energia += wh;
    if (i < -0.05f) _cheio_travado = false;  // descarga real rearma o fim de carga
  }
  _energia = limitar(_energia, 0, _p.capacidade_wh);

  // Fim de carga: tensão alta e corrente caindo abaixo de C/10 com o carregador
  // habilitado (é o mesmo critério de terminação do BQ24650).
  bool condicao = !_cheio_travado && carregador_ativo && v >= _p.v_cheia && i >= 0 && i < _p.i_fim_carga_a;
  if (condicao) {
    _t_cheia += dt_s;
    if (_t_cheia >= _p.t_fim_carga_s) {
      _t_cheia = 0;
      recalibrarCheio();
      return true;
    }
  } else {
    _t_cheia = 0;
  }
  return false;
}

void ContadorCarga::recalibrarCheio() {
  _energia = _p.capacidade_wh;
  _calibrado = true;
  _cheio_travado = true;
  _medindo = true;
  _wh_out_desde_cheio = 0;
  _wh_in_desde_cheio = 0;
}

void ContadorCarga::registrarCorte() {
  if (_calibrado && _medindo && _wh_out_desde_cheio > 0) {
    // Entre 100 % e o corte o pacote entregou (1 - reserva) da capacidade real.
    _cap_medida = _wh_out_desde_cheio / (1.0f - _p.reserva_frac);
  }
  _energia = _p.capacidade_wh * _p.reserva_frac;
  _medindo = false;
}

float ContadorCarga::percentual() const {
  if (_p.capacidade_wh <= 0) return 0;
  return limitar(100.0f * _energia / _p.capacidade_wh, 0, 100);
}

// ============================================================ MediaPotencia
void MediaPotencia::adicionar(float p) {
  _soma_atual += p;
  if (++_n_atual >= kAmostrasPorBloco) {
    _blocos[_prox] = _soma_atual / (float)_n_atual;
    _prox = (_prox + 1) % kBlocos;
    if (_n_blocos < kBlocos) _n_blocos++;
    _soma_atual = 0;
    _n_atual = 0;
  }
}

void MediaPotencia::limpar() {
  _n_blocos = _prox = _n_atual = 0;
  _soma_atual = 0;
}

size_t MediaPotencia::amostras() const { return _n_blocos * kAmostrasPorBloco + _n_atual; }

float MediaPotencia::media() const {
  // Blocos completos e o bloco em andamento, ponderados pelo número de amostras.
  float soma = _soma_atual;
  for (size_t k = 0; k < _n_blocos; k++) soma += _blocos[k] * (float)kAmostrasPorBloco;
  size_t n = amostras();
  return n ? soma / (float)n : 0.0f;
}

int autonomiaMinutos(float energia_wh, float reserva_wh, float potencia_w) {
  if (potencia_w < 0.2f) return -1;
  float util = energia_wh - reserva_wh;
  if (util <= 0) return 0;
  return (int)(util / potencia_w * 60.0f + 0.5f);
}

// ============================================================ regras
const char* nomeEvento(Evento e) {
  switch (e) {
    case Evento::Queda: return "queda";
    case Evento::Volta: return "volta";
    case Evento::Corte: return "corte";
    case Evento::Religamento: return "religamento";
    default: return "";
  }
}

Evento DetectorRede::atualizar(float vin, float dt_s) {
  if (_presente) {
    if (vin < _l.v_ausente) {
      _presente = false;
      _t = 0;
      return Evento::Queda;
    }
    return Evento::Nenhum;
  }
  if (vin >= _l.v_presente) {
    _t += dt_s;
    if (_t >= _l.t_volta_s) {
      _presente = true;
      _t = 0;
      return Evento::Volta;
    }
  } else {
    _t = 0;
  }
  return Evento::Nenhum;
}

Evento ChaveSaida::atualizar(float vbat, bool rede, float dt_s, float ibat) {
  if (!_cortada) {
    // Com rede presente e a bateria sem descarregar a carga não está nela: não
    // corta. Descarga (ibat < 0) com rede presente (buck queimado, teste de
    // autonomia) corta do mesmo jeito, sem depender de VIN.
    const bool descarregando = ibat < 0;
    if ((!rede || descarregando) && vbat <= _l.v_corte) {
      _t += dt_s;
      if (_t >= _l.t_confirma_s) {
        _cortada = true;
        _t = 0;
        return Evento::Corte;
      }
    } else {
      _t = 0;
    }
    return Evento::Nenhum;
  }
  if (rede && vbat >= _l.v_religa) {
    _cortada = false;
    _t = 0;
    return Evento::Religamento;
  }
  return Evento::Nenhum;
}

bool ControleTemperatura::atualizar(float t) {
  _valido = !isnan(t) && t > _l.t_sensor_min && t < _l.t_sensor_max;
  if (!_valido) {
    _permitida = false;
    _quente = false;
    return _permitida;
  }
  if (_permitida) {
    if (t < _l.t_min_carga || t > _l.t_max_carga) _permitida = false;
  } else {
    if (t >= _l.t_min_carga + _l.histerese && t <= _l.t_max_carga - _l.histerese) _permitida = true;
  }
  if (_quente) {
    if (t < _l.t_alerta - _l.histerese) _quente = false;
  } else if (t > _l.t_alerta) {
    _quente = true;
  }
  return _permitida;
}

// ============================================================ TesteAutonomia
const char* TesteAutonomia::iniciar(uint32_t duracao_s, bool rede, float vbat, float pct) {
  if (_ativo) return "teste_em_andamento";
  if (!rede) return "sem_rede";
  if (duracao_s == 0 || duracao_s > _l.duracao_max_s) return "duracao_invalida";
  if (pct < _l.pct_minimo_inicio) return "bateria_insuficiente";
  _ativo = true;
  _duracao = duracao_s;
  _t = 0;
  _wh = 0;
  _res = ResultadoTeste();
  _res.v_inicial = _v_ultima = vbat;
  _res.pct_inicial = _pct_ultimo = pct;
  return "";
}

bool TesteAutonomia::atualizar(float dt_s, float vbat, float i, float pct, bool rede, float reserva_pct) {
  if (!_ativo) return false;
  _t += dt_s;
  if (i < 0) _wh += vbat * -i * dt_s / 3600.0f;
  _v_ultima = vbat;
  _pct_ultimo = pct;
  _reserva_pct = reserva_pct;
  if (!rede) {
    terminar("queda_real");
  } else if (vbat <= _l.v_minimo) {
    terminar("tensao_minima");
  } else if (pct <= _l.pct_minimo) {
    terminar("carga_minima");
  } else if (_t >= (float)_duracao) {
    terminar("concluido");
  }
  return !_ativo;
}

void TesteAutonomia::terminar(const char* motivo) {
  _ativo = false;
  _res.motivo_fim = motivo;
  _res.duracao_s = _t;
  _res.wh_consumidos = _wh;
  _res.v_final = _v_ultima;
  _res.pct_final = _pct_ultimo;
  _res.potencia_media_w = _t > 0 ? _wh * 3600.0f / _t : 0;
  // Válido se durou ao menos 1 min com carga mensurável.
  _res.valido = _t >= 60.0f && _res.potencia_media_w >= 0.2f;
  if (_res.valido) {
    float consumido_pct = _res.pct_inicial - _res.pct_final;
    if (consumido_pct > 0.5f) {
      // Energia útil do pacote, pela proporção medida: Wh por ponto percentual.
      float wh_por_pct = _wh / consumido_pct;
      float util_pct = _res.pct_inicial - _reserva_pct;
      _res.autonomia_projetada_min = autonomiaMinutos(wh_por_pct * util_pct, 0, _res.potencia_media_w);
    }
  }
}

// ============================================================ publicação
bool PoliticaPublicacao::devePublicar(uint32_t agora, bool rede, bool ha_evento) const {
  if (ha_evento || _primeira) return true;
  uint32_t intervalo = rede ? intervalo_rede_ms : intervalo_queda_ms;
  return (uint32_t)(agora - _ultima) >= intervalo;  // seguro na virada do millis()
}

// ============================================================ alertas
bool AvaliadorAlertas::atualizar(float pct, const ControleTemperatura& temp, bool saida_ligada,
                                 float cap_medida_wh, float cap_nominal_wh) {
  Alertas antes = _a;
  if (_a.bateria_baixa) {
    if (pct >= 35.0f) _a.bateria_baixa = false;
  } else if (pct < 30.0f) {
    _a.bateria_baixa = true;
  }
  _a.temperatura_alta = temp.alertaQuente();
  _a.sensor_temp = !temp.sensorValido();
  _a.saida_cortada = !saida_ligada;
  _a.trocar_celulas = cap_medida_wh > 0 && cap_medida_wh < 0.7f * cap_nominal_wh;
  return antes.bateria_baixa != _a.bateria_baixa || antes.temperatura_alta != _a.temperatura_alta ||
         antes.saida_cortada != _a.saida_cortada || antes.trocar_celulas != _a.trocar_celulas ||
         antes.sensor_temp != _a.sensor_temp;
}

// ============================================================ histórico
void HistoricoCircular::adicionar(float vbat, float pct, bool rede) {
  PontoHistorico& p = _p[_prox];
  p.v_cv = (isnan(vbat) || vbat < 0.0f || vbat > 20.0f) ? kVInvalida : (uint16_t)lroundf(vbat * 100.0f);
  p.pct = (uint8_t)lroundf(isnan(pct) ? 0.0f : (pct < 0.0f ? 0.0f : (pct > 100.0f ? 100.0f : pct)));
  p.rede = rede ? 1 : 0;
  _prox = (_prox + 1) % kCapacidade;
  if (_n < kCapacidade) _n++;
}

PontoHistorico HistoricoCircular::ponto(size_t k) const {
  if (k >= _n) return PontoHistorico{0, 0, 0};
  return _p[(_prox + kCapacidade - _n + k) % kCapacidade];
}

// ============================================================ NTC
float temperaturaNtc(float mv_ntc, float mv_ref, float r_fixo, float r25, float beta, float mv_max) {
  if (mv_ntc < 20.0f || mv_ntc > mv_max || mv_ntc >= mv_ref - 1.0f) return NAN;
  float r = r_fixo * mv_ntc / (mv_ref - mv_ntc);
  float inv_t = 1.0f / 298.15f + logf(r / r25) / beta;
  return 1.0f / inv_t - 273.15f;
}

}  // namespace nobreak
