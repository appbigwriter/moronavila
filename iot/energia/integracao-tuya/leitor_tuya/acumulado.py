"""Total acumulado por canal a partir do contador de energia do disjuntor.

Mesmas regras do firmware da placa própria (alternativa-placa-propria/firmware/lib/
medidor_logica/acumulado.h) e da migração (mv_consumo_periodo):
- primeira leitura do canal: só marca a base;
- contador subiu: soma a diferença, se ela for possível no tempo decorrido;
- contador desceu (aparelho resetado ou trocado): soma o valor novo, se for possível;
- salto impossível: não soma, só troca a base.
O total publicado nunca diminui.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from enum import Enum

# 63 A x 265 V: o máximo que um Alpha-705 deixa passar (folga sobre 127 V).
POTENCIA_MAX_W = 63 * 265
TEMPO_MAX_S = 7 * 24 * 3600  # sem hora conhecida: no máximo 7 dias de potência máxima
SEM_TEMPO = None


class Evento(str, Enum):
    PRIMEIRA_LEITURA = "primeira_leitura"
    NORMAL = "normal"
    CONTADOR_ZEROU = "contador_zerou"
    SALTO_DESCARTADO = "salto_descartado"


@dataclass
class Canal:
    total_wh: int = 0          # total publicado, nunca diminui
    ultimo_bruto_wh: int = 0   # último contador lido do aparelho
    tem_base: bool = False

    def kwh(self) -> float:
        return self.total_wh / 1000.0

    def para_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def de_dict(cls, d: dict) -> "Canal":
        return cls(int(d.get("total_wh", 0)), int(d.get("ultimo_bruto_wh", 0)), bool(d.get("tem_base", False)))


def limite_plausivel_wh(segundos: float | None) -> int:
    if segundos is None or segundos > TEMPO_MAX_S:
        segundos = TEMPO_MAX_S
    segundos = max(0.0, segundos)
    # 10 Wh de folga pela resolução do contador do aparelho (0,01 kWh)
    return int(POTENCIA_MAX_W * segundos / 3600) + 10


def atualizar(canal: Canal, bruto_wh: int, segundos: float | None) -> Evento:
    """Atualiza o canal com uma leitura nova do contador (Wh)."""
    if bruto_wh < 0:
        raise ValueError("contador negativo")
    if not canal.tem_base:
        canal.ultimo_bruto_wh = bruto_wh
        canal.tem_base = True
        return Evento.PRIMEIRA_LEITURA
    if bruto_wh >= canal.ultimo_bruto_wh:
        somar, evento = bruto_wh - canal.ultimo_bruto_wh, Evento.NORMAL
    else:
        somar, evento = bruto_wh, Evento.CONTADOR_ZEROU
    if somar > limite_plausivel_wh(segundos):
        somar, evento = 0, Evento.SALTO_DESCARTADO
    canal.total_wh += somar
    canal.ultimo_bruto_wh = bruto_wh
    return evento
