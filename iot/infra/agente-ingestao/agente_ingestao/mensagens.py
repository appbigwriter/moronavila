"""Conversão pura das mensagens MQTT no formato da rota de ingestão (sem rede, sem disco).

Contrato dos tópicos: iot/energia/docs/integracao.md e iot/agua-consumo/docs/integracao.md.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

SERVICOS = ("energia", "agua-consumo")
RAIZ = "moronavila"

# Campos de cada canal que vão para `extra` (o que não está aqui é descartado).
EXTRA_CANAL = {
    "energia": ("v", "a", "w", "fp"),
    "agua-consumo": ("pulsos", "pulsos_por_litro", "vazao_lpm", "vazamento"),
}
# Campos do cabeçalho da telemetria que vão para `dispositivo`.
EXTRA_CABECALHO = {
    "energia": (),
    "agua-consumo": ("bateria_v", "bateria_fraca", "rssi", "energia", "uptime_s"),
}


class MensagemInvalida(ValueError):
    pass


def separar_topico(topico: str) -> tuple[str, str, str]:
    """'moronavila/energia/A1B2C3/telemetria' -> ('energia', 'A1B2C3', 'telemetria')."""
    p = topico.split("/")
    if len(p) != 4 or p[0] != RAIZ or p[1] not in SERVICOS or not p[2]:
        raise MensagemInvalida(f"tópico fora do contrato: {topico!r}")
    return p[1], p[2].upper(), p[3]


def _json(payload: bytes | str) -> dict:
    try:
        d = json.loads(payload)
    except (ValueError, TypeError) as e:
        raise MensagemInvalida(f"JSON inválido: {e}") from e
    if not isinstance(d, dict):
        raise MensagemInvalida("o JSON não é um objeto")
    return d


def _inteiro(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _instante(ts, chegada: datetime) -> tuple[str, bool]:
    """Devolve (ISO 8601 em UTC, veio_do_dispositivo). `ts` nulo, sem fuso ou ilegível usa a chegada."""
    if isinstance(ts, str):
        try:
            t = datetime.fromisoformat(ts)
        except ValueError:
            t = None
        if t is not None and t.tzinfo is not None:
            return t.astimezone(timezone.utc).isoformat(), True
    return chegada.astimezone(timezone.utc).isoformat(), False


def converter_telemetria(servico: str, codigo: str, payload: bytes | str, chegada: datetime) -> dict:
    """Monta o lote de um dispositivo. Canal sem `acumulado` numérico e não negativo é descartado."""
    if servico not in SERVICOS:
        raise MensagemInvalida(f"serviço desconhecido: {servico!r}")
    d = _json(payload)
    lido_em, do_dispositivo = _instante(d.get("ts"), chegada)
    canais = d.get("canais")
    if not isinstance(canais, list):
        raise MensagemInvalida("telemetria sem lista 'canais'")
    leituras = []
    for c in canais:
        if not isinstance(c, dict) or not _inteiro(c.get("canal")):
            continue
        valor = c.get("acumulado")
        if isinstance(valor, bool) or not isinstance(valor, (int, float)) or not valor >= 0:
            continue  # inclui NaN
        extra = {k: c[k] for k in EXTRA_CANAL[servico] if c.get(k) is not None}
        leituras.append({"canal": c["canal"], "lido_em": lido_em, "valor": valor, "extra": extra})
    lote = {
        "servico": servico,
        "codigo": codigo,
        "ts_do_dispositivo": do_dispositivo,
        "reenvio": bool(d.get("reenvio", False)),
        "leituras": leituras,
    }
    cab = {k: d[k] for k in EXTRA_CABECALHO[servico] if d.get(k) is not None}
    if cab:
        lote["dispositivo"] = cab
    return lote


def converter_estado(servico: str, codigo: str, payload: bytes | str) -> dict:
    estado = payload.decode("utf8", "replace") if isinstance(payload, bytes) else payload
    estado = estado.strip().lower()
    if estado not in ("online", "offline"):
        raise MensagemInvalida(f"estado desconhecido: {estado!r}")
    return {"servico": servico, "codigo": codigo, "estado": estado}


def converter_alerta(servico: str, codigo: str, payload: bytes | str, chegada: datetime) -> dict:
    """Alerta de vazamento da água (`moronavila/agua-consumo/<id>/alerta`)."""
    if servico != "agua-consumo":
        raise MensagemInvalida("só a água publica alertas")
    d = _json(payload)
    if d.get("tipo") != "vazamento" or not _inteiro(d.get("canal")):
        raise MensagemInvalida("alerta sem 'tipo' vazamento ou sem 'canal'")
    inicio, _ = _instante(d.get("ts"), chegada)
    return {
        "servico": servico,
        "codigo": codigo,
        "alerta": {
            "tipo": "vazamento",
            "canal": d["canal"],
            "inicio": inicio,
            "intervalos_seguidos": d.get("intervalos_seguidos"),
            "intervalo_min": d.get("intervalo_min"),
            "acumulado": d.get("acumulado"),
        },
    }
