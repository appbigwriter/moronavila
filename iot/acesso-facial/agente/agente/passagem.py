"""Regra de confirmação e de sentido.

Mapa do corredor (docs/requisitos.md):
  entrada: C2 (primeira identificação) depois C4 (confirmação)
  saída:   C3 (primeira identificação) depois C1 (confirmação)

Duas câmeras do mesmo sentido, mesma pessoa, na ordem certa e em até
JANELA_S segundos = confirmada. Uma só = provável (emitida quando a janela
vence, via `descarregar`). Ordem invertida (C4 antes de C2, C1 antes de C3)
não confirma: cada detecção vira uma passagem provável.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from .modelos import Deteccao, Passagem, Sentido

JANELA_S = 60

PRIMEIRA = {"C2": Sentido.ENTRADA, "C3": Sentido.SAIDA}
CONFIRMA = {"C4": Sentido.ENTRADA, "C1": Sentido.SAIDA}


def sentido_da_camera(camera: str) -> Sentido | None:
    return PRIMEIRA.get(camera) or CONFIRMA.get(camera)


class Rastreador:
    """Junta detecções das câmeras. Não faz E/S; o relógio vem das detecções
    (e de `agora` em `descarregar`)."""

    def __init__(self, janela_s: int = JANELA_S):
        self.janela = timedelta(seconds=janela_s)
        # (nome_rosto, sentido) -> {"primeira": Deteccao|None, "confirma": Deteccao|None}
        self._slots: dict[tuple[str, Sentido], dict[str, Deteccao | None]] = {}
        # (nome_rosto, sentido) -> instante até o qual detecções repetidas são ignoradas
        self._fechado_ate: dict[tuple[str, Sentido], datetime] = {}

    def _provavel(self, d: Deteccao, sentido: Sentido, papel: str) -> Passagem:
        obs = "so uma camera" if papel == "primeira" else "so a camera de confirmacao"
        return Passagem(d.nome_rosto, sentido, d.ts, d.camera, (d.camera,),
                        d.confianca, False, obs)

    def registrar(self, d: Deteccao) -> list[Passagem]:
        """Devolve passagens prontas (confirmadas, desconhecidas, ou provável
        que ficou para trás por causa de uma detecção nova fora da janela)."""
        sentido = sentido_da_camera(d.camera)
        if sentido is None:
            return []  # câmera fora do mapa: ignora

        if d.nome_rosto is None:
            # sem rosto reconhecido: não há com quem confirmar
            return [Passagem(None, sentido, d.ts, d.camera, (d.camera,),
                             d.confianca, False, "pessoa sem rosto reconhecido")]

        chave = (d.nome_rosto, sentido)
        fim = self._fechado_ate.get(chave)
        if fim is not None and d.ts < fim:
            return []  # repetição logo depois de uma passagem já emitida

        papel = "primeira" if d.camera in PRIMEIRA else "confirma"
        slots = self._slots.setdefault(chave, {"primeira": None, "confirma": None})
        saida: list[Passagem] = []

        atual = slots[papel]
        if atual is not None:
            if d.ts - atual.ts > self.janela:
                saida.append(self._provavel(atual, sentido, papel))
                slots[papel] = d
            elif d.confianca > atual.confianca:
                # mesma pessoa, mesma câmera: mantém o instante mais antigo
                slots[papel] = Deteccao(d.camera, atual.ts, d.nome_rosto,
                                        d.confianca, d.id_origem)
        else:
            slots[papel] = d

        p, c = slots["primeira"], slots["confirma"]
        if p is not None and c is not None and p.ts <= c.ts and c.ts - p.ts <= self.janela:
            slots["primeira"] = slots["confirma"] = None
            self._fechado_ate[chave] = c.ts + self.janela
            saida.append(Passagem(d.nome_rosto, sentido, p.ts, p.camera,
                                  (p.camera, c.camera),
                                  min(p.confianca, c.confianca), True))
        return saida

    def descarregar(self, agora: datetime) -> list[Passagem]:
        """Emite como 'provável' o que ficou sozinho além da janela."""
        saida: list[Passagem] = []
        for chave in list(self._slots):
            slots = self._slots[chave]
            for papel in ("primeira", "confirma"):
                d = slots[papel]
                if d is not None and agora - d.ts > self.janela:
                    saida.append(self._provavel(d, chave[1], papel))
                    slots[papel] = None
                    self._fechado_ate[chave] = d.ts + self.janela
            if slots["primeira"] is None and slots["confirma"] is None:
                del self._slots[chave]
        # Esquece quem já saiu do período de esfriamento há mais de uma janela
        # (sem isso o dicionário cresce para sempre num serviço que roda meses).
        for chave in [c for c, fim in self._fechado_ate.items() if agora - fim > self.janela]:
            del self._fechado_ate[chave]
        return saida
