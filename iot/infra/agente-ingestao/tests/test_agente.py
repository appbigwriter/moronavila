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


# ---------------------------------------------------------------- batch 2: backoff, borda, rota local
import threading  # noqa: E402

from agente_ingestao.__main__ import ciclo_envio  # noqa: E402
from agente_ingestao.backoff import Backoff  # noqa: E402
from agente_ingestao.banco_memoria import BancoEmMemoria, CorpoInvalido  # noqa: E402
from agente_ingestao.envio import enviar  # noqa: E402
from agente_ingestao.rota_local import criar_servidor  # noqa: E402


def test_backoff_dobra_ate_o_teto_e_zera():
    b = Backoff(5, 30, 2)
    assert b.pode_tentar(0)
    esperas = []
    for t in (0, 5, 15, 35):
        b.falhou(t)
        esperas.append(b.espera_s)
    assert esperas == [5, 10, 20, 30]  # teto de 30
    assert not b.pode_tentar(40) and b.pode_tentar(65)
    b.deu_certo()
    assert b.pode_tentar(0) and b.espera_s == 0
    with pytest.raises(ValueError):
        Backoff(10, 5)


def test_ciclo_envio_respeita_a_espera_e_recupera(tmp_path):
    fila, b = FilaDisco(tmp_path / "f.jsonl"), Backoff(5, 60)
    fila.empilhar("/r", {"n": 1})
    chamadas = []

    def fora(rota, corpo):
        chamadas.append(corpo)
        return False

    assert ciclo_envio(fila, fora, b, 100) == 0 and len(chamadas) == 1
    assert ciclo_envio(fila, fora, b, 102) == 0 and len(chamadas) == 1  # ainda esperando
    assert ciclo_envio(fila, fora, b, 105) == 0 and len(chamadas) == 2  # tentou de novo
    assert b.espera_s == 10
    assert ciclo_envio(fila, lambda r, c: True, b, 115) == 1 and len(fila) == 0
    assert b.espera_s == 0


def test_ciclo_envio_com_progresso_nao_cresce_a_espera(tmp_path):
    fila, b = FilaDisco(tmp_path / "f.jsonl"), Backoff(5, 60)
    for i in range(3):
        fila.empilhar("/r", {"n": i})
    n = ciclo_envio(fila, lambda r, c: c["n"] < 1, b, 0)  # aceita só o primeiro
    assert n == 1 and len(fila) == 2 and b.espera_s == 5


def test_fila_ignora_tmp_orfao_e_linhas_que_sao_json_mas_nao_itens(tmp_path):
    arq = tmp_path / "f.jsonl"
    boa = json.dumps({"rota": "/r", "corpo": {"a": 1}})
    arq.write_text(boa + "\n12\n[1]\n{\"rota\":1}\n" + boa[:10], encoding="utf8")
    (tmp_path / "f.tmp").write_text("lixo de gravação interrompida", encoding="utf8")
    fila = FilaDisco(arq)
    assert len(fila) == 1
    assert fila.drenar(lambda r, c: True) == 1


def test_fila_no_limite_descarta_os_mais_antigos(tmp_path):
    fila = FilaDisco(tmp_path / "f.jsonl", limite=3)
    for i in range(5):
        fila.empilhar("/r", {"n": i})
    assert [i["corpo"]["n"] for i in FilaDisco(tmp_path / "f.jsonl").itens] == [2, 3, 4]


def test_contador_enorme_e_rejeitado_pelo_banco_e_nao_trava_a_conversao():
    lote = converter_telemetria("agua-consumo", "AA", '{"canais":[{"canal":1,"acumulado":1e12}]}', CHEGADA)
    assert lote["leituras"][0]["valor"] == 1e12  # o agente repassa; quem valida é o banco
    banco = BancoEmMemoria({("AA", 1): "p1"})
    with pytest.raises(CorpoInvalido):
        banco.aplicar("/api/iot/leituras", lote)
    assert not banco.readings


