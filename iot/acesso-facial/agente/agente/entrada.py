"""Defesa da entrada do agente: limite de taxa e de tamanho das mensagens do Frigate.

Um Frigate em laço, um broker comprometido ou uma câmera com defeito podem mandar
milhares de mensagens por segundo (ou mensagens enormes). Sem limite, o agente gasta
CPU e disco gerando eventos. O limite descarta o excesso, conta e registra (no máximo
uma vez por minuto, para o próprio log não virar a enxurrada).

Variáveis: FRIGATE_MSG_POR_S (padrão 50; 0 = sem limite), FRIGATE_MSG_RAJADA (padrão 200),
FRIGATE_MSG_MAX_BYTES (padrão 65536; 0 = sem limite).
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Callable, Mapping

log = logging.getLogger(__name__)


class LimitadorTaxa:
    """Balde de fichas: `por_s` fichas por segundo, até `rajada` acumuladas."""

    def __init__(self, por_s: float, rajada: float, relogio: Callable[[], float] = time.monotonic):
        if por_s < 0 or rajada < 0:
            raise ValueError("limite: taxa e rajada não podem ser negativas")
        self.por_s = por_s
        self.rajada = max(rajada, 1.0) if por_s else rajada
        self._relogio = relogio
        self._fichas = self.rajada
        self._ultimo = relogio()
        self._trava = threading.Lock()

    def permitir(self) -> bool:
        if not self.por_s:
            return True  # 0 = sem limite
        with self._trava:
            agora = self._relogio()
            decorrido = max(0.0, agora - self._ultimo)  # relógio que volta não gera fichas
            self._ultimo = agora
            self._fichas = min(self.rajada, self._fichas + decorrido * self.por_s)
            if self._fichas >= 1.0:
                self._fichas -= 1.0
                return True
            return False


class FiltroEntrada:
    """Decide se uma mensagem do Frigate entra no processamento. `aceita` nunca levanta exceção."""

    def __init__(self, limitador: LimitadorTaxa, max_bytes: int, metricas,
                 relogio: Callable[[], float] = time.monotonic):
        self.limitador = limitador
        self.max_bytes = max_bytes
        self.metricas = metricas
        self._relogio = relogio
        self._ultimo_aviso = float("-inf")

    @classmethod
    def do_ambiente(cls, env: Mapping[str, str], metricas) -> "FiltroEntrada":
        def n(nome: str, padrao: float) -> float:
            bruto = env.get(nome)
            if bruto in (None, ""):
                return padrao
            try:
                v = float(bruto)
            except ValueError:
                raise ValueError(f"{nome}={bruto!r} não é um número") from None
            if v < 0:
                raise ValueError(f"{nome}={bruto!r} não pode ser negativo")
            return v

        return cls(LimitadorTaxa(n("FRIGATE_MSG_POR_S", 50), n("FRIGATE_MSG_RAJADA", 200)),
                   int(n("FRIGATE_MSG_MAX_BYTES", 65536)), metricas)

    def _avisar(self, motivo: str) -> None:
        agora = self._relogio()
        if agora - self._ultimo_aviso >= 60:
            self._ultimo_aviso = agora
            log.warning("mensagens do Frigate sendo descartadas (%s); detalhes em /metricas", motivo)

    def aceita(self, payload) -> bool:
        try:
            tamanho = len(payload)
        except TypeError:
            tamanho = 0
        if self.max_bytes and tamanho > self.max_bytes:
            self.metricas.incrementar("mensagens_frigate_grandes_total")
            self._avisar(f"tamanho {tamanho} B acima de {self.max_bytes} B")
            return False
        if not self.limitador.permitir():
            self.metricas.incrementar("mensagens_frigate_limitadas_total")
            self._avisar("taxa acima do limite")
            return False
        return True
