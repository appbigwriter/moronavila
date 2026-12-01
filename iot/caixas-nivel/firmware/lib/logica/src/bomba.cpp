#include "bomba.h"

namespace cn {

static bool passou(uint32_t agora, uint32_t desde, uint32_t dur) { return (uint32_t)(agora - desde) >= dur; }

void Bomba::iniciar(uint32_t agora) {
  _ligada = false;
  _desligou_em = agora;
  _modo = Modo::Auto;
  _tmax_seguidas = 0;
}

void Bomba::liga(uint32_t agora, Motivo m) {
  _ligada = true;
  _ligou_em = agora;
  _motivo = m;
  _em_anomalia = false;
  _soma_corr = 0;
  _n_corr = 0;
  _eventos++;
}

void Bomba::desliga(uint32_t agora, Motivo m) {
  _ligada = false;
  _desligou_em = agora;
  _ultima_duracao = agora - _ligou_em;
  _motivo = m;
  _tmax_seguidas = m == Motivo::TempoMaximo ? _tmax_seguidas + 1 : 0;
  if (_modo == Modo::ManualLiga) _modo = Modo::Auto;
  _eventos++;
}

void Bomba::comandoLiga(uint32_t agora, uint32_t minutos) {
  if (_modo == Modo::ManualDesliga) _modo = Modo::Auto;
  uint32_t dur = minutos * 60UL * 1000UL;
  if (minutos == 0 || dur > _cfg.tempo_max_ms) dur = _cfg.tempo_max_ms;
  _modo = Modo::ManualLiga;
  _manual_fim = agora + dur;
}

void Bomba::comandoDesliga() { _modo = Modo::ManualDesliga; }

void Bomba::comandoAuto() { _modo = Modo::Auto; }

void Bomba::resetarFalha() {
  _falha = Falha::Nenhuma;
  _tmax_seguidas = 0;
}

Saida Bomba::passo(const Condicoes& c, uint32_t agora) {
  Saida s;
  if (_falha != Falha::Nenhuma) {
    if (_ligada) desliga(agora, _motivo);
    s.bloqueia = true;
    return s;
  }
  if (_modo == Modo::ManualDesliga) {
    if (_ligada) desliga(agora, Motivo::ManualDesliga);
    s.bloqueia = true;
    return s;
  }

  if (_ligada) {
    const bool manual = _modo == Modo::ManualLiga;
    const uint32_t t = agora - _ligou_em;
    if (c.protecao) {
      desliga(agora, Motivo::Protecao);
    } else if (!manual && c.sem_permissao) {
      desliga(agora, Motivo::SemPermissao);
    } else if (t >= _cfg.tempo_max_ms) {
      desliga(agora, Motivo::TempoMaximo);
      // Sensor de cheia travado: religar sem parar transborda. Trava ate reset do administrador.
      if (_cfg.max_paradas_tempo > 0 && _tmax_seguidas >= _cfg.max_paradas_tempo) {
        _falha = Falha::TempoMaximoRepetido;
        s.bloqueia = true;
        return s;
      }
    } else if (c.deve_parar) {
      desliga(agora, Motivo::Concluido);
    } else if (manual && (int32_t)(agora - _manual_fim) >= 0) {
      desliga(agora, Motivo::ManualFim);
    } else if (c.corrente_valida && t >= _cfg.t_partida_ms) {
      _soma_corr += c.corrente_a;
      _n_corr++;
      Falha anomalia = Falha::Nenhuma;
      uint32_t persistencia = _cfg.t_anomalia_ms;
      if (c.corrente_a < _cfg.i_parada_a) {
        anomalia = Falha::NaoPartiu;
        persistencia = 0;  // o tempo de partida ja passou
      } else if (_cfg.i_seca_a > 0 && c.corrente_a < _cfg.i_seca_a) {
        anomalia = Falha::Seco;
      } else if (_cfg.i_max_a > 0 && c.corrente_a > _cfg.i_max_a) {
        anomalia = Falha::Sobrecorrente;
      }
      if (anomalia == Falha::Nenhuma) {
        _em_anomalia = false;
      } else {
        if (!_em_anomalia) {
          _em_anomalia = true;
          _anomalia_desde = agora;
        }
        if (passou(agora, _anomalia_desde, persistencia)) {
          _falha = anomalia;
          desliga(agora, anomalia == Falha::NaoPartiu ? Motivo::FalhaNaoPartiu
                         : anomalia == Falha::Seco    ? Motivo::FalhaSeco
                                                      : Motivo::FalhaSobrecorrente);
          s.bloqueia = true;
          return s;
        }
      }
    }
  } else {
    const bool intervalo_ok = passou(agora, _desligou_em, _cfg.intervalo_min_ms);
    if (_modo == Modo::ManualLiga) {
      if (c.protecao) {
        _modo = Modo::Auto;
        _motivo = Motivo::RecusadoProtecao;
        _eventos++;
      } else if (!intervalo_ok) {
        _modo = Modo::Auto;
        _motivo = Motivo::RecusadoIntervalo;
        _eventos++;
      } else if ((int32_t)(agora - _manual_fim) >= 0) {
        _modo = Modo::Auto;  // pedido expirou esperando o intertravamento
      } else if (!c.inibido) {
        liga(agora, Motivo::PartidaManual);
      }
    } else if (c.quer_ligar && !c.deve_parar && !c.protecao && !c.sem_permissao && intervalo_ok &&
               !c.inibido) {
      liga(agora, Motivo::PartidaAuto);
    }
  }
  s.liga = _ligada;
  s.bloqueia = !_ligada && c.protecao;
  return s;
}

const char* nomeMotivo(Motivo m) {
  switch (m) {
    case Motivo::Nenhum: return "nenhum";
    case Motivo::PartidaAuto: return "partida_auto";
    case Motivo::PartidaManual: return "partida_manual";
    case Motivo::Concluido: return "destino_cheio";
    case Motivo::Protecao: return "protecao";
    case Motivo::SemPermissao: return "sem_permissao";
    case Motivo::TempoMaximo: return "tempo_maximo";
    case Motivo::ManualDesliga: return "manual_desliga";
    case Motivo::ManualFim: return "manual_fim";
    case Motivo::FalhaNaoPartiu: return "falha_nao_partiu";
    case Motivo::FalhaSeco: return "falha_seco";
    case Motivo::FalhaSobrecorrente: return "falha_sobrecorrente";
    case Motivo::RecusadoProtecao: return "recusado_protecao";
    case Motivo::RecusadoIntervalo: return "recusado_intervalo";
    case Motivo::Inibido: return "inibido";
  }
  return "?";
}

const char* nomeFalha(Falha f) {
  switch (f) {
    case Falha::Nenhuma: return "nenhuma";
    case Falha::NaoPartiu: return "nao_partiu";
    case Falha::Seco: return "seco";
    case Falha::Sobrecorrente: return "sobrecorrente";
    case Falha::TempoMaximoRepetido: return "tempo_maximo_repetido";
  }
  return "?";
}

const char* nomeModo(Modo m) {
  switch (m) {
    case Modo::Auto: return "auto";
    case Modo::ManualLiga: return "manual_liga";
    case Modo::ManualDesliga: return "manual_desliga";
  }
  return "?";
}

}  // namespace cn
