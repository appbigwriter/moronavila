"""Política de nova tentativa configurável."""
import pytest

from agente.retry import PoliticaRetry


def sem_jitter(**kw):
    return PoliticaRetry(jitter=0, **kw)


def test_espera_dobra_a_cada_falha_ate_o_teto():
    p = sem_jitter(base_s=5, maximo_s=60, fator=2)
    assert [p.espera(n) for n in range(0, 7)] == [0, 5, 10, 20, 40, 60, 60]


def test_falhou_marca_a_proxima_tentativa_e_sucesso_zera():
    p = sem_jitter(base_s=5, maximo_s=300, fator=2)
    assert p.pode_tentar(0)
    assert p.falhou(100.0) == 5
    assert not p.pode_tentar(104.9)
    assert p.pode_tentar(105.0)
    assert p.falhou(105.0) == 10
    assert p.falhas == 2
    p.sucesso()
    assert p.falhas == 0 and p.pode_tentar(0)
    assert p.falhou(200.0) == 5


def test_fator_um_mantem_espera_fixa():
    p = sem_jitter(base_s=7, maximo_s=7, fator=1)
    assert [p.falhou(0.0) for _ in range(4)] == [7, 7, 7, 7]


def test_jitter_soma_ate_a_fracao_e_nunca_passa_do_teto():
    p = PoliticaRetry(base_s=10, maximo_s=100, fator=2, jitter=0.5, sorteio=lambda: 1.0)
    assert p.falhou(0.0) == 15.0
    assert p.falhou(0.0) == 30.0
    for _ in range(10):
        e = p.falhou(0.0)
    assert e == 100.0  # 1,5 x 160 passaria do teto


@pytest.mark.parametrize("kw", [
    dict(base_s=0), dict(base_s=-1), dict(base_s=10, maximo_s=5), dict(fator=0.5),
    dict(jitter=-0.1), dict(jitter=1.5),
])
def test_valores_invalidos_sao_recusados(kw):
    with pytest.raises(ValueError):
        PoliticaRetry(**kw)


def test_do_ambiente_usa_padrao_e_le_variaveis():
    p = PoliticaRetry.do_ambiente({}, "ENVIO")
    assert (p.base_s, p.maximo_s, p.fator, p.jitter) == (5, 300, 2, 0.1)
    env = {"ENVIO_BASE_S": "2", "ENVIO_MAX_S": "30", "ENVIO_FATOR": "3", "ENVIO_JITTER": "0", "SYNC_BASE_S": "99"}
    p = PoliticaRetry.do_ambiente(env, "ENVIO")
    assert (p.base_s, p.maximo_s, p.fator, p.jitter) == (2, 30, 3, 0)
    p = PoliticaRetry.do_ambiente({}, "SYNC", base_s=30, maximo_s=600)
    assert (p.base_s, p.maximo_s) == (30, 600)
    assert PoliticaRetry.do_ambiente({"ENVIO_BASE_S": ""}, "ENVIO").base_s == 5


def test_do_ambiente_recusa_texto_e_valores_fora_da_faixa():
    with pytest.raises(ValueError, match="ENVIO_BASE_S"):
        PoliticaRetry.do_ambiente({"ENVIO_BASE_S": "rápido"}, "ENVIO")
    with pytest.raises(ValueError):
        PoliticaRetry.do_ambiente({"ENVIO_FATOR": "0.5"}, "ENVIO")
