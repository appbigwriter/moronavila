#include "controle.h"

namespace cn {

const char* nomeFaixa(Faixa f) {
  switch (f) {
    case Faixa::Desconhecida: return "desconhecida";
    case Faixa::Baixa: return "baixa";
    case Faixa::Normal: return "normal";
    case Faixa::Cheia: return "cheia";
    case Faixa::Incoerente: return "incoerente";
  }
  return "?";
}

const char* nomeNivelR(NivelR n) {
  switch (n) {
    case NivelR::Desconhecido: return "desconhecido";
    case NivelR::Abaixo15: return "abaixo_15";
    case NivelR::Entre15e60: return "15_60";
    case NivelR::Entre60e95: return "60_95";
    case NivelR::Cheia: return "cheia";
    case NivelR::Incoerente: return "incoerente";
  }
  return "?";
}

const char* nomeAlerta(int bit) {
  static const char* nomes[N_ALERTAS] = {
      "caixa_baixa",      "sensor_incoerente", "r_minimo",          "cisterna_a_baixa",
      "cisterna_b_baixa", "sensor_4_20_falha", "sem_noticia_cima",  "falha_bomba",
      "tempo_maximo",     "troca_reserva",     "reserva_indisponivel", "medidor_sem_comunicacao",
      "pressostato",      "boia_minima"};
  return (bit >= 0 && bit < N_ALERTAS) ? nomes[bit] : "?";
}

// ---------------------------------------------------------------------------
Saida ControleCima::passo(const EntradasCima& e, uint32_t agora) {
  uint32_t al = 0;
  bool alguma_pede = false;
  int coerentes = 0, cheias = 0;
  for (int i = 0; i < N_CAIXAS; i++) {
    if (!e.caixa_usada[i] || !e.valido) {
      _faixa[i] = Faixa::Desconhecida;
      _em_baixa[i] = false;
      continue;
    }
    _faixa[i] = faixaCaixa(e.agua30[i], e.agua90[i]);
    if (_faixa[i] == Faixa::Incoerente) {
      al |= A_SENSOR_INCOERENTE;  // par com defeito: fica fora da decisao
      _em_baixa[i] = false;
      continue;
    }
    coerentes++;
    if (_faixa[i] == Faixa::Cheia) cheias++;
    if (_faixa[i] == Faixa::Baixa) {
      al |= A_CAIXA_BAIXA;
      if (!_em_baixa[i]) {
        _em_baixa[i] = true;
        _baixa_desde[i] = agora;
      }
      if ((uint32_t)(agora - _baixa_desde[i]) >= _cfg.espera_baixa_ms) alguma_pede = true;
    } else {
      _em_baixa[i] = false;
    }
  }

  _r = e.valido ? cn::nivelR(e.r15, e.r60, e.r95) : NivelR::Desconhecido;
  if (_r == NivelR::Incoerente) al |= A_SENSOR_INCOERENTE;
  if (_r == NivelR::Abaixo15) al |= A_R_MINIMO;
  const bool r_ok = _r == NivelR::Entre15e60 || _r == NivelR::Entre60e95 || _r == NivelR::Cheia;
  const bool boia_vazia = e.boia_r_mapeada && !e.boia_r_tem_agua;
  if (boia_vazia) al |= A_BOIA_MINIMA;
  const bool pressao = e.pressostato_mapeado && e.pressao_alta;
  if (pressao && b4.ligada()) al |= A_PRESSOSTATO;

  Condicoes c;
  c.quer_ligar = alguma_pede;
  c.deve_parar = coerentes == 0 || cheias == coerentes || pressao;
  c.protecao = !e.valido || !r_ok || boia_vazia;
  c.corrente_valida = e.corrente_valida;
  c.corrente_a = e.corrente_b4;
  Saida s = b4.passo(c, agora);

  if (b4.falha() != Falha::Nenhuma) al |= A_FALHA_BOMBA;
  if (b4.ultimoMotivo() == Motivo::TempoMaximo) al |= A_TEMPO_MAXIMO;
  if (!e.corrente_valida) al |= A_MEDIDOR_SEM_COMUNICACAO;
  _alertas = al;
  return s;
}

// ---------------------------------------------------------------------------
void ControleBaixo::configurar(const ConfigBaixo& c) {
  _cfg = c;
  b[0].configurar(c.b1);
  b[1].configurar(c.b2);
  b[2].configurar(c.b3);
}

void ControleBaixo::iniciar(uint32_t agora) {
  for (auto& x : b) x.iniciar(agora);
  _houve_partida = false;
}

Condicoes ControleBaixo::condB1(const EntradasBaixo& e) const {
  Condicoes c;
  const bool b_ok = e.cist_b.valida;
  const NivelR r = e.cima.r;
  c.quer_ligar = _noticia && (r == NivelR::Abaixo15 || r == NivelR::Entre15e60) && b_ok &&
                 e.cist_b.pct > _cfg.b1_liga_b_acima;
  c.deve_parar = (_noticia && r == NivelR::Cheia) || (e.pressostato_b1_mapeado && e.pressao_b1_alta);
  c.protecao = !e.valido || !b_ok || e.cist_b.pct <= _cfg.b1_para_b ||
               (e.boia_b_mapeada && !e.boia_b_tem_agua);
  // Sem notícia recente da placa de cima (ou nivel da R sem sentido), a B1 nao liga sozinha.
  c.sem_permissao = !_noticia || r == NivelR::Incoerente || r == NivelR::Desconhecido;
  return c;
}

Condicoes ControleBaixo::condB2(const EntradasBaixo& e) const {
  Condicoes c;
  const bool ok = e.cist_a.valida && e.cist_b.valida;
  c.quer_ligar = ok && e.cist_b.pct < _cfg.b2_liga_b_abaixo && e.cist_a.pct > _cfg.b2_liga_a_acima;
  c.deve_parar = e.cist_b.valida && e.cist_b.pct >= _cfg.b2_para_b;
  c.protecao = !e.valido || !ok || e.cist_a.pct <= _cfg.b2_para_a ||
               (e.boia_a_mapeada && !e.boia_a_tem_agua);
  return c;
}

void ControleBaixo::passo(const EntradasBaixo& e, uint32_t agora, Saida saida[3]) {
  uint32_t al = 0;
  _noticia = e.cima.recebida && (uint32_t)(agora - e.cima.recebido_em) <= _cfg.noticia_max_ms;
  if (!_noticia) al |= A_SEM_NOTICIA_CIMA;
  if (_noticia && e.cima.r == NivelR::Incoerente) al |= A_SENSOR_INCOERENTE;
  if (_noticia && e.cima.r == NivelR::Abaixo15) al |= A_R_MINIMO;
  if (!e.cist_a.valida || !e.cist_b.valida) al |= A_SENSOR_4_20_FALHA;
  if (e.cist_a.valida && e.cist_a.pct < _cfg.alerta_cisterna) al |= A_CISTERNA_A_BAIXA;
  if (e.cist_b.valida && e.cist_b.pct < _cfg.alerta_cisterna) al |= A_CISTERNA_B_BAIXA;
  if ((e.boia_a_mapeada && !e.boia_a_tem_agua) || (e.boia_b_mapeada && !e.boia_b_tem_agua))
    al |= A_BOIA_MINIMA;

  // Quem a B3 substitui: B1 tem prioridade (abastece a casa)
  const bool b1_falhou = b[0].falha() != Falha::Nenhuma;
  const bool b2_falhou = b[1].falha() != Falha::Nenhuma;
  const bool b3_ok = b[2].falha() == Falha::Nenhuma;
  const bool pode_b1 = _cfg.reserva == Reserva::SoB1 || _cfg.reserva == Reserva::Ambas;
  const bool pode_b2 = _cfg.reserva == Reserva::SoB2 || _cfg.reserva == Reserva::Ambas;
  FuncaoB3 f = FuncaoB3::Parada;
  if (b3_ok && b1_falhou && pode_b1) f = FuncaoB3::ComoB1;
  else if (b3_ok && b2_falhou && pode_b2) f = FuncaoB3::ComoB2;
  _funcao_b3 = f;
  if (f != FuncaoB3::Parada) al |= A_TROCA_RESERVA;
  if ((b1_falhou && f != FuncaoB3::ComoB1) || (b2_falhou && f != FuncaoB3::ComoB2))
    al |= A_RESERVA_INDISPONIVEL;

  Condicoes c[3];
  c[0] = condB1(e);
  c[1] = condB2(e);
  if (f == FuncaoB3::ComoB1) c[2] = condB1(e);
  else if (f == FuncaoB3::ComoB2) c[2] = condB2(e);
  else {
    // Sem funcao: so liga por comando manual, mas a protecao e a soma das de B1 e B2
    // (qualquer cisterna invalida/baixa ou boia vazia impede a B3 de rodar a seco).
    c[2].protecao = !e.valido || c[0].protecao || c[1].protecao;
    // Acabou a funcao de reserva (a B1 ou a B2 voltou): a B3 em automatico nao tem
    // motivo para continuar ligada. Em comando manual ela segue ate o fim do tempo.
    c[2].deve_parar = b[2].modo() == Modo::Auto;
  }

  for (int i = 0; i < 3; i++) {
    bool outra_ligada = false;
    for (int j = 0; j < 3; j++)
      if (j != i && b[j].ligada()) outra_ligada = true;
    c[i].inibido = (_cfg.exclusivas && outra_ligada) ||
                   (_houve_partida && (uint32_t)(agora - _ultima_partida) < _cfg.escalonamento_ms);
    c[i].corrente_valida = e.corrente_valida[i];
    c[i].corrente_a = e.corrente[i];
    const bool antes = b[i].ligada();
    saida[i] = b[i].passo(c[i], agora);
    if (!antes && b[i].ligada()) {
      _ultima_partida = agora;
      _houve_partida = true;
    }
    if (b[i].falha() != Falha::Nenhuma) al |= A_FALHA_BOMBA;
    if (b[i].ultimoMotivo() == Motivo::TempoMaximo) al |= A_TEMPO_MAXIMO;
    if (!e.corrente_valida[i]) al |= A_MEDIDOR_SEM_COMUNICACAO;
  }
  _alertas = al;
}

}  // namespace cn
