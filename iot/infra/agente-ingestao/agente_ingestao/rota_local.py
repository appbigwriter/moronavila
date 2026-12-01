"""Rota HTTP interna só para teste: recebe o que o agente envia e grava em `BancoEmMemoria`.

NÃO é a rota de produção (essa mora na VPS, com Supabase). Serve para rodar o agente de ponta a ponta
na máquina de desenvolvimento:

    IOT_AGENT_TOKEN=teste python -m agente_ingestao.rota_local --porta 8099 --ponto A1B2C3:1:ponto-1
    IOT_API_URL=http://127.0.0.1:8099 IOT_AGENT_TOKEN=teste ... python -m agente_ingestao

Escuta só em 127.0.0.1. GET /estado devolve o conteúdo do banco em memória.
"""

from __future__ import annotations

import argparse
import hmac
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .banco_memoria import BancoEmMemoria, CorpoInvalido

LIMITE_CORPO = 1_000_000


def criar_servidor(token: str, banco: BancoEmMemoria, porta: int = 0, host: str = "127.0.0.1") -> ThreadingHTTPServer:
    trava = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def _responder(self, codigo: int, corpo: dict) -> None:
            dados = json.dumps(corpo, default=str).encode("utf8")
            self.send_response(codigo)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(dados)))
            self.end_headers()
            self.wfile.write(dados)

        def _autorizado(self) -> bool:
            enviado = self.headers.get("Authorization", "")
            return hmac.compare_digest(enviado.encode(), f"Bearer {token}".encode())

        def do_POST(self):
            if not self._autorizado():
                return self._responder(401, {"erro": "token"})
            try:
                n = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                return self._responder(400, {"erro": "Content-Length"})
            if n <= 0 or n > LIMITE_CORPO:
                return self._responder(400, {"erro": "tamanho do corpo"})
            try:
                corpo = json.loads(self.rfile.read(n))
                with trava:
                    resultado = banco.aplicar(self.path, corpo)
            except (ValueError, CorpoInvalido) as e:  # JSON ruim também é ValueError
                return self._responder(422, {"erro": str(e)})
            self._responder(200, resultado)

        def do_GET(self):
            if self.path != "/estado":
                return self._responder(404, {"erro": "rota"})
            if not self._autorizado():
                return self._responder(401, {"erro": "token"})
            with trava:
                self._responder(200, {"readings": len(banco.readings), "devices": banco.devices,
                                      "alertas": banco.alertas, "sem_contato": banco.sem_contato})

        def log_message(self, *_):  # silencia o log padrão
            pass

    return ThreadingHTTPServer((host, porta), Handler)


def main() -> None:
    ap = argparse.ArgumentParser(description="Rota de ingestão de teste (em memória)")
    ap.add_argument("--porta", type=int, default=8099)
    ap.add_argument("--ponto", action="append", default=[], metavar="CODIGO:CANAL:ID",
                    help="ponto medido aceito (repetível); sem nenhum, toda leitura cai em 'sem ponto'")
    a = ap.parse_args()
    pontos = {}
    for p in a.ponto:
        codigo, canal, pid = p.split(":", 2)
        pontos[(codigo.upper(), int(canal))] = pid
    srv = criar_servidor(os.environ["IOT_AGENT_TOKEN"], BancoEmMemoria(pontos), a.porta)
    print(f"rota de teste em http://127.0.0.1:{srv.server_address[1]}")
    srv.serve_forever()


if __name__ == "__main__":
    main()
