"""Cliente HTTP do sistema MoronaVila (só conexões de saída). Usa só a biblioteca padrão."""
from __future__ import annotations

import json
import logging
import urllib.error
import urllib.parse
import urllib.request

from .modelos import Pessoa

log = logging.getLogger(__name__)


class Sistema:
    def __init__(self, base_url: str, token: str, timeout: float = 15.0):
        self.base = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout

    def _req(self, caminho: str, dados: bytes | None = None,
             extra: dict | None = None) -> urllib.request.Request:
        h = {"Authorization": f"Bearer {self.token}"}
        if dados is not None:
            h["Content-Type"] = "application/json"
        h.update(extra or {})
        return urllib.request.Request(self.base + caminho, data=dados, headers=h,
                                      method="POST" if dados is not None else "GET")

    def pessoas(self) -> list[Pessoa]:
        with urllib.request.urlopen(self._req("/api/seguranca/pessoas.json"),
                                    timeout=self.timeout) as r:
            corpo = json.load(r)
        itens = corpo["pessoas"] if isinstance(corpo, dict) else corpo
        return [Pessoa.de_json(i) for i in itens]

    def foto(self, pessoa_id: str) -> bytes:
        with urllib.request.urlopen(self._req("/api/seguranca/fotos/" + urllib.parse.quote(str(pessoa_id), safe="")),
                                    timeout=self.timeout) as r:
            return r.read()

    def enviar_evento(self, evento: dict) -> str:
        """Ver fila.Envio. 2xx e 409 (duplicado) contam como entregue."""
        req = self._req("/api/seguranca/eventos",
                        json.dumps(evento).encode("utf-8"),
                        {"Idempotency-Key": evento["id"]})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout):
                return "ok"
        except urllib.error.HTTPError as e:
            if e.code == 409:
                return "ok"
            if e.code in (400, 404, 413, 422):
                log.error("evento %s rejeitado (%s)", evento["id"], e.code)
                return "rejeitado"
            log.warning("evento %s: HTTP %s, tenta depois", evento["id"], e.code)
            return "tentar_depois"
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            log.warning("evento %s: sem conexão (%s)", evento["id"], e)
            return "tentar_depois"
