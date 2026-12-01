"""Fila em disco para eventos. Um arquivo JSON por evento; escrita atômica.

O envio é repetido até o sistema aceitar. O id do evento é fixo, e o sistema
deve tratá-lo como chave de idempotência (cabeçalho Idempotency-Key e campo id).
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Callable

# Resultado do envio: "ok" (aceito ou duplicado), "rejeitado" (4xx definitivo),
# "tentar_depois" (rede, 5xx, 401/403/429).
Envio = Callable[[dict], str]


class Fila:
    def __init__(self, pasta: str | Path, maximo: int = 0):
        """`maximo`: eventos pendentes aceitos (0 = sem limite). Passou disso, `adicionar`
        recusa (devolve None): melhor perder o excesso do que encher o disco do servidor."""
        self.maximo = maximo
        self.pasta = Path(pasta)
        self.rejeitados = self.pasta / "rejeitados"
        self.pasta.mkdir(parents=True, exist_ok=True)
        self.rejeitados.mkdir(exist_ok=True)

    def adicionar(self, evento: dict) -> Path | None:
        destino = self.pasta / f"{evento['ocorrido_em'].replace(':', '')}_{evento['id']}.json"
        if destino.exists():
            return destino  # mesmo evento de novo
        if self.maximo and len(self.pendentes()) >= self.maximo:
            return None
        tmp = destino.with_suffix(".tmp")
        tmp.write_text(json.dumps(evento, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, destino)
        return destino

    def pendentes(self) -> list[Path]:
        return sorted(self.pasta.glob("*.json"))

    def mais_antigo_s(self, agora: float) -> float:
        """Idade em segundos do evento pendente mais antigo (0 se a fila está vazia)."""
        idades = []
        for arq in self.pendentes():
            try:
                idades.append(agora - arq.stat().st_mtime)
            except OSError:
                continue  # saiu da fila entre a listagem e a leitura
        return max(0.0, max(idades)) if idades else 0.0

    def esvaziar(self, enviar: Envio) -> int:
        """Envia em ordem. Para no primeiro 'tentar_depois'. Devolve quantos saíram."""
        enviados = 0
        for arq in self.pendentes():
            try:
                evento = json.loads(arq.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                os.replace(arq, self.rejeitados / arq.name)
                continue
            r = enviar(evento)
            if r == "ok":
                arq.unlink()
                enviados += 1
            elif r == "rejeitado":
                os.replace(arq, self.rejeitados / arq.name)
            else:
                break
        return enviados
