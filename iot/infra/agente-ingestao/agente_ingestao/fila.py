"""Fila de envio em disco (arquivo JSON Lines) para quando a VPS estiver fora.

Cada linha é um item {"rota": ..., "corpo": {...}}. Ordem preservada; o item só sai da fila
depois de aceito. Acima do limite, os mais antigos são descartados.
"""

from __future__ import annotations

import json
import os
from pathlib import Path


class FilaDisco:
    def __init__(self, arquivo: Path, limite: int = 50_000):
        self.arquivo = Path(arquivo)
        self.limite = limite
        self.itens: list[dict] = []
        if self.arquivo.exists():
            for linha in self.arquivo.read_text(encoding="utf8").splitlines():
                try:
                    item = json.loads(linha)
                except ValueError:
                    continue  # linha truncada por queda de energia: ignora
                if isinstance(item, dict) and isinstance(item.get("rota"), str) and isinstance(item.get("corpo"), dict):
                    self.itens.append(item)  # truncamento que ainda é JSON válido (ex.: "12") não entra

    def __len__(self) -> int:
        return len(self.itens)

    def empilhar(self, rota: str, corpo: dict) -> None:
        self.itens.append({"rota": rota, "corpo": corpo})
        if len(self.itens) > self.limite:
            del self.itens[: len(self.itens) - self.limite]
        self._gravar()

    def drenar(self, enviar) -> int:
        """Chama `enviar(rota, corpo) -> bool` do mais antigo ao mais novo; para na primeira falha.

        Devolve quantos foram aceitos.
        """
        n = 0
        while self.itens:
            i = self.itens[0]
            if not enviar(i["rota"], i["corpo"]):
                break
            self.itens.pop(0)
            n += 1
        if n:
            self._gravar()
        return n

    def _gravar(self) -> None:
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.arquivo.with_suffix(".tmp")
        tmp.write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in self.itens), encoding="utf8")
        os.replace(tmp, self.arquivo)
