"""Alerta de placa sem contato (regra de medicao-por-unidade.md: mais de 1 hora)."""

from __future__ import annotations

LIMITE_S = 3600


class Contatos:
    def __init__(self, limite_s: int = LIMITE_S):
        self.limite_s = limite_s
        self.ultimo: dict[tuple[str, str], float] = {}  # (servico, codigo) -> epoch do último contato
        self.alertado: set[tuple[str, str]] = set()

    def visto(self, servico: str, codigo: str, agora: float) -> bool:
        """Registra contato. Devolve True se a placa estava em alerta (o alerta acabou)."""
        k = (servico, codigo)
        self.ultimo[k] = agora
        if k in self.alertado:
            self.alertado.discard(k)
            return True
        return False

    def sem_contato(self, agora: float) -> list[tuple[str, str]]:
        """Placas que passaram do limite e ainda não foram avisadas (cada uma sai uma vez por queda)."""
        novos = [k for k, t in self.ultimo.items() if agora - t > self.limite_s and k not in self.alertado]
        self.alertado.update(novos)
        return sorted(novos)
