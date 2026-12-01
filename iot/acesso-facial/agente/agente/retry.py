"""Política de nova tentativa com espera crescente (backoff exponencial com sobra aleatória).

Cada falha seguida multiplica a espera por `fator`, até `maximo_s`. Um sucesso volta ao início.
Variáveis de ambiente, com o prefixo dado: <P>_BASE_S, <P>_MAX_S, <P>_FATOR, <P>_JITTER.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Callable, Mapping


@dataclass
class PoliticaRetry:
    base_s: float = 5.0       # espera depois da primeira falha
    maximo_s: float = 300.0   # teto da espera
    fator: float = 2.0        # multiplicador por falha seguida (>= 1)
    jitter: float = 0.1       # fração aleatória somada à espera (0 a 1); 0 = sem sorteio
    sorteio: Callable[[], float] = field(default=random.random, repr=False)
    falhas: int = field(default=0, init=False)
    proxima: float = field(default=0.0, init=False)

    def __post_init__(self) -> None:
        if self.base_s <= 0 or self.maximo_s < self.base_s:
            raise ValueError("retry: precisa de 0 < base <= maximo")
        if self.fator < 1:
            raise ValueError("retry: fator precisa ser >= 1")
        if not 0 <= self.jitter <= 1:
            raise ValueError("retry: jitter precisa estar entre 0 e 1")

    def espera(self, falhas: int) -> float:
        """Espera depois de `falhas` falhas seguidas (>= 1), sem o jitter."""
        if falhas < 1:
            return 0.0
        return min(self.maximo_s, self.base_s * self.fator ** (falhas - 1))

    def pode_tentar(self, agora: float) -> bool:
        return agora >= self.proxima

    def falhou(self, agora: float) -> float:
        """Registra uma falha em `agora` e devolve quanto esperar (nunca passa de maximo_s)."""
        self.falhas += 1
        e = min(self.maximo_s, self.espera(self.falhas) * (1 + self.jitter * self.sorteio()))
        self.proxima = agora + e
        return e

    def sucesso(self) -> None:
        self.falhas = 0
        self.proxima = 0.0

    @classmethod
    def do_ambiente(cls, env: Mapping[str, str], prefixo: str, base_s: float = 5.0,
                    maximo_s: float = 300.0, fator: float = 2.0, jitter: float = 0.1) -> "PoliticaRetry":
        def n(sufixo: str, padrao: float) -> float:
            bruto = env.get(f"{prefixo}_{sufixo}")
            if bruto in (None, ""):
                return padrao
            try:
                return float(bruto)
            except ValueError:
                raise ValueError(f"{prefixo}_{sufixo}={bruto!r} não é um número") from None

        return cls(base_s=n("BASE_S", base_s), maximo_s=n("MAX_S", maximo_s),
                   fator=n("FATOR", fator), jitter=n("JITTER", jitter))
