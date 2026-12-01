"""Adaptador de rostos do Frigate contra um servidor HTTP falso em 127.0.0.1.

Nada aqui fala com um Frigate de verdade: o servidor só registra o que recebeu.
"""
import json
import threading
import urllib.error
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import unquote

import pytest

from agente.biblioteca import Biblioteca
from agente.gravador import (AdaptadorNaoConfigurado, FrigateRostosAConfirmar, GravadorEmArquivos,
                             corpo_multipart, nomes_da_resposta)
from agente.modelos import Pessoa, nome_rosto_valido, pessoa_de_nome_rosto
from agente.sistema import Sistema


class FrigateFalso:
    """Guarda as chamadas e responde conforme `respostas[(metodo, caminho)]`."""

    def __init__(self):
        self.chamadas = []
        self.respostas = {}
        dono = self

        class H(BaseHTTPRequestHandler):
            def _tratar(self):
                n = int(self.headers.get("Content-Length") or 0)
                corpo = self.rfile.read(n) if n else b""
                dono.chamadas.append((self.command, self.path, dict(self.headers), corpo))
                codigo, dados = dono.respostas.get((self.command, self.path), (200, {}))
                self.send_response(codigo)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps(dados).encode())

            do_GET = do_POST = do_DELETE = _tratar

            def log_message(self, *a):
                pass

        self.srv = HTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_port}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def parar(self):
        self.srv.shutdown()
        self.srv.server_close()


@pytest.fixture
def frigate():
    f = FrigateFalso()
    yield f
    f.parar()


def adaptador(frigate, **kw):
    return FrigateRostosAConfirmar(frigate.url, "/api/faces", "/api/faces/{nome}/register",
                                   "/api/faces/{nome}/delete", timeout=5, **kw)


# ---------- configuração ----------

def test_sem_rotas_configuradas_recusa_subir():
    with pytest.raises(AdaptadorNaoConfigurado):
        FrigateRostosAConfirmar("http://x", "", "/a", "/r")


def test_metodo_de_remocao_e_campo_invalidos_sao_recusados():
    with pytest.raises(AdaptadorNaoConfigurado):
        FrigateRostosAConfirmar("http://x", "/l", "/a", "/r", metodo_remover="PATCH")
    with pytest.raises(AdaptadorNaoConfigurado):
        FrigateRostosAConfirmar("http://x", "/l", "/a", "/r", campo_arquivo='f"; x="')


# ---------- listar: formas de resposta ----------

@pytest.mark.parametrize("corpo, esperado", [
    ({"residente_ana": [], "visitante_vi": []}, {"residente_ana", "visitante_vi"}),
    (["residente_ana", "visitante_vi"], {"residente_ana", "visitante_vi"}),
    ([{"name": "residente_ana"}, {"nome": "visitante_vi"}], {"residente_ana", "visitante_vi"}),
    ({"faces": {"residente_ana": 3}}, {"residente_ana"}),
    ({"rostos": ["residente_ana"]}, {"residente_ana"}),
    ({}, set()),
    ([], set()),
])
def test_nomes_da_resposta(corpo, esperado):
    assert nomes_da_resposta(corpo) == esperado


@pytest.mark.parametrize("corpo", ["texto", 3, None, [1, 2], [{"id": 1}]])
def test_nomes_da_resposta_desconhecida_levanta(corpo):
    with pytest.raises(ValueError):
        nomes_da_resposta(corpo)


def test_listar_le_do_servidor(frigate):
    frigate.respostas[("GET", "/api/faces")] = (200, {"residente_ana": [], "zelador": []})
    assert adaptador(frigate).listar() == {"residente_ana", "zelador"}


# ---------- adicionar e remover ----------

def test_adicionar_envia_multipart_com_campo_e_nome_codificado(frigate):
    adaptador(frigate, campo_arquivo="imagem").adicionar("residente_ana", b"\xff\xd8JPEG")
    metodo, caminho, cab, corpo = frigate.chamadas[0]
    assert metodo == "POST" and caminho == "/api/faces/residente_ana/register"
    assert cab["Content-Type"].startswith("multipart/form-data; boundary=")
    assert b'name="imagem"; filename="residente_ana.jpg"' in corpo
    assert b"\xff\xd8JPEG" in corpo and corpo.rstrip().endswith(b"--")


def test_remover_por_post_ou_delete(frigate):
    adaptador(frigate).remover("visitante_vi")
    adaptador(frigate, metodo_remover="delete").remover("visitante_vi")
    assert [(c[0], c[1]) for c in frigate.chamadas] == [
        ("POST", "/api/faces/visitante_vi/delete"), ("DELETE", "/api/faces/visitante_vi/delete")]


def test_erro_http_do_frigate_sobe_para_a_biblioteca(frigate):
    frigate.respostas[("POST", "/api/faces/residente_ana/register")] = (500, {"erro": "x"})
    with pytest.raises(urllib.error.HTTPError):
        adaptador(frigate).adicionar("residente_ana", b"x")