def test_banco_idempotente_lote_invalido_nao_grava_nada_e_canal_sem_ponto():
    banco = BancoEmMemoria({("A1", 1): "p1"})
    ok = {"servico": "energia", "codigo": "a1", "leituras": [
        {"canal": 1, "lido_em": "2026-12-01T00:05:00-03:00", "valor": 10.12345, "extra": {"v": 127}},
        {"canal": 9, "lido_em": "2026-12-01T00:05:00+00:00", "valor": 1}]}
    r = banco.aplicar("/api/iot/leituras", ok)
    assert (r["novas"], r["sem_ponto"]) == (1, 1) and ("A1", 9) in banco.canais_sem_ponto
    assert banco.readings[("p1", "2026-12-01T03:05:00+00:00")]["valor_acumulado"] == 10.123
    assert banco.aplicar("/api/iot/leituras", ok)["repetidas"] == 1 and len(banco.readings) == 1
    ruim = {"servico": "energia", "codigo": "A1", "leituras": [
        {"canal": 1, "lido_em": "2026-12-02T00:00:00+00:00", "valor": 1},
        {"canal": 1, "lido_em": "2026-12-03T00:00:00", "valor": 1}]}  # sem fuso
    with pytest.raises(CorpoInvalido):
        banco.aplicar("/api/iot/leituras", ruim)
    assert len(banco.readings) == 1


def test_banco_estado_alerta_e_dispositivo():
    banco = BancoEmMemoria({("AA", 2): "p2"})
    banco.aplicar("/api/iot/leituras", {"servico": "agua-consumo", "codigo": "AA", "estado": "offline"})
    assert banco.devices["AA"]["estado"] == "offline" and "ultimo_contato" not in banco.devices["AA"]
    banco.aplicar("/api/iot/leituras", {"servico": "agua-consumo", "codigo": "AA", "estado": "online"})
    assert "ultimo_contato" in banco.devices["AA"]
    banco.aplicar("/api/iot/leituras", {"servico": "agua-consumo", "codigo": "AA",
                                        "alerta": {"tipo": "vazamento", "canal": 2, "inicio": "x"}})
    assert banco.alertas[0]["point_id"] == "p2"
    for ruim in ({"servico": "x", "codigo": "AA", "estado": "talvez"}, {"servico": "x", "codigo": "AA"},
                 {"servico": "x", "codigo": "AA", "alerta": {"tipo": "outro", "canal": 1}}, {"codigo": "AA"}):
        with pytest.raises(CorpoInvalido):
            banco.aplicar("/api/iot/leituras", ruim)


@pytest.fixture()
def rota():
    banco = BancoEmMemoria({("A1B2C3", 1): "p1"})
    srv = criar_servidor("segredo", banco)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", banco
    srv.shutdown()
    srv.server_close()


def test_rota_local_aceita_e_agente_envia_ponta_a_ponta(rota, tmp_path):
    url, banco = rota
    fila, contatos = FilaDisco(tmp_path / "f.jsonl"), Contatos()
    msg = {"canais": [{"canal": 1, "acumulado": 42.5, "v": 127}], "ts": "2026-12-01T00:05:00+00:00"}
    processar("moronavila/energia/a1b2c3/telemetria", json.dumps(msg).encode(), CHEGADA, fila, contatos)
    assert fila.drenar(lambda r, c: enviar(url, "segredo", r, c)) == 1
    assert len(banco.readings) == 1 and banco.devices["A1B2C3"]["estado"] == "online"
    # reenvio do mesmo lote não duplica
    processar("moronavila/energia/a1b2c3/telemetria", json.dumps(msg).encode(), CHEGADA, fila, contatos)
    assert fila.drenar(lambda r, c: enviar(url, "segredo", r, c)) == 1
    assert len(banco.readings) == 1


def test_rota_local_token_errado_422_e_servidor_fora(rota, tmp_path):
    url, banco = rota
    corpo = {"servico": "energia", "codigo": "A1B2C3", "leituras": []}
    # token errado: 401 é 4xx, o envio tira o lote da fila (True) e nada é gravado
    assert enviar(url, "errado", "/api/iot/leituras", corpo) is True and not banco.devices
    # corpo inválido: 422 também descartado
    assert enviar(url, "segredo", "/api/iot/leituras", {"servico": "energia"}) is True
    # servidor fora: o item fica na fila
    assert enviar("http://127.0.0.1:1", "segredo", "/api/iot/leituras", corpo, timeout=1) is False


def test_rota_local_sem_contato_e_estado(rota):
    url, banco = rota
    assert enviar(url, "segredo", "/api/iot/sem-contato", {"servico": "energia", "codigo": "a1b2c3"})
    assert banco.sem_contato == [("energia", "A1B2C3")]
