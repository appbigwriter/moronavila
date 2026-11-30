"""Monta o corpo do POST /api/seguranca/eventos (formato assumido; ver docs/pendencias.md)."""
from __future__ import annotations

import uuid
from datetime import timezone

from .classificacao import ALERTA, classificar
from .modelos import Passagem, Pessoa

# Namespace fixo: o mesmo evento sempre gera o mesmo id (idempotência).
NS = uuid.UUID("6f1c2a52-6b0e-4a43-9f0e-3c7d1d5a9b11")


def montar_evento(p: Passagem, pessoas: dict[str, Pessoa]) -> dict:
    classe, pessoa = classificar(p, pessoas)
    ts = p.ts.astimezone(timezone.utc)
    chave = f"{p.nome_rosto or 'desconhecido'}|{p.sentido.value}|{p.camera}|{ts.isoformat()}"
    return {
        "id": str(uuid.uuid5(NS, chave)),
        "pessoa_tipo": pessoa.tipo if pessoa else None,
        "pessoa_id": pessoa.id if pessoa else None,
        "sentido": p.sentido.value,
        "ocorrido_em": ts.isoformat(),
        "camera": p.camera,
        "cameras": list(p.cameras),
        "confianca": round(p.confianca, 3),
        "confirmado": p.confirmado,
        "classificacao": classe.value,
        "alerta": ALERTA[classe],
        "observacao": p.observacao,
    }
