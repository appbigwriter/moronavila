"""Validação da configuração, token nas métricas e máscara de segredos nos logs."""
import io
import json
import logging
import urllib.error
import urllib.request

import pytest

from agente import configuracao, logs
from agente.metricas import Metricas, servir

BOM = {
    "SISTEMA_URL": "https://casa.exemplo.com.br",
    "SECURITY_AGENT_TOKEN": "t" * 32,
    "MQTT_USUARIO": "agente-acesso",
    "MQTT_SENHA": "senha-longa-do-mqtt",
    "FRIGATE_ROSTOS_LISTAR": "/api/faces",
    "FRIGATE_ROSTOS_ADICIONAR": "/api/faces/{nome}",
    "FRIGATE_ROSTOS_REMOVER": "/api/faces/{nome}",
}


def com(**mudancas):
    e = dict(BOM)
    for k, v in mudancas.items():
        if v is None:
            e.pop(k, None)
        else:
            e[k] = v
    return e


def algum(lista, trecho):
    return any(trecho in x for x in lista)


# ---------------------------------------------------------------- configuração
def test_configuracao_boa_passa_sem_erro_nem_aviso():
    assert configuracao.verificar(BOM) == ([], [])


@pytest.mark.parametrize("env,trecho", [
    (com(SISTEMA_URL=None), "SISTEMA_URL"),
    (com(SISTEMA_URL="https://SEU-DOMINIO-DO-SISTEMA"), "exemplo"),
    (com(SISTEMA_URL="ftp://x.com"), "não é uma URL"),
    (com(SISTEMA_URL="casa.exemplo.com.br"), "não é uma URL"),
    (com(SISTEMA_URL="http://casa.exemplo.com.br"), "https"),
    (com(SISTEMA_URL="http://192.168.1.10:3000"), "https"),
    (com(SECURITY_AGENT_TOKEN="TROCAR"), "TOKEN"),
    (com(SECURITY_AGENT_TOKEN=None), "TOKEN"),
    (com(SECURITY_AGENT_TOKEN="curto"), "menos de 16"),
    (com(MQTT_SENHA="TROCAR"), "MQTT_SENHA"),
    (com(MQTT_SENHA=""), "MQTT_SENHA"),
    (com(MQTT_PORTA="mqtt"), "MQTT_PORTA"),
    (com(MQTT_PORTA="70000"), "MQTT_PORTA"),
    (com(SINCRONIZAR_A_CADA_S="1"), "SINCRONIZAR_A_CADA_S"),
    (com(FILA_MAX="-3"), "FILA_MAX"),
    (com(METRICAS_PORTA="9100", METRICAS_HOST="0.0.0.0"), "METRICAS_TOKEN"),
    (com(METRICAS_PORTA="9100", METRICAS_HOST="0.0.0.0", METRICAS_TOKEN="curto"), "menos de 16"),
])
def test_configuracao_ruim_e_recusada(env, trecho):
    erros, _ = configuracao.verificar(env)
    assert algum(erros, trecho), erros


def test_http_so_vale_na_propria_maquina_e_avisa():
    for host in ("http://localhost:3000", "http://127.0.0.1:3000"):
        erros, avisos = configuracao.verificar(com(SISTEMA_URL=host))
        assert erros == []
        assert algum(avisos, "http")


def test_metricas_fora_do_loopback_com_token_passa():
    env = com(METRICAS_PORTA="9100", METRICAS_HOST="0.0.0.0", METRICAS_TOKEN="m" * 20)
    assert configuracao.verificar(env)[0] == []
    # porta 0 = desligado: o host não importa
    assert configuracao.verificar(com(METRICAS_PORTA="0", METRICAS_HOST="0.0.0.0"))[0] == []


def test_avisos_sem_usuario_mqtt_gravador_e_log():
    erros, avisos = configuracao.verificar(com(MQTT_USUARIO=None, MQTT_SENHA=None, FRIGATE_ROSTOS_LISTAR=None,
                                               LOG_NIVEL="FALAR", LOG_FORMATO="xml"))
    assert erros == []
    assert algum(avisos, "MQTT sem usuário")
    assert algum(avisos, "FRIGATE_ROSTOS_LISTAR")
    assert algum(avisos, "LOG_NIVEL")
    assert algum(avisos, "LOG_FORMATO")


def test_gravador_em_arquivos_nao_avisa_da_api_do_frigate():
    _, avisos = configuracao.verificar(com(GRAVADOR="arquivos", FRIGATE_ROSTOS_LISTAR=None))
    assert not algum(avisos, "API de rostos")


