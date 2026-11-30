"""Leitura de um disjuntor pela rede local (protocolo local Tuya, biblioteca tinytuya).

Só leitura: o serviço nunca manda ligar ou desligar o disjuntor.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Protocol

from .config import DP, Disjuntor


class AparelhoTuya(Protocol):
    def status(self) -> dict: ...
    def updatedps(self, index: list[int]) -> object: ...


@dataclass
class Leitura:
    energia_wh: int
    potencia_w: float | None = None
    corrente_a: float | None = None
    tensao_v: float | None = None


class ErroLeitura(RuntimeError):
    pass


def converter(dps: dict, mapa: dict[str, DP], unidade_energia: str = "kWh") -> Leitura:
    """Converte o dicionário de DPs do aparelho. Energia vira Wh inteiros."""
    m = mapa["energia"]
    bruto = dps.get(m.dp)
    if bruto is None:
        raise ErroLeitura(f"DP de energia {m.dp} ausente na resposta")
    try:
        valor = float(bruto) / (10 ** m.escala)
    except (TypeError, ValueError) as e:
        raise ErroLeitura(f"DP de energia {m.dp} com valor inválido: {bruto!r}") from e
    if valor < 0:
        raise ErroLeitura(f"DP de energia {m.dp} negativo: {bruto!r}")
    wh = round(valor * 1000) if (m.unidade or unidade_energia).lower() == "kwh" else round(valor)

    def opcional(nome: str) -> float | None:
        d = mapa[nome]
        if not d.definido or dps.get(d.dp) is None:
            return None
        try:
            return float(dps[d.dp]) / (10 ** d.escala)
        except (TypeError, ValueError):
            return None

    return Leitura(wh, opcional("potencia"), opcional("corrente"), opcional("tensao"))


def fabrica_tinytuya(d: Disjuntor) -> AparelhoTuya:
    import tinytuya  # importado aqui: os testes não precisam da biblioteca

    a = tinytuya.OutletDevice(d.dev_id, d.ip, d.local_key, version=d.versao)
    a.set_socketTimeout(5)
    a.set_socketRetryLimit(1)
    return a


class Leitor:
    def __init__(self, mapa: dict[str, DP], atualizar_dps: list[int] | None = None,
                 fabrica: Callable[[Disjuntor], AparelhoTuya] = fabrica_tinytuya):
        self._mapa = mapa
        self._atualizar = atualizar_dps or []
        self._fabrica = fabrica
        self._aparelhos: dict[str, AparelhoTuya] = {}

    def ler(self, d: Disjuntor) -> Leitura:
        a = self._aparelhos.get(d.dev_id)
        if a is None:
            a = self._aparelhos[d.dev_id] = self._fabrica(d)
        if self._atualizar:
            a.updatedps(self._atualizar)  # alguns aparelhos só renovam energia/potência quando pedido
        resp = a.status()
        if not isinstance(resp, dict) or "dps" not in resp:
            erro = resp.get("Error") if isinstance(resp, dict) else resp
            self._aparelhos.pop(d.dev_id, None)  # reconecta na próxima vez
            raise ErroLeitura(f"{d.nome or d.dev_id}: sem resposta ({erro})")
        return converter(resp["dps"], self._mapa)
