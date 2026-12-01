"""Métricas básicas do agente: contadores e medidores em memória, texto no formato Prometheus.

Sem dependências. `servir(metricas, porta)` abre GET /metricas e /saude numa thread, por
padrão só em 127.0.0.1; porta 0 = desligado. Os valores zeram quando o agente reinicia.
"""
from __future__ import annotations

import hmac
import logging
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

log = logging.getLogger(__name__)

PREFIXO = "acesso_facial_"

# nome -> (tipo, ajuda). Só estes nomes existem: erro de digitação vira KeyError.
DEFINICOES = {
    "mensagens_frigate_total": ("counter", "Mensagens recebidas do Frigate"),
    "mensagens_frigate_ignoradas_total": ("counter", "Mensagens do Frigate que falharam ao processar"),
    "mensagens_frigate_limitadas_total": ("counter", "Mensagens do Frigate descartadas por excesso de taxa"),
    "mensagens_frigate_grandes_total": ("counter", "Mensagens do Frigate descartadas por tamanho"),
    "eventos_descartados_total": ("counter", "Eventos não gravados porque a fila estava cheia"),
    "eventos_criados_total": ("counter", "Eventos de passagem colocados na fila"),
    "envios_ok_total": ("counter", "Eventos aceitos pelo sistema"),
    "envios_rejeitados_total": ("counter", "Eventos rejeitados em definitivo pelo sistema"),
    "envios_adiados_total": ("counter", "Envios que falharam e serão tentados de novo"),
    "sincronizacoes_ok_total": ("counter", "Sincronizações da biblioteca de rostos concluídas"),
    "sincronizacoes_falhas_total": ("counter", "Sincronizações da biblioteca que falharam"),
    "fila_pendentes": ("gauge", "Eventos na fila esperando envio"),
    "fila_rejeitados": ("gauge", "Eventos guardados em fila/rejeitados"),
    "ultima_sincronizacao_unix": ("gauge", "Instante da última sincronização concluída"),
    "ultimo_envio_ok_unix": ("gauge", "Instante do último evento aceito"),
    "iniciado_unix": ("gauge", "Instante em que o agente iniciou"),
    "mqtt_conectado": ("gauge", "1 se o agente está conectado ao broker MQTT"),
    "mqtt_desconexoes_total": ("counter", "Quedas da conexão com o broker MQTT"),
    "fila_mais_antiga_s": ("gauge", "Idade do evento pendente mais antigo, em segundos (0 = fila vazia)"),
    "envio_duracao_segundos_soma": ("counter", "Soma do tempo gasto em cada tentativa de envio"),
    "envio_duracao_segundos_contagem": ("counter", "Tentativas de envio medidas"),
}


class Metricas:
    def __init__(self, relogio=time.time):
        self._v = {n: 0.0 for n in DEFINICOES}
        self._trava = threading.Lock()
        self._relogio = relogio
        self._v["iniciado_unix"] = relogio()

    @staticmethod
    def _conferir(nome: str, tipo: str) -> str:
        if nome not in DEFINICOES or DEFINICOES[nome][0] != tipo:
            raise KeyError(f"métrica {tipo} desconhecida: {nome}")
        return nome

    def incrementar(self, nome: str, n: float = 1) -> None:
        with self._trava:
            self._v[self._conferir(nome, "counter")] += n

    def definir(self, nome: str, valor: float) -> None:
        with self._trava:
            self._v[self._conferir(nome, "gauge")] = float(valor)

    def agora(self, nome: str) -> None:
        self.definir(nome, self._relogio())

    def valor(self, nome: str) -> float:
        with self._trava:
            return self._v[nome]

    def resumo(self) -> dict:
        with self._trava:
            return dict(self._v)

    def saude(self, agora: float | None = None, sync_max_s: float = 0.0,
              mqtt_tolerancia_s: float = 120.0) -> tuple[bool, str]:
        """(saudável, motivo). Doente se o MQTT está fora há mais que a tolerância desde a partida
        ou se a biblioteca de rostos não sincroniza há mais que `sync_max_s` (0 = não confere)."""
        agora = self._relogio() if agora is None else agora
        with self._trava:
            partida = self._v["iniciado_unix"]
            mqtt = self._v["mqtt_conectado"]
            sync = self._v["ultima_sincronizacao_unix"]
        if not mqtt and agora - partida > mqtt_tolerancia_s:
            return False, "sem conexão com o broker MQTT"
        if sync_max_s and agora - (sync or partida) > sync_max_s:
            return False, "biblioteca de rostos sem sincronizar"
        return True, "ok"

    def texto(self) -> str:
        with self._trava:
            linhas = []
            for nome, (tipo, ajuda) in DEFINICOES.items():
                v = self._v[nome]
                linhas.append(f"# HELP {PREFIXO}{nome} {ajuda}")
                linhas.append(f"# TYPE {PREFIXO}{nome} {tipo}")
                linhas.append(f"{PREFIXO}{nome} {int(v) if v == int(v) else v}")
            return "\n".join(linhas) + "\n"


def servir(metricas: Metricas, porta: int, host: str = "127.0.0.1",
           token: str = "", saude=None) -> ThreadingHTTPServer | None:
    """Abre /metricas e /saude em `host:porta`. Porta 0 não abre nada. Devolve o servidor.

    Com `token`, /metricas exige `Authorization: Bearer <token>` (401 sem ele); /saude fica aberta
    porque não mostra dado nenhum. Só GET existe: o resto recebe 405.

    `saude`: função sem argumentos que devolve (bool, motivo); doente vira 503 com o motivo."""
    if not porta:
        return None

    class H(BaseHTTPRequestHandler):
        def _recusar_metodo(self):
            self.send_response(405)
            self.send_header("Allow", "GET")
            self.send_header("Content-Length", "0")
            self.end_headers()

        do_POST = do_PUT = do_DELETE = do_PATCH = _recusar_metodo

        def _autorizado(self) -> bool:
            if not token:
                return True
            dado = self.headers.get("Authorization", "")
            return hmac.compare_digest(dado.encode("utf-8"), f"Bearer {token}".encode("utf-8"))

        def do_GET(self):
            if self.path == "/metricas":
                if not self._autorizado():
                    self.send_response(401)
                    self.send_header("WWW-Authenticate", "Bearer")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                corpo, tipo = metricas.texto().encode(), "text/plain; version=0.0.4; charset=utf-8"
            elif self.path == "/saude":
                bem, motivo = saude() if saude else (True, "ok")
                corpo, tipo = (motivo + "\n").encode(), "text/plain; charset=utf-8"
                if not bem:
                    self.send_response(503)
                    self.send_header("Content-Type", tipo)
                    self.send_header("Content-Length", str(len(corpo)))
                    self.end_headers()
                    self.wfile.write(corpo)
                    return
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer((host, porta), H)
    threading.Thread(target=srv.serve_forever, daemon=True, name="metricas").start()
    log.info("métricas em http://%s:%d/metricas", host, srv.server_port)
    return srv
