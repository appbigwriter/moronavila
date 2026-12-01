"""Envio HTTP para a VPS (só biblioteca padrão). Devolve True se o lote saiu da fila (aceito ou recusado de vez)."""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request

log = logging.getLogger("agente_ingestao")


def enviar(base_url: str, token: str, rota: str, corpo: dict, timeout: float = 10) -> bool:
    req = urllib.request.Request(
        base_url.rstrip("/") + rota,
        data=json.dumps(corpo).encode("utf8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return 200 <= r.status < 300
    except urllib.error.HTTPError as e:
        # 4xx (exceto 408/429) é erro do conteúdo: reenviar não adianta; tira da fila para não travá-la.
        if 400 <= e.code < 500 and e.code not in (408, 429):
            log.error("rota %s recusou o lote (%s); descartado", rota, e.code)
            return True
        log.warning("rota %s: HTTP %s", rota, e.code)
        return False
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        log.warning("rota %s inacessível: %s", rota, e)
        return False
