"""Traduz mensagens MQTT do Frigate em `Deteccao`.

FORMATO A CONFIRMAR na versão instalada: aqui se assume o tópico
`<prefixo>/events` com {"type": "new|update|end", "before": {...}, "after": {...}},
objeto com `id`, `camera`, `label`, `frame_time` e `sub_label` (texto, ou
[nome, confiança] em versões mais antigas). Se a versão instalada publicar o
reconhecimento facial em outro tópico, só esta função muda.
"""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone

from .modelos import Deteccao, pessoa_de_nome_rosto


def _numero(valor, padrao=None):
    """Converte para float; devolve `padrao` se não der (ou se for nan/infinito)."""
    try:
        v = float(valor)
    except (TypeError, ValueError):
        return padrao
    return v if math.isfinite(v) else padrao


def deteccao_de_mensagem(payload: bytes | str,
                         mapa_cameras: dict[str, str]) -> Deteccao | None:
    """`mapa_cameras`: nome da câmera no Frigate -> "C1".."C4".

    Mensagem fora do formato esperado devolve None; nunca levanta exceção (o
    chamador roda dentro da thread de rede do MQTT).
    """
    try:
        msg = json.loads(payload)
        tipo = msg.get("type")
        obj = msg["after"]
        camera = mapa_cameras.get(obj["camera"])
        rotulo = obj.get("label")
    except (ValueError, KeyError, TypeError, AttributeError):
        return None
    if camera is None or rotulo != "person":
        return None

    nome, conf = None, 0.0
    sub = obj.get("sub_label")
    if isinstance(sub, (list, tuple)):
        if sub and isinstance(sub[0], str):
            nome = sub[0]
            conf = _numero(sub[1], 0.0) if len(sub) > 1 else 0.0
    elif isinstance(sub, str) and sub:
        nome = sub
        conf = _numero(obj.get("sub_label_score"), 0.0)  # nome do campo: A CONFIRMAR
    conf = min(max(conf, 0.0), 1.0)

    if nome is not None and pessoa_de_nome_rosto(nome) is None:
        return None  # rótulo que não é nosso (ex.: outro uso do sub_label)
    if nome is None and tipo != "end":
        return None  # "não identificado" só quando o objeto termina sem rosto

    instante = _numero(obj.get("frame_time"))
    if instante is None:
        instante = _numero(obj.get("start_time"))
    if instante is None:
        return None
    try:
        ts = datetime.fromtimestamp(instante, tz=timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None
    return Deteccao(camera, ts, nome, conf, str(obj.get("id", "")))
