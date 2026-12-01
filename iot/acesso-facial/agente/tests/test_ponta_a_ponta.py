"""Ponta a ponta do agente sem MQTT, Frigate nem sistema reais.

Repete o encadeamento de `main.py` (mensagem do Frigate -> Rastreador -> evento -> fila -> POST)
contra dois servidores HTTP falsos em 127.0.0.1: o do sistema e o do gravador de rostos.
As mensagens MQTT são os mesmos bytes que o Frigate publicaria (formato assumido).
"""
import json
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from agente.biblioteca import Biblioteca
from agente.evento import montar_evento
from agente.fila import Fila
from agente.frigate_mqtt import deteccao_de_mensagem
from agente.gravador import FrigateRostosAConfirmar
from agente.passagem import Rastreador
from agente.sistema import Sistema

T0 = datetime(2026, 12, 5, 15, 0, 0, tzinfo=timezone.utc)
MAPA = {"corredor_c1": "C1", "corredor_c2": "C2", "corredor_c3": "C3", "corredor_c4": "C4"}


class ServidorFalso:
    def __init__(self, rotas):
        self.rotas, self.chamadas = rotas, []
        dono = self

        class H(BaseHTTPRequestHandler):
            def _t(self):
                n = int(self.headers.get("Content-Length") or 0)
                corpo = self.rfile.read(n) if n else b""
                dono.chamadas.append((self.command, self.path, corpo))
                r = dono.rotas.get((self.command, self.path), (404, b"{}"))
                if callable(r):
                    r = r(corpo)
                self.send_response(r[0])
                self.end_headers()
                self.wfile.write(r[1])
            do_GET = do_POST = _t

            def log_message(self, *a):
                pass

        self.srv = HTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_port}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def eventos(self):
        return [json.loads(c[2]) for c in self.chamadas if c[1] == "/api/seguranca/eventos"]

    def parar(self):
        self.srv.shutdown()
        self.srv.server_close()


def mensagem(cam, seg, nome, tipo="update"):
    obj = {"id": f"{cam}-{seg}", "camera": cam, "label": "person",
           "frame_time": (T0 + timedelta(seconds=seg)).timestamp()}
    if nome:
        obj["sub_label"] = [nome, 0.91]
    return json.dumps({"type": tipo, "after": obj}).encode()


@pytest.fixture
def mundo(tmp_path):
    pessoas = [{"id": 1, "tipo": "residente", "nome": "Ana", "foto_hash": "h1"},
               {"id": 2, "tipo": "residente", "nome": "Bia", "ativo": False, "foto_hash": "h2"}]
    sistema = ServidorFalso({
        ("GET", "/api/seguranca/pessoas.json"): (200, json.dumps({"pessoas": pessoas}).encode()),
        ("GET", "/api/seguranca/fotos/1"): (200, b"jpg-ana"),
        ("GET", "/api/seguranca/fotos/2"): (200, b"jpg-bia"),
        ("POST", "/api/seguranca/eventos"): (201, b"{}"),
    })
    frigate = ServidorFalso({("GET", "/api/faces"): (200, b'{"residente_velho": []}'),
                             ("POST", "/api/faces/residente_1/register"): (200, b"{}"),
                             ("POST", "/api/faces/residente_2/register"): (200, b"{}"),
                             ("POST", "/api/faces/residente_velho/delete"): (200, b"{}")})
    yield sistema, frigate, tmp_path
    sistema.parar()
    frigate.parar()


def montar(mundo):
    sistema_srv, frigate, tmp = mundo
    sistema = Sistema(sistema_srv.url, "tok", timeout=3)
    gravador = FrigateRostosAConfirmar(frigate.url, "/api/faces", "/api/faces/{nome}/register",
                                       "/api/faces/{nome}/delete", timeout=3)
    return (sistema, Biblioteca(gravador, tmp / "bib.json"), Fila(tmp / "fila"), Rastreador())


