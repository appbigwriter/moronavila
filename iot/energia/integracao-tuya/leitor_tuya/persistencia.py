"""Estado dos canais (JSON com gravação atômica) e fila de envio em disco (SQLite)."""

from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path

from .acumulado import Canal

CAPACIDADE_7_DIAS = 7 * 24 * 12  # mensagens de 5 em 5 min, por medidor


def chave(medidor: str, canal: int) -> str:
    return f"{medidor}/{canal}"


class Estado:
    def __init__(self, arquivo: Path):
        self.arquivo = Path(arquivo)
        self.canais: dict[str, Canal] = {}
        self.ultima_leitura_epoch: dict[str, float] = {}
        if self.arquivo.exists():
            d = json.loads(self.arquivo.read_text(encoding="utf8"))
            self.canais = {k: Canal.de_dict(v) for k, v in d.get("canais", {}).items()}
            self.ultima_leitura_epoch = {k: float(v) for k, v in d.get("ultima_leitura_epoch", {}).items()}

    def canal(self, medidor: str, canal: int) -> Canal:
        return self.canais.setdefault(chave(medidor, canal), Canal())

    def gravar(self) -> None:
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.arquivo.with_suffix(".tmp")
        dados = {"canais": {k: c.para_dict() for k, c in self.canais.items()},
                 "ultima_leitura_epoch": self.ultima_leitura_epoch}
        tmp.write_text(json.dumps(dados, indent=1), encoding="utf8")
        os.replace(tmp, self.arquivo)


class Fila:
    """Mensagens MQTT a enviar, em ordem. Por medidor, guarda no máximo `capacidade`;
    acima disso descarta as mais antigas."""

    def __init__(self, arquivo: Path, capacidade: int = CAPACIDADE_7_DIAS):
        Path(arquivo).parent.mkdir(parents=True, exist_ok=True)
        self.capacidade = capacidade
        self._db = sqlite3.connect(str(arquivo))
        self._db.execute("CREATE TABLE IF NOT EXISTS fila (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                         "medidor TEXT NOT NULL, topico TEXT NOT NULL, payload TEXT NOT NULL)")
        self._db.commit()
        self.descartados = 0

    def inserir(self, medidor: str, topico: str, payload: str) -> None:
        with self._db:
            self._db.execute("INSERT INTO fila (medidor, topico, payload) VALUES (?, ?, ?)",
                             (medidor, topico, payload))
            n = self._db.execute("SELECT count(*) FROM fila WHERE medidor = ?", (medidor,)).fetchone()[0]
            if n > self.capacidade:
                excesso = n - self.capacidade
                self._db.execute("DELETE FROM fila WHERE id IN (SELECT id FROM fila WHERE medidor = ? "
                                 "ORDER BY id LIMIT ?)", (medidor, excesso))
                self.descartados += excesso

    def frente(self) -> tuple[int, str, str] | None:
        return self._db.execute("SELECT id, topico, payload FROM fila ORDER BY id LIMIT 1").fetchone()

    def remover(self, ident: int) -> None:
        with self._db:
            self._db.execute("DELETE FROM fila WHERE id = ?", (ident,))

    def tamanho(self) -> int:
        return self._db.execute("SELECT count(*) FROM fila").fetchone()[0]

    def fechar(self) -> None:
        self._db.close()
