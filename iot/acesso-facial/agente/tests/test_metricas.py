"""Métricas básicas do agente."""
import threading
import urllib.error
import urllib.request

import pytest

from agente.metricas import PREFIXO, Metricas, servir


def test_contadores_e_medidores():
    t = [1000.0]
    m = Metricas(relogio=lambda: t[0])
    assert m.valor("iniciado_unix") == 1000.0
    m.incrementar("eventos_criados_total")
    m.incrementar("eventos_criados_total", 2)
    m.definir("fila_pendentes", 4)
    t[0] = 1234.0
    m.agora("ultimo_envio_ok_unix")
    assert m.valor("eventos_criados_total") == 3
    assert m.valor("fila_pendentes") == 4
    assert m.valor("ultimo_envio_ok_unix") == 1234.0


def test_nome_desconhecido_ou_tipo_trocado_da_erro():
    m = Metricas()
    with pytest.raises(KeyError):
        m.incrementar("nao_existe")
    with pytest.raises(KeyError):
        m.incrementar("fila_pendentes")      # medidor não se incrementa
    with pytest.raises(KeyError):
        m.definir("eventos_criados_total", 1)  # contador não se define


def test_texto_no_formato_prometheus():
    m = Metricas(relogio=lambda: 50.0)
    m.incrementar("envios_ok_total", 7)
    linhas = m.texto().splitlines()
    assert f"# TYPE {PREFIXO}envios_ok_total counter" in linhas
    assert f"{PREFIXO}envios_ok_total 7" in linhas
    assert f"# TYPE {PREFIXO}fila_pendentes gauge" in linhas
    assert f"{PREFIXO}iniciado_unix 50" in linhas
    assert m.texto().endswith("\n")


def test_contagem_em_varias_threads_nao_perde_incrementos():
    m = Metricas()

    def trabalho():
        for _ in range(1000):
            m.incrementar("mensagens_frigate_total")

    ts = [threading.Thread(target=trabalho) for _ in range(8)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert m.valor("mensagens_frigate_total") == 8000


def test_servidor_http_metricas_saude_e_404():
    m = Metricas()
    m.incrementar("envios_adiados_total", 2)
    assert servir(m, 0) is None
    srv = servir(m, 0 or _porta_livre())
    try:
        base = f"http://127.0.0.1:{srv.server_port}"
        corpo = urllib.request.urlopen(base + "/metricas", timeout=5).read().decode()
        assert f"{PREFIXO}envios_adiados_total 2" in corpo
        assert urllib.request.urlopen(base + "/saude", timeout=5).read() == b"ok\n"
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(base + "/outra", timeout=5)
        assert e.value.code == 404
    finally:
        srv.shutdown()
        srv.server_close()


def _porta_livre():
    import socket

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]