def test_ler_env_do_exemplo_do_projeto():
    from pathlib import Path
    exemplo = Path(__file__).resolve().parent.parent / "agente.exemplo.env"
    env = configuracao.ler_env(exemplo.read_text(encoding="utf-8"))
    assert env["SECURITY_AGENT_TOKEN"] == "TROCAR"
    erros, _ = configuracao.verificar(env)
    # o exemplo não pode passar: tem de ser preenchido antes de subir
    assert algum(erros, "SISTEMA_URL") and algum(erros, "TOKEN") and algum(erros, "MQTT_SENHA")


def test_ler_env_aspas_comentarios_e_linhas_soltas():
    env = configuracao.ler_env('# c\nA=1\n  B = "dois" \nsem igual\n\nC=\'três\'\n')
    assert env == {"A": "1", "B": "dois", "C": "três"}


def test_cli_codigos_de_saida(tmp_path, capsys):
    ok = tmp_path / "ok.env"
    ok.write_text("\n".join(f"{k}={v}" for k, v in BOM.items()), encoding="utf-8")
    ruim = tmp_path / "ruim.env"
    ruim.write_text("SISTEMA_URL=http://x.com\n", encoding="utf-8")
    assert configuracao.main([str(ok)]) == 0
    assert configuracao.main([str(ruim)]) == 1
    assert "ERRO" in capsys.readouterr().out
    assert configuracao.main([str(tmp_path / "nao.env")]) == 2
    assert configuracao.main([]) == 2


# ---------------------------------------------------------------- métricas com token
def _porta_livre():
    import socket

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _get(url, cabecalhos=None, metodo="GET"):
    req = urllib.request.Request(url, headers=cabecalhos or {}, method=metodo)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, ""


@pytest.fixture
def servidor_com_token():
    srv = servir(Metricas(), _porta_livre(), "127.0.0.1", token="segredo-das-metricas")
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()
    srv.server_close()


def test_metricas_exigem_o_token(servidor_com_token):
    u = servidor_com_token
    assert _get(u + "/metricas")[0] == 401
    assert _get(u + "/metricas", {"Authorization": "Bearer errado"})[0] == 401
    assert _get(u + "/metricas", {"Authorization": "segredo-das-metricas"})[0] == 401  # sem "Bearer"
    codigo, corpo = _get(u + "/metricas", {"Authorization": "Bearer segredo-das-metricas"})
    assert codigo == 200 and "acesso_facial_" in corpo


def test_saude_continua_aberta_e_so_get_existe(servidor_com_token):
    u = servidor_com_token
    assert _get(u + "/saude") == (200, "ok\n")
    assert _get(u + "/metricas", metodo="HEAD")[0] in (401, 501)
    for metodo in ("POST", "PUT", "DELETE", "PATCH"):
        assert _get(u + "/metricas", {"Authorization": "Bearer segredo-das-metricas"}, metodo)[0] == 405


def test_sem_token_configurado_continua_aberta():
    srv = servir(Metricas(), _porta_livre(), "127.0.0.1")
    try:
        assert _get(f"http://127.0.0.1:{srv.server_port}/metricas")[0] == 200
    finally:
        srv.shutdown()
        srv.server_close()


# ---------------------------------------------------------------- máscara nos logs
@pytest.fixture
def raiz():
    r = logging.getLogger()
    antes, nivel = r.handlers[:], r.level
    yield r
    r.handlers[:] = antes
    r.setLevel(nivel)


def _captura(formato, segredos):
    logs.configurar("INFO", formato, segredos)
    buf = io.StringIO()
    logging.getLogger().handlers[0].setStream(buf)
    return buf


@pytest.mark.parametrize("formato", ["json", "texto"])
def test_token_e_senha_nao_aparecem_no_log(raiz, formato):
    buf = _captura(formato, ["token-secreto-1234", "senha-mqtt-xyz"])
    log = logging.getLogger("agente.teste")
    log.info("falhou com token-secreto-1234 e Authorization: Bearer abc.DEF-123_x")
    log.warning("campo extra", extra={"cabecalho": "Bearer outroToken9999", "s": "senha-mqtt-xyz"})
    try:
        raise RuntimeError("erro com senha-mqtt-xyz")
    except RuntimeError:
        log.exception("traceback")
    saida = buf.getvalue()
    for segredo in ("token-secreto-1234", "senha-mqtt-xyz", "abc.DEF-123_x", "outroToken9999"):
        assert segredo not in saida, segredo
    assert "***" in saida
    if formato == "json":
        for linha in saida.splitlines():
            json.loads(linha)  # a máscara não quebra o JSON


def test_segredo_curto_ou_vazio_nao_mascara_texto_comum(raiz):
    buf = _captura("texto", ["", "ab", None or ""])
    logging.getLogger("x").info("abertura de abril")
    assert "abertura de abril" in buf.getvalue()


def test_segredo_maior_e_mascarado_antes_do_que_ele_contem(raiz):
    buf = _captura("texto", ["segredo123", "segredo123456"])
    logging.getLogger("x").info("valor segredo123456 fim")
    assert "456" not in buf.getvalue()