def rodar_ciclo(sistema, biblioteca, fila, rastreador, mensagens, agora):
    """Um 'turno' do agente: sincroniza, recebe mensagens, descarrega, envia."""
    lista = sistema.pessoas()
    biblioteca.sincronizar(lista, sistema.foto)
    pessoas = {p.nome_rosto: p for p in lista}
    passagens = []
    for payload in mensagens:
        d = deteccao_de_mensagem(payload, MAPA)
        if d is not None:
            passagens += rastreador.registrar(d)
    passagens += rastreador.descarregar(agora)
    for p in passagens:
        fila.adicionar(montar_evento(p, pessoas))
    return fila.esvaziar(sistema.enviar_evento)


def test_entrada_confirmada_chega_ao_sistema_e_biblioteca_e_sincronizada(mundo):
    sistema_srv, frigate, _ = mundo
    s, b, f, r = montar(mundo)
    msgs = [mensagem("corredor_c2", 0, "residente_1"), b"lixo", mensagem("corredor_c4", 20, "residente_1")]
    enviados = rodar_ciclo(s, b, f, r, msgs, T0 + timedelta(seconds=200))

    assert enviados == 1 and f.pendentes() == []
    ev = sistema_srv.eventos()[0]
    assert (ev["sentido"], ev["confirmado"], ev["classificacao"]) == ("entrada", True, "residente_ativo")
    assert ev["pessoa_id"] == "1" and ev["cameras"] == ["C2", "C4"]
    chamadas = [(c[0], c[1]) for c in frigate.chamadas]
    assert ("POST", "/api/faces/residente_1/register") in chamadas
    assert ("POST", "/api/faces/residente_velho/delete") in chamadas


def test_uma_camera_so_vira_provavel_e_sistema_fora_do_ar_mantem_na_fila(mundo):
    sistema_srv, _, _ = mundo
    s, b, f, r = montar(mundo)
    sistema_srv.rotas[("POST", "/api/seguranca/eventos")] = (503, b"{}")
    msgs = [mensagem("corredor_c3", 0, "residente_2")]
    assert rodar_ciclo(s, b, f, r, msgs, T0 + timedelta(seconds=200)) == 0
    assert len(f.pendentes()) == 1

    sistema_srv.rotas[("POST", "/api/seguranca/eventos")] = (200, b"{}")   # voltou
    assert f.esvaziar(s.enviar_evento) == 1
    ev = sistema_srv.eventos()[-1]
    assert ev["confirmado"] is False and ev["sentido"] == "saida"
    assert ev["classificacao"] == "ex_residente_bloqueado"


def test_reenvio_apos_reinicio_usa_o_mesmo_id(mundo, tmp_path):
    sistema_srv, _, _ = mundo
    s, b, f, r = montar(mundo)
    sistema_srv.rotas[("POST", "/api/seguranca/eventos")] = (500, b"{}")
    msgs = [mensagem("corredor_c2", 0, "residente_1"), mensagem("corredor_c4", 5, "residente_1")]
    rodar_ciclo(s, b, f, r, msgs, T0 + timedelta(seconds=100))
    s2, b2, f2, r2 = montar(mundo)                     # "reinício": objetos novos, mesma pasta
    sistema_srv.rotas[("POST", "/api/seguranca/eventos")] = (409, b"{}")   # sistema já tinha
    assert f2.esvaziar(s2.enviar_evento) == 1
    ids = {e["id"] for e in sistema_srv.eventos()}
    assert len(ids) == 1


def test_pessoa_nao_identificada_gera_um_alerta(mundo):
    sistema_srv, _, _ = mundo
    s, b, f, r = montar(mundo)
    msgs = [mensagem("corredor_c2", 0, None, tipo="end")]
    rodar_ciclo(s, b, f, r, msgs, T0 + timedelta(seconds=200))
    ev = sistema_srv.eventos()[0]
    assert ev["classificacao"] == "nao_identificado" and ev["pessoa_id"] is None
