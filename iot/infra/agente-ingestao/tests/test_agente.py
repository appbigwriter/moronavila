import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agente_ingestao.__main__ import ROTA, processar  # noqa: E402
from agente_ingestao.contato import Contatos  # noqa: E402
from agente_ingestao.fila import FilaDisco  # noqa: E402
from agente_ingestao.mensagens import (  # noqa: E402
    MensagemInvalida, converter_alerta, converter_estado, converter_telemetria, separar_topico)

CHEGADA = datetime(2026, 12, 1, 0, 10, tzinfo=timezone.utc)


def test_topico():
    assert separar_topico("moronavila/energia/a1b2c3/telemetria") == ("energia", "A1B2C3", "telemetria")
    for ruim in ("moronavila/luz/A/telemetria", "x/energia/A/telemetria", "moronavila/energia/telemetria"):
        with pytest.raises(MensagemInvalida):
            separar_topico(ruim)


def test_telemetria_energia_com_ts_e_extra():
    p = {"canais": [{"canal": 1, "acumulado": 1234.567, "v": 127.4, "a": 3.42, "w": 432.0, "fp": 0.98, "lixo": 1},
                    {"canal": 2, "acumulado": 88.12}], "ts": "2026-11-30T21:05:00-03:00"}
    lote = converter_telemetria("energia", "A1B2C3", json.dumps(p), CHEGADA)
    assert lote["ts_do_dispositivo"] is True and lote["reenvio"] is False
    assert lote["leituras"][0] == {"canal": 1, "lido_em": "2026-12-01T00:05:00+00:00", "valor": 1234.567,
                                   "extra": {"v": 127.4, "a": 3.42, "w": 432.0, "fp": 0.98}}
    assert lote["leituras"][1]["extra"] == {}
    assert "dispositivo" not in lote


def test_ts_nulo_usa_a_chegada():
    lote = converter_telemetria("energia", "A", '{"canais":[{"canal":1,"acumulado":5}],"ts":null}', CHEGADA)
    assert lote["ts_do_dispositivo"] is False
    assert lote["leituras"][0]["lido_em"] == CHEGADA.isoformat()


def test_ts_sem_fuso_ou_ilegivel_usa_a_chegada():
    for ts in ("2026-11-30T21:05:00", "ontem", 123):
        p = {"canais": [{"canal": 1, "acumulado": 1}], "ts": ts}
        assert converter_telemetria("energia", "A", json.dumps(p), CHEGADA)["ts_do_dispositivo"] is False


def test_canais_invalidos_sao_descartados():
    p = {"canais": [{"canal": 1, "acumulado": -1}, {"canal": 2}, {"canal": "3", "acumulado": 1},
                    {"canal": True, "acumulado": 1}, {"canal": 4, "acumulado": "9"}, {"canal": 5, "acumulado": 7}, 3]}
    lote = converter_telemetria("energia", "A", json.dumps(p), CHEGADA)
    assert [x["canal"] for x in lote["leituras"]] == [5]


def test_nan_e_descartado():
    lote = converter_telemetria("energia", "A", '{"canais":[{"canal":1,"acumulado":NaN},{"canal":2,"acumulado":0}]}', CHEGADA)
    assert [x["canal"] for x in lote["leituras"]] == [2]


def test_reenvio_da_placa():
    lote = converter_telemetria("energia", "A", '{"canais":[],"reenvio":true}', CHEGADA)
    assert lote["reenvio"] is True and lote["leituras"] == []


def test_telemetria_agua_cabecalho_e_extra():
    p = {"id": "A1B2C3", "ts": "2026-11-30T21:05:00-03:00", "bateria_v": 4.08, "rssi": -61, "energia": True,
         "canais": [{"canal": 1, "acumulado": 15342.0, "pulsos": 568073, "pulsos_por_litro": 37.027,
                     "vazao_lpm": 0.0, "vazamento": False}]}
    lote = converter_telemetria("agua-consumo", "A1B2C3", json.dumps(p), CHEGADA)
    assert lote["dispositivo"] == {"bateria_v": 4.08, "rssi": -61, "energia": True}
    assert lote["leituras"][0]["extra"]["vazamento"] is False
    assert lote["leituras"][0]["extra"]["pulsos"] == 568073


