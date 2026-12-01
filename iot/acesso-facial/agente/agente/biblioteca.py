"""Mantém a biblioteca de rostos do gravador igual à lista do sistema.

A lista de pessoas do sistema é a verdade: quem não está nela é removido
(RF-54). Se o sistema quiser continuar alertando sobre ex-residentes, deve
mantê-los na lista com `bloqueado=true` (ver docs/pendencias.md).
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Callable

from .gravador import GravadorRostos
from .modelos import Pessoa, nome_rosto_valido, pessoa_de_nome_rosto

log = logging.getLogger(__name__)


class Biblioteca:
    def __init__(self, gravador: GravadorRostos, estado: str | Path):
        self.gravador = gravador
        self.estado = Path(estado)

    def _ler(self) -> dict[str, str]:
        try:
            return json.loads(self.estado.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _gravar(self, d: dict[str, str]) -> None:
        self.estado.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.estado.with_suffix(".tmp")
        tmp.write_text(json.dumps(d), encoding="utf-8")
        os.replace(tmp, self.estado)

    def sincronizar(self, pessoas: list[Pessoa],
                    baixar_foto: Callable[[str], bytes]) -> dict[str, int]:
        """Devolve contagens {adicionadas, atualizadas, removidas, falhas}."""
        conhecido = self._ler()          # nome_rosto -> foto_hash já enviada
        no_gravador = self.gravador.listar()
        cont = {"adicionadas": 0, "atualizadas": 0, "removidas": 0, "falhas": 0}
        alvo = {}
        for p in pessoas:
            if not p.foto_hash:
                continue
            if not nome_rosto_valido(p.nome_rosto):
                log.error("pessoa %s/%s ignorada: id fora do padrão (letras, números, _ e -)", p.tipo, p.id)
                cont["falhas"] += 1
                continue
            alvo[p.nome_rosto] = p

        for nome, p in alvo.items():
            if nome in no_gravador and conhecido.get(nome) == p.foto_hash:
                continue
            try:
                if nome in no_gravador:
                    self.gravador.remover(nome)   # foto trocada: recomeça
                self.gravador.adicionar(nome, baixar_foto(p.id))
            except Exception:
                log.exception("falha ao cadastrar %s", nome)
                conhecido.pop(nome, None)
                cont["falhas"] += 1
                continue
            cont["atualizadas" if nome in conhecido else "adicionadas"] += 1
            conhecido[nome] = p.foto_hash

        # só mexe em nomes que seguem o padrão do agente
        for nome in no_gravador - set(alvo):
            if pessoa_de_nome_rosto(nome) is None:
                continue
            try:
                self.gravador.remover(nome)
                cont["removidas"] += 1
            except Exception:
                log.exception("falha ao remover %s", nome)
                cont["falhas"] += 1
                continue
            conhecido.pop(nome, None)
        for nome in [n for n in conhecido if n not in alvo]:
            conhecido.pop(nome)
        self._gravar(conhecido)
        return cont
