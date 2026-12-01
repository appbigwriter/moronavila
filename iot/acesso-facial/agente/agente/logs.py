"""Logs estruturados: uma linha JSON por registro (LOG_FORMATO=json) ou texto simples.

Campos extras passados em `log.info("...", extra={"evento_id": "..."})` entram no JSON.
Variáveis: LOG_NIVEL (INFO, WARNING, DEBUG...) e LOG_FORMATO (json ou texto).
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

# Atributos que todo LogRecord já tem; o resto veio de `extra`.
_PADRAO = set(vars(logging.LogRecord("", 0, "", 0, "", None, None))) | {"message", "asctime", "taskName"}


class FormatadorJson(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        d = {
            "ts": datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="milliseconds"),
            "nivel": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        for k, v in vars(record).items():
            if k not in _PADRAO and not k.startswith("_"):
                d[k] = v
        if record.exc_info:
            d["excecao"] = self.formatException(record.exc_info)
        return json.dumps(d, ensure_ascii=False, default=str)


def configurar(nivel: str = "INFO", formato: str = "json") -> None:
    """Troca os handlers da raiz (chamar uma vez, no início do programa)."""
    h = logging.StreamHandler()
    if formato.lower() == "json":
        h.setFormatter(FormatadorJson())
    else:
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    raiz = logging.getLogger()
    raiz.handlers[:] = [h]
    n = logging.getLevelName(nivel.upper())
    raiz.setLevel(n if isinstance(n, int) else logging.INFO)