def test_json_ruim():
    for ruim in (b"{", b"[1]", b'{"x":1}'):
        with pytest.raises(MensagemInvalida):
            converter_telemetria("energia", "A", ruim, CHEGADA)


def test_estado():
    assert converter_estado("energia", "A", b" Online\n")["estado"] == "online"
    with pytest.raises(MensagemInvalida):
        converter_estado("energia", "A", b"talvez")


def test_alerta_agua():
    p = {"tipo": "vazamento", "canal": 3, "intervalos_seguidos": 6, "intervalo_min": 10, "acumulado": 20155.0,
         "ts": "2026-12-01T01:00:00-03:00"}
    a = converter_alerta("agua-consumo", "A", json.dumps(p), CHEGADA)["alerta"]
    assert a["canal"] == 3 and a["inicio"] == "2026-12-01T04:00:00+00:00" and a["acumulado"] == 20155.0
    with pytest.raises(MensagemInvalida):
        converter_alerta("energia", "A", json.dumps(p), CHEGADA)
    with pytest.raises(MensagemInvalida):
        converter_alerta("agua-consumo", "A", '{"tipo":"outro","canal":1}', CHEGADA)


def test_fila_persiste_ordem_e_para_na_falha(tmp_path):
    f = FilaDisco(tmp_path / "q.jsonl")
    for i in range(3):
        f.empilhar("/r", {"i": i})
    assert len(FilaDisco(tmp_path / "q.jsonl")) == 3  # sobreviveu ao "reinício"
    vistos = []
    assert f.drenar(lambda r, c: vistos.append(c["i"]) or c["i"] < 1) == 1
    assert vistos == [0, 1] and [i["corpo"]["i"] for i in f.itens] == [1, 2]
    assert len(FilaDisco(tmp_path / "q.jsonl")) == 2


def test_fila_ignora_linha_truncada_e_respeita_limite(tmp_path):
    arq = tmp_path / "q.jsonl"
    arq.write_text('{"rota":"/r","corpo":{"i":0}}\n{"rota":"/r","cor', encoding="utf8")
    f = FilaDisco(arq, limite=2)
    assert len(f) == 1
    for i in range(1, 4):
        f.empilhar("/r", {"i": i})
    assert [x["corpo"]["i"] for x in f.itens] == [2, 3]


def test_contatos_alerta_uma_vez_por_queda():
    c = Contatos(limite_s=3600)
    c.visto("energia", "A", 0)
    c.visto("energia", "B", 3000)
    assert c.sem_contato(3600) == []
    assert c.sem_contato(3700) == [("energia", "A")]
    assert c.sem_contato(3800) == []               # já avisada
    assert c.visto("energia", "A", 4000) is True   # voltou: o alerta fecha
    assert c.sem_contato(8000) == [("energia", "A"), ("energia", "B")]


def test_processar_empilha_e_ignora_invalidas(tmp_path):
    f, c = FilaDisco(tmp_path / "q.jsonl"), Contatos()
    processar("moronavila/energia/AAAAAA/telemetria", b'{"canais":[{"canal":1,"acumulado":2}]}', CHEGADA, f, c)
    processar("moronavila/energia/AAAAAA/telemetria", b"lixo", CHEGADA, f, c)
    processar("moronavila/energia/AAAAAA/cmd", b'{"cmd":"publicar"}', CHEGADA, f, c)
    processar("moronavila/energia/AAAAAA/estado", b"offline", CHEGADA, f, c)
    assert len(f) == 2 and f.itens[0]["rota"] == ROTA
    assert ("energia", "AAAAAA") in c.ultimo
