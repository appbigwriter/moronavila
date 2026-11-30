from pathlib import Path

import pytest

from leitor_tuya import config
from leitor_tuya.tuya import ErroLeitura, Leitor, converter

from conftest import DPS_TESTE, SEM_RESPOSTA, AparelhoFalso, resposta

RAIZ = Path(__file__).resolve().parents[1]


def test_conversao_com_escalas():
    l = converter(resposta(123456, w=4320, a=3420, v=1274)["dps"], DPS_TESTE)
    assert l.energia_wh == 1_234_560  # 1234,56 kWh
    assert l.potencia_w == 432.0
    assert l.corrente_a == 3.42
    assert l.tensao_v == 127.4


def test_grandezas_opcionais_ausentes():
    l = converter(resposta(5)["dps"], DPS_TESTE)
    assert l.energia_wh == 50 and l.potencia_w is None and l.tensao_v is None


def test_sem_dp_de_energia_e_erro():
    with pytest.raises(ErroLeitura):
        converter({"outro": 1}, DPS_TESTE)
    with pytest.raises(ErroLeitura):
        converter({"dp_energia_teste": "abc"}, DPS_TESTE)
    with pytest.raises(ErroLeitura):
        converter({"dp_energia_teste": -1}, DPS_TESTE)


def test_leitor_reconecta_depois_de_falha(cfg):
    criados = []

    def fabrica(d):
        a = AparelhoFalso([SEM_RESPOSTA] if not criados else [resposta(100)])
        criados.append(a)
        return a

    leitor = Leitor(DPS_TESTE, [18, 19], fabrica)
    d = cfg.disjuntores[0]
    with pytest.raises(ErroLeitura):
        leitor.ler(d)
    assert leitor.ler(d).energia_wh == 1000
    assert len(criados) == 2
    assert criados[1].pedidos_update == [[18, 19]]


def test_config_exemplo_nao_inicia_sem_os_dps(tmp_path):
    # o exemplo tem os DPs em branco ("a confirmar com o aparelho"): precisa recusar
    with pytest.raises(config.ConfigInvalida) as e:
        config.carregar(RAIZ / "config.exemplo.toml")
    assert "energia" in str(e.value)
    assert "tipo_energia" in str(e.value)


def test_config_preenchida_carrega(tmp_path):
    texto = (RAIZ / "config.exemplo.toml").read_text(encoding="utf8")
    texto = texto.replace('tipo_energia = ""', 'tipo_energia = "total"')
    texto = texto.replace('[aparelho.dps.energia]\ndp = ""        # a confirmar com o aparelho\nescala = ""',
                          '[aparelho.dps.energia]\ndp = "dp_teste"\nescala = 2')
    arq = tmp_path / "c.toml"
    arq.write_text(texto, encoding="utf8")
    cfg = config.carregar(arq)
    assert cfg.dps["energia"].dp == "dp_teste" and cfg.dps["energia"].escala == 2
    assert not cfg.dps["potencia"].definido
    assert cfg.disjuntores[0].medidor == "quadro1"


def test_canal_repetido_e_recusado(cfg):
    cfg.disjuntores.append(config.Disjuntor("quadro1", 1, "dev-x", "10.0.0.9", "k"))
    with pytest.raises(config.ConfigInvalida):
        config.validar(cfg)
