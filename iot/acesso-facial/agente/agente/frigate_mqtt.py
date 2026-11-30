"""Traduz mensagens MQTT do Frigate em `Deteccao`.

FORMATO A CONFIRMAR na versão instalada: aqui se assume o tópico
`<prefixo>/events` com {"type": "new|update|end", "before": {...}, "after": {...}},
objeto com `id`, `camera`, `label`, `frame_time` e `sub_label` (texto, ou
[nome, confiança] em versões mais antigas). Se a versão instalada publicar o
reconhecimento facial em outro tópico, só esta função muda.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from .modelos import Deteccao, pessoa_de_nome_rosto


def deteccao_de_mensagem(payload: bytes | str,
                         mapa_cameras: dict[str, str]) -> Deteccao | None:
    """`mapa_cameras`: nome da câmera no Frigate -> "C1".."C4"."""
    try:
        msg = json.loads(payload)
        tipo = msg.get("type")
        obj = msg["after"]
        camera = mapa_cameras.get(obj["camera"])
    except (ValueError, KeyError, TypeError, AttributeError):
        return None
    if camera is None or obj.get("label") != "person":
        return None

    nome, conf = None, 0.0
    sub = obj.get("sub_label")
    if isinstance(sub, (list, tuple)) and sub:
        nome = sub[0]
        conf = float(sub[1]) if len(sub) > 1 and sub[1] is not None else 0.0
    elif isinstance(sub, str) and sub:
        nome = sub
        conf = float(obj.get("sub_label_score") or 0.0)  # nome do campo: A CONFIRMAR

    if nome is not None and pessoa_de_nome_rosto(nome) is None:
        return None  # rótulo que não é nosso (ex.: outro uso do sub_label)
    if nome is None and tipo != "end":
        return None  # "não identificado" só quando o objeto termina sem rosto

    ts = datetime.fromtimestamp(float(obj.get("frame_time") or obj.get("start_time")),
                                tz=timezone.utc)
    return Deteccao(camera, ts, nome, conf, str(obj.get("id", "")))
