"""Observabilidade: saúde real do agente, idade da fila, MQTT e duração de envio nas métricas."""
import os
import socket
import urllib.error
import urllib.request

import pytest

from agente.fila import Fila
from agente.metricas import PREFIXO, Metricas, servir


def relogio(valor):
    caixa = [valor]
    return caixa, lambda: caixa[0]


def test_saude_recem_iniciado_sem_mqtt_ainda_e_ok():
    t, r = relogio(1000.0)
    m = Metricas(relogio=r)
    assert m.saude(1030.0) == (True, "ok")  # ainda dentro da tolerância de conexão


def test_saude_mqtt_fora_por_muito_tempo_e_doente():
    t, r = relogio(1000.0)
    m = Metricas(relogio=r)
    assert m.saude(1000.0 + 121) == (False, "sem conexão com o broker MQTT")
    m.definir("mqtt_conectado", 1)
    assert m.saude(1000.0 + 5000) == (True, "ok")
    m.definir("mqtt_conectado", 0)
    assert m.saude(1000.0 + 5000)[0] is False


def test_saude_sincronizacao_atrasada():
    t, r = relogio(1000.0)
    m = Metricas(relogio=r)
    m.definir("mqtt_conectado", 1)
    assert m.saude(1000.0 + 2000, sync_max_s=1800) == (False, "biblioteca de rostos sem sincronizar")
    t[0] = 1500.0
    m.agora("ultima_sincronizacao_unix")
    assert m.saude(1500.0 + 1800, sync_max_s=1800) == (True, "ok")
    assert m.saude(1500.0 + 1801, sync_max_s=1800)[0] is False
    assert m.saude(1500.0 + 99999, sync_max_s=0)[0] is True  # 0 = não confere


def test_novas_metricas_existem_com_o_tipo_certo():
    m = Metricas()
    m.definir("mqtt_conectado", 1)
    m.incrementar("mqtt_desconexoes_total")
    m.definir("fila_mais_antiga_s", 12.5)
    m.incrementar("envio_duracao_segundos_soma", 0.25)
    m.incrementar("envio_duracao_segundos_contagem")
    texto = m.texto()
    assert f"{PREFIXO}mqtt_conectado 1" in texto
    assert f"{PREFIXO}fila_mais_antiga_s 12.5" in texto
    assert f"{PREFIXO}envio_duracao_segundos_soma 0.25" in texto
    assert f"# TYPE {PREFIXO}mqtt_desconexoes_total counter" in texto
    with pytest.raises(KeyError):
        m.incrementar("mqtt_conectado")  # medidor não se incrementa


def evento(i):
    return {"id": f"e{i}", "ocorrido_em": f"2026-12-05T15:00:{i:02d}Z"}


def test_idade_do_evento_mais_antigo(tmp_path):
    f = Fila(tmp_path)
    assert f.mais_antigo_s(1000.0) == 0.0
    a = f.adicionar(evento(1))
    b = f.adicionar(evento(2))
    os.utime(a, (100.0, 100.0))
    os.utime(b, (400.0, 400.0))
    assert f.mais_antigo_s(1000.0) == 900.0
    a.unlink()
    assert f.mais_antigo_s(1000.0) == 600.0


def test_idade_nunca_negativa_com_relogio_atrasado(tmp_path):
    f = Fila(tmp_path)
    a = f.adicionar(evento(1))
    os.utime(a, (5000.0, 5000.0))
    assert f.mais_antigo_s(1000.0) == 0.0


def _porta_livre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_rota_saude_devolve_503_com_o_motivo():
    estado = [(True, "ok")]
    srv = servir(Metricas(), _porta_livre(), saude=lambda: estado[0])
    try:
        base = f"http://127.0.0.1:{srv.server_port}"
        assert urllib.request.urlopen(base + "/saude", timeout=5).read() == b"ok\n"
        estado[0] = (False, "sem conexão com o broker MQTT")
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(base + "/saude", timeout=5)
        assert e.value.code == 503
        assert e.value.read().decode() == "sem conexão com o broker MQTT\n"
    finally:
        srv.shutdown()
        srv.server_close()
