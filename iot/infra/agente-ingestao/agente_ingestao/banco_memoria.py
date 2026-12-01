"""Banco em memória que imita a gravação da rota na VPS (sem Supabase, sem rede).

Serve para testar o formato dos lotes e a idempotência antes de a rota real existir. As regras espelham
`supabase/migrations/20261201_iot_energia.sql`: `iot_readings` com `unique (point_id, lido_em)`,
`valor_acumulado numeric(14,3) >= 0` e `iot_devices.ultimo_contato`.
"""

from __future__ import annotations

from datetime import datetime, timezone

LIMITE_NUMERIC_14_3 = 10 ** 11  # numeric(14,3): até 11 dígitos antes da vírgula


class CorpoInvalido(ValueError):
    pass


class BancoEmMemoria:
    def __init__(self, pontos: dict[tuple[str, int], str] | None = None):
        # (codigo, canal) -> point_id; é o que `iot_meter_points` ativo diz para cada canal
        self.pontos = dict(pontos or {})
        self.readings: dict[tuple[str, str], dict] = {}  # (point_id, lido_em) -> linha
        self.devices: dict[str, dict] = {}  # codigo -> {ultimo_contato, estado}
        self.alertas: list[dict] = []
        self.sem_contato: list[tuple[str, str]] = []
        self.canais_sem_ponto: set[tuple[str, int]] = set()

    def aplicar(self, rota: str, corpo: dict, agora: datetime | None = None) -> dict:
        """Distingue o corpo pelas chaves `leituras`, `estado` e `alerta` (README do agente)."""
        agora = agora or datetime.now(timezone.utc)
        if not isinstance(corpo, dict) or not corpo.get("servico") or not corpo.get("codigo"):
            raise CorpoInvalido("corpo sem servico/codigo")
        codigo = str(corpo["codigo"]).upper()
        if rota == "/api/iot/sem-contato":
            self.sem_contato.append((corpo["servico"], codigo))
            return {"ok": True}
        if rota != "/api/iot/leituras":
            raise CorpoInvalido(f"rota desconhecida: {rota}")
        if "leituras" in corpo:
            return self._leituras(codigo, corpo, agora)
        if "estado" in corpo:
            if corpo["estado"] not in ("online", "offline"):
                raise CorpoInvalido("estado inválido")
            d = self.devices.setdefault(codigo, {})
            d["estado"] = corpo["estado"]
            if corpo["estado"] == "online":
                d["ultimo_contato"] = agora
            return {"ok": True}
        if "alerta" in corpo:
            a = corpo["alerta"]
            if not isinstance(a, dict) or a.get("tipo") != "vazamento" or not isinstance(a.get("canal"), int):
                raise CorpoInvalido("alerta inválido")
            self.alertas.append({"device_mqtt_id": codigo, "point_id": self.pontos.get((codigo, a["canal"])), **a})
            return {"ok": True}
        raise CorpoInvalido("corpo sem leituras, estado ou alerta")

    def _leituras(self, codigo: str, corpo: dict, agora: datetime) -> dict:
        if not isinstance(corpo["leituras"], list):
            raise CorpoInvalido("leituras não é lista")
        # valida tudo antes de gravar: lote inválido não grava nada (a rota real faz numa transação)
        validas = []
        for item in corpo["leituras"]:
            valor = item.get("valor") if isinstance(item, dict) else None
            if isinstance(valor, bool) or not isinstance(valor, (int, float)) or not 0 <= valor < LIMITE_NUMERIC_14_3:
                raise CorpoInvalido(f"valor fora de numeric(14,3): {valor!r}")
            try:
                lido_em = datetime.fromisoformat(item["lido_em"])
            except (KeyError, TypeError, ValueError) as e:
                raise CorpoInvalido("lido_em ilegível") from e
            if lido_em.tzinfo is None:
                raise CorpoInvalido("lido_em sem fuso")
            validas.append((item, valor, lido_em.astimezone(timezone.utc).isoformat()))
        novas = repetidas = sem_ponto = 0
        for item, valor, lido_em in validas:
            ponto = self.pontos.get((codigo, item.get("canal")))
            if ponto is None:
                self.canais_sem_ponto.add((codigo, item.get("canal")))
                sem_ponto += 1
                continue
            if (ponto, lido_em) in self.readings:  # on conflict (point_id, lido_em) do nothing
                repetidas += 1
                continue
            self.readings[(ponto, lido_em)] = {
                "point_id": ponto,
                "lido_em": lido_em,
                "valor_acumulado": round(valor, 3),
                "extra": item.get("extra") or None,
                "recebido_em": agora.isoformat(),
            }
            novas += 1
        d = self.devices.setdefault(codigo, {})
        d["ultimo_contato"] = agora
        d.setdefault("estado", "online")
        if corpo.get("dispositivo"):
            d["dispositivo"] = corpo["dispositivo"]
        return {"ok": True, "novas": novas, "repetidas": repetidas, "sem_ponto": sem_ponto}