@pytest.mark.parametrize("nome", ["../etc/passwd", 'residente_a"b', "residente_a\r\nX: y", "residente_",
                                  "residente_a b", "", "residente_/x", "x" * 80])
def test_nome_perigoso_nunca_chega_ao_frigate(frigate, nome):
    ad = adaptador(frigate)
    with pytest.raises(ValueError):
        ad.adicionar(nome, b"x")
    with pytest.raises(ValueError):
        ad.remover(nome)
    assert frigate.chamadas == []


def test_biblioteca_com_o_adaptador_conta_falha_e_segue(frigate):
    frigate.respostas[("GET", "/api/faces")] = (200, {})
    frigate.respostas[("POST", "/api/faces/residente_a/register")] = (500, {})
    ad = adaptador(frigate)
    pessoas = [Pessoa("a", "residente", foto_hash="h"), Pessoa("b", "residente", foto_hash="h")]
    import tempfile, pathlib
    with tempfile.TemporaryDirectory() as d:
        c = Biblioteca(ad, pathlib.Path(d) / "estado.json").sincronizar(pessoas, lambda i: b"jpg")
    assert c == {"adicionadas": 1, "atualizadas": 0, "removidas": 0, "falhas": 1}


# ---------- nomes ----------

def test_validador_de_nome_de_rosto():
    assert nome_rosto_valido("residente_ana-2") and nome_rosto_valido("visitante_" + "a" * 64)
    assert not nome_rosto_valido("visitante_" + "a" * 65)
    for ruim in ("residente_a/b", "residente_..", "residente_a\n", "residente_á", "ex_x", None, 3):
        assert not nome_rosto_valido(ruim)
    assert pessoa_de_nome_rosto("residente_a/b") is None


def test_biblioteca_ignora_pessoa_com_id_perigoso(tmp_path):
    g = GravadorEmArquivos(tmp_path / "rostos")
    b = Biblioteca(g, tmp_path / "estado.json")
    ps = [Pessoa("../fora", "residente", foto_hash="h"), Pessoa("ok", "residente", foto_hash="h")]
    c = b.sincronizar(ps, lambda i: b"jpg")
    assert c["falhas"] == 1 and c["adicionadas"] == 1
    assert g.listar() == {"residente_ok"}
    assert not (tmp_path / "fora").exists()


def test_gravador_em_arquivos_recusa_nome_que_sai_da_pasta(tmp_path):
    g = GravadorEmArquivos(tmp_path / "rostos")
    for nome in ("../x", "a/b", "..", ""):
        with pytest.raises(ValueError):
            g.adicionar(nome, b"x")
        with pytest.raises(ValueError):
            g.remover(nome)


def test_multipart_termina_com_o_limite_final():
    corpo = corpo_multipart("file", "residente_ana", b"abc", "LIM")
    assert corpo.startswith(b"--LIM\r\n") and corpo.endswith(b"\r\n--LIM--\r\n")


# ---------- cliente do sistema (também contra servidor local) ----------

def test_sistema_codifica_o_id_da_foto_e_manda_o_token(frigate):
    s = Sistema(frigate.url, "tok")
    s.foto("a/b c")
    metodo, caminho, cab, _ = frigate.chamadas[0]
    assert caminho == "/api/seguranca/fotos/a%2Fb%20c" and unquote(caminho).endswith("a/b c")
    assert cab["Authorization"] == "Bearer tok"


@pytest.mark.parametrize("codigo, resultado", [
    (200, "ok"), (201, "ok"), (409, "ok"), (400, "rejeitado"), (404, "rejeitado"), (413, "rejeitado"),
    (422, "rejeitado"), (401, "tentar_depois"), (403, "tentar_depois"), (429, "tentar_depois"),
    (500, "tentar_depois"), (503, "tentar_depois"),
])
def test_sistema_traduz_o_codigo_http_do_envio(frigate, codigo, resultado):
    frigate.respostas[("POST", "/api/seguranca/eventos")] = (codigo, {})
    s = Sistema(frigate.url, "tok")
    assert s.enviar_evento({"id": "e1"}) == resultado
    cab = frigate.chamadas[0][2]
    assert cab["Idempotency-Key"] == "e1" and cab["Content-Type"] == "application/json"


def test_sistema_sem_conexao_tenta_depois():
    s = Sistema("http://127.0.0.1:1", "tok", timeout=1)  # porta fechada
    assert s.enviar_evento({"id": "e1"}) == "tentar_depois"


def test_sistema_aceita_lista_ou_objeto_de_pessoas(frigate):
    item = {"id": 1, "tipo": "residente", "foto_hash": "h"}
    frigate.respostas[("GET", "/api/seguranca/pessoas.json")] = (200, [item])
    assert [p.id for p in Sistema(frigate.url, "t").pessoas()] == ["1"]
    frigate.respostas[("GET", "/api/seguranca/pessoas.json")] = (200, {"pessoas": [item]})
    assert [p.id for p in Sistema(frigate.url, "t").pessoas()] == ["1"]
