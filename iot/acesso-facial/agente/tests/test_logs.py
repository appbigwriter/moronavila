"""Logs estruturados em JSON."""
import io
import json
import logging

import pytest

from agente import logs


@pytest.fixture
def saida():
    raiz = logging.getLogger()
    antes, nivel = raiz.handlers[:], raiz.level
    yield
    raiz.handlers[:] = antes
    raiz.setLevel(nivel)


def _captura(formato="json", nivel="INFO"):
    logs.configurar(nivel, formato)
    buf = io.StringIO()
    logging.getLogger().handlers[0].setStream(buf)
    return buf


def test_linha_json_com_campos_basicos(saida):
    buf = _captura()
    logging.getLogger("agente").info("evento %s", "x")
    d = json.loads(buf.getvalue())
    assert d["msg"] == "evento x"
    assert d["nivel"] == "INFO"
    assert d["logger"] == "agente"
    assert d["ts"].endswith("+00:00")


def test_campos_extra_entram_no_json(saida):
    buf = _captura()
    logging.getLogger("agente").info("evento", extra={"evento_id": "abc", "confirmado": True})
    d = json.loads(buf.getvalue())
    assert d["evento_id"] == "abc"
    assert d["confirmado"] is True


def test_excecao_vai_no_campo_excecao_e_acentos_ficam(saida):
    buf = _captura()
    try:
        raise ValueError("falhou á")
    except ValueError:
        logging.getLogger("agente").exception("ciclo falhou")
    d = json.loads(buf.getvalue())
    assert "ValueError: falhou á" in d["excecao"]


def test_extra_que_nao_serializa_vira_texto(saida):
    buf = _captura()
    logging.getLogger("agente").info("x", extra={"obj": object()})
    assert "object" in json.loads(buf.getvalue())["obj"]


def test_uma_linha_por_registro_mesmo_com_quebra_na_mensagem(saida):
    buf = _captura()
    logging.getLogger("agente").info("a\nb")
    assert len(buf.getvalue().strip().splitlines()) == 1


def test_nivel_filtra_e_nivel_invalido_cai_em_info(saida):
    buf = _captura(nivel="WARNING")
    logging.getLogger("agente").info("não")
    logging.getLogger("agente").warning("sim")
    assert [json.loads(l)["msg"] for l in buf.getvalue().splitlines()] == ["sim"]
    logs.configurar("NADA", "json")
    assert logging.getLogger().level == logging.INFO


def test_formato_texto(saida):
    buf = _captura(formato="texto")
    logging.getLogger("agente").info("olá")
    assert buf.getvalue().strip().endswith("INFO olá")
