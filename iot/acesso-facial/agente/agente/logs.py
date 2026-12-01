"""Logs estruturados: uma linha JSON por registro (LOG_FORMATO=json) ou texto simples.

Campos extras passados em `log.info("...", extra={"evento_id": "..."})` entram no JSON.
Variáveis: LOG_NIVEL (INFO, WARNING, DEBUG...) e LOG_FORMATO (json ou texto).
"""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from typing import Iterable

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


class Mascarador(logging.Formatter):
    """Envolve outro formatador e troca por `***` os segredos conhecidos e qualquer `Bearer xxx`.

    Cobre a mensagem, os campos extras e o traceback: um erro de rede que cite o cabeçalho
    não vaza o token do agente nem a senha do MQTT no log."""

    PADRAO_BEARER = re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+")

    def __init__(self, interno: logging.Formatter, segredos: Iterable[str] = ()):
        super().__init__()
        self.interno = interno
        # Segredo curto demais mascararia pedaços de texto comum.
        self.segredos = sorted({s for s in segredos if s and len(s) >= 6}, key=len, reverse=True)

    def format(self, record: logging.LogRecord) -> str:
        texto = self.PADRAO_BEARER.sub(r"\1***", self.interno.format(record))
        for s in self.segredos:
            texto = texto.replace(s, "***")
        return texto


def configurar(nivel: str = "INFO", formato: str = "json", segredos: Iterable[str] = ()) -> None:
    """Troca os handlers da raiz (chamar uma vez, no início do programa)."""
    h = logging.StreamHandler()
    if formato.lower() == "json":
        interno: logging.Formatter = FormatadorJson()
    else:
        interno = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    h.setFormatter(Mascarador(interno, segredos))
    raiz = logging.getLogger()
    raiz.handlers[:] = [h]
    n = logging.getLevelName(nivel.upper())
    raiz.setLevel(n if isinstance(n, int) else logging.INFO)
