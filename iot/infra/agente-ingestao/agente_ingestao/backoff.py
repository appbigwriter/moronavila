"""Espera crescente entre tentativas de envio à VPS (sem dormir: quem chama passa o relógio)."""

from __future__ import annotations


class Backoff:
    """Cada falha dobra a espera até o teto; um sucesso zera. `agora` é epoch em segundos."""

    def __init__(self, inicio_s: float = 5, teto_s: float = 300, fator: float = 2):
        if inicio_s <= 0 or teto_s < inicio_s or fator < 1:
            raise ValueError("backoff inválido")
        self.inicio_s, self.teto_s, self.fator = inicio_s, teto_s, fator
        self.espera_s = 0.0
        self.proxima = 0.0

    def pode_tentar(self, agora: float) -> bool:
        return agora >= self.proxima

    def falhou(self, agora: float) -> None:
        self.espera_s = self.inicio_s if self.espera_s == 0 else min(self.espera_s * self.fator, self.teto_s)
        self.proxima = agora + self.espera_s

    def deu_certo(self) -> None:
        self.espera_s = 0.0
        self.proxima = 0.0
