"""Limite de taxa e de tamanho das mensagens do Frigate, e limite da fila."""
import logging
import threading

import pytest

from agente.entrada import FiltroEntrada, LimitadorTaxa
from agente.fila import Fila
from agente.metricas import Metricas


class Relogio:
    def __init__(self, t=0.0):
        self.t = t

    def __call__(self):
        return self.t


def test_rajada_passa_e_depois_so_na_taxa():
    r = Relogio()
    lim = LimitadorTaxa(por_s=10, rajada=5, relogio=r)
    assert [lim.permitir() for _ in range(7)] == [True] * 5 + [False] * 2
    r.t += 0.1  # 1 ficha
    assert lim.permitir() is True
    assert lim.permitir() is False


def test_fichas_nao_passam_da_rajada():
    r = Relogio()
    lim = LimitadorTaxa(por_s=10, rajada=3, relogio=r)
    r.t += 3600  # uma hora parado não acumula além da rajada
    assert sum(lim.permitir() for _ in range(10)) == 3


def test_taxa_zero_nao_limita():
    lim = LimitadorTaxa(por_s=0, rajada=0)
    assert all(lim.permitir() for _ in range(10000))


def test_relogio_que_volta_nao_gera_fichas():
    r = Relogio(100.0)
    lim = LimitadorTaxa(por_s=10, rajada=2, relogio=r)
    assert lim.permitir() and lim.permitir() and not lim.permitir()
    r.t = 50.0
    assert not lim.permitir()


def test_valores_negativos_sao_recusados():
    with pytest.raises(ValueError):
        LimitadorTaxa(-1, 5)
    with pytest.raises(ValueError):
        LimitadorTaxa(5, -1)


def test_rajada_minima_de_uma_ficha_quando_ha_taxa():
    lim = LimitadorTaxa(por_s=1, rajada=0, relogio=Relogio())
    assert lim.permitir() is True


def test_concorrencia_nao_passa_da_rajada():
    lim = LimitadorTaxa(por_s=1, rajada=100, relogio=Relogio())
    aceitos = []

    def trabalho():
        aceitos.append(sum(lim.permitir() for _ in range(100)))

    ts = [threading.Thread(target=trabalho) for _ in range(8)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sum(aceitos) == 100


def test_filtro_descarta_grande_e_excesso_e_conta():
    m = Metricas()
    f = FiltroEntrada(LimitadorTaxa(10, 2, Relogio()), 100, m, relogio=Relogio())
    assert f.aceita(b"x" * 100) is True
    assert f.aceita(b"x" * 101) is False
    assert f.aceita("y" * 500) is False
    assert f.aceita(b"ok") is True       # 2ª ficha
    assert f.aceita(b"ok") is False      # acabou a rajada
    assert m.valor("mensagens_frigate_grandes_total") == 2
    assert m.valor("mensagens_frigate_limitadas_total") == 1


def test_mensagem_grande_nao_gasta_ficha():
    m = Metricas()
    f = FiltroEntrada(LimitadorTaxa(1, 1, Relogio()), 10, m, relogio=Relogio())
    assert not f.aceita(b"x" * 11)
    assert f.aceita(b"ok")


def test_tamanho_zero_desliga_o_limite_de_tamanho():
    f = FiltroEntrada(LimitadorTaxa(0, 0), 0, Metricas())
    assert f.aceita(b"x" * 10_000_000)


def test_payload_sem_tamanho_nao_derruba():
    f = FiltroEntrada(LimitadorTaxa(0, 0), 10, Metricas())
    assert f.aceita(None) is True


def test_aviso_no_log_sai_no_maximo_uma_vez_por_minuto(caplog):
    r = Relogio()
    f = FiltroEntrada(LimitadorTaxa(1, 1, Relogio()), 10, Metricas(), relogio=r)
    with caplog.at_level(logging.WARNING, logger="agente.entrada"):
        for _ in range(50):
            f.aceita(b"x" * 11)
        assert len(caplog.records) == 1
        r.t += 61
        f.aceita(b"x" * 11)
        assert len(caplog.records) == 2


def test_do_ambiente_padroes_e_valores():
    f = FiltroEntrada.do_ambiente({}, Metricas())
    assert (f.limitador.por_s, f.limitador.rajada, f.max_bytes) == (50, 200, 65536)
    f = FiltroEntrada.do_ambiente({"FRIGATE_MSG_POR_S": "5", "FRIGATE_MSG_RAJADA": "9",
                                   "FRIGATE_MSG_MAX_BYTES": "1000"}, Metricas())
    assert (f.limitador.por_s, f.limitador.rajada, f.max_bytes) == (5, 9, 1000)


@pytest.mark.parametrize("env", [{"FRIGATE_MSG_POR_S": "muito"}, {"FRIGATE_MSG_RAJADA": "-1"},
                                 {"FRIGATE_MSG_MAX_BYTES": "-5"}])
def test_do_ambiente_recusa_valor_ruim(env):
    with pytest.raises(ValueError):
        FiltroEntrada.do_ambiente(env, Metricas())


def evento(i):
    return {"id": f"e{i}", "ocorrido_em": f"2026-12-05T15:00:{i:02d}Z"}


def test_fila_cheia_recusa_novo_mas_aceita_repetido(tmp_path):
    f = Fila(tmp_path, maximo=2)
    assert f.adicionar(evento(1)) is not None
    assert f.adicionar(evento(2)) is not None
    assert f.adicionar(evento(3)) is None
    assert f.adicionar(evento(2)) is not None  # o mesmo evento de novo não conta como novo
    assert len(f.pendentes()) == 2


def test_fila_volta_a_aceitar_depois_de_esvaziar(tmp_path):
    f = Fila(tmp_path, maximo=1)
    f.adicionar(evento(1))
    assert f.adicionar(evento(2)) is None
    f.esvaziar(lambda e: "ok")
    assert f.adicionar(evento(2)) is not None


def test_fila_sem_maximo_nao_limita(tmp_path):
    f = Fila(tmp_path)
    assert all(f.adicionar(evento(i)) is not None for i in range(30))
