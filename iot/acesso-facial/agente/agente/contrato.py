"""Contrato das rotas /api/seguranca/* entre o agente e o sistema principal.

Confere o corpo de POST /api/seguranca/eventos e uma linha de GET /api/seguranca/pessoas.json
contra as regras da migration `access_events` (supabase/migrations/20261201_iot_acesso-facial.sql)
e do agente. Serve aos testes e a quem for implementar as rotas do sistema (o agente não o chama ao enviar).
Ver docs/contrato-api-sistema.md.
"""
from __future__ import annotations

import re
import uuid
from datetime import datetime

from .modelos import Classificacao, Sentido, nome_rosto_valido

CAMERAS = ("C1", "C2", "C3", "C4")
TIPOS = ("residente", "visitante")
CAMPOS_EVENTO = ("id", "pessoa_tipo", "pessoa_id", "sentido", "ocorrido_em", "camera", "cameras",
                 "confianca", "confirmado", "classificacao", "alerta", "observacao")
_DIA = re.compile(r"\d{4}-\d{2}-\d{2}")


def _uuid(v) -> bool:
    try:
        return isinstance(v, str) and str(uuid.UUID(v)) == v.lower()
    except ValueError:
        return False


def validar_evento(ev: dict) -> list[str]:
    """Devolve os erros do corpo de POST /api/seguranca/eventos (lista vazia = de acordo)."""
    if not isinstance(ev, dict):
        return ["o evento precisa ser um objeto"]
    erros = []
    faltam = [c for c in CAMPOS_EVENTO if c not in ev]
    extras = [c for c in ev if c not in CAMPOS_EVENTO]
    if faltam:
        erros.append("faltam campos: " + ", ".join(faltam))
    if extras:
        erros.append("campos fora do contrato: " + ", ".join(extras))
    if faltam:
        return erros
    if not _uuid(ev["id"]):
        erros.append("id precisa ser um uuid")
    tipo, pid = ev["pessoa_tipo"], ev["pessoa_id"]
    if tipo not in TIPOS + (None,):
        erros.append(f"pessoa_tipo inválido: {tipo!r}")
    if (tipo is None) != (pid is None):
        erros.append("pessoa_tipo e pessoa_id vêm juntos ou ficam os dois nulos")
    elif pid is not None and not _uuid(pid):
        erros.append("pessoa_id precisa ser um uuid (residents.id e visitors.id são uuid)")
    if ev["sentido"] not in tuple(s.value for s in Sentido):
        erros.append(f"sentido inválido: {ev['sentido']!r}")
    try:
        t = datetime.fromisoformat(ev["ocorrido_em"])
        if t.tzinfo is None:
            erros.append("ocorrido_em precisa ter fuso")
    except (TypeError, ValueError):
        erros.append("ocorrido_em precisa ser data e hora ISO 8601")
    if ev["camera"] not in CAMERAS:
        erros.append(f"camera inválida: {ev['camera']!r}")
    if not isinstance(ev["cameras"], list) or not ev["cameras"] or any(c not in CAMERAS for c in ev["cameras"]):
        erros.append("cameras precisa ser lista não vazia de C1 a C4")
    elif ev["camera"] in CAMERAS and ev["camera"] not in ev["cameras"]:
        erros.append("camera precisa estar em cameras")
    c = ev["confianca"]
    if isinstance(c, bool) or not isinstance(c, (int, float)) or not 0 <= c <= 1:
        erros.append("confianca precisa ser número de 0 a 1")
    for b in ("confirmado", "alerta"):
        if not isinstance(ev[b], bool):
            erros.append(f"{b} precisa ser verdadeiro/falso")
    if ev["classificacao"] not in tuple(k.value for k in Classificacao):
        erros.append(f"classificacao inválida: {ev['classificacao']!r}")
    elif (ev["classificacao"] == Classificacao.NAO_IDENTIFICADO.value) != (tipo is None):
        erros.append("pessoa nula só para nao_identificado, e nao_identificado não tem pessoa")
    if not isinstance(ev["observacao"], str):
        erros.append("observacao precisa ser texto (vazio se não houver)")
    return erros


def validar_pessoa(p: dict) -> list[str]:
    """Erros de uma linha de GET /api/seguranca/pessoas.json."""
    if not isinstance(p, dict):
        return ["a pessoa precisa ser um objeto"]
    erros = []
    for c in ("id", "tipo"):
        if c not in p:
            erros.append(f"falta o campo {c}")
    if erros:
        return erros
    if p["tipo"] not in TIPOS:
        erros.append(f"tipo inválido: {p['tipo']!r}")
    if not _uuid(str(p["id"])):
        erros.append("id precisa ser um uuid")
    elif p["tipo"] in TIPOS and not nome_rosto_valido(f"{p['tipo']}_{p['id']}"):
        erros.append("o id gera um nome de rosto inválido para o Frigate")
    for b in ("ativo", "bloqueado"):
        if b in p and not isinstance(p[b], bool):
            erros.append(f"{b} precisa ser verdadeiro/falso")
    if "foto_hash" in p and not isinstance(p["foto_hash"], str):
        erros.append("foto_hash precisa ser texto")
    dias = p.get("dias_agendados", [])
    if not isinstance(dias, list) or any(not isinstance(d, str) or not _DIA.fullmatch(d) for d in dias):
        erros.append("dias_agendados precisa ser lista de YYYY-MM-DD")
    if dias and p.get("tipo") != "visitante":
        erros.append("dias_agendados só vale para visitante")
    return erros
