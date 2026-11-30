"""Tipos de dados do agente. Sem dependências externas."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum


class Sentido(str, Enum):
    ENTRADA = "entrada"
    SAIDA = "saida"


class Classificacao(str, Enum):
    RESIDENTE_ATIVO = "residente_ativo"
    VISITANTE_NO_DIA = "visitante_no_dia"
    VISITANTE_FORA_DO_DIA = "visitante_fora_do_dia"
    EX_RESIDENTE_BLOQUEADO = "ex_residente_bloqueado"
    NAO_IDENTIFICADO = "nao_identificado"


@dataclass(frozen=True)
class Deteccao:
    """Uma câmera viu um rosto. `nome_rosto` é o nome na biblioteca do
    gravador (None = pessoa detectada sem rosto reconhecido)."""
    camera: str            # "C1".."C4"
    ts: datetime           # com fuso
    nome_rosto: str | None
    confianca: float = 0.0  # 0..1
    id_origem: str = ""     # id do evento no Frigate, para diagnóstico


@dataclass(frozen=True)
class Passagem:
    """Resultado da regra de confirmação, antes de classificar."""
    nome_rosto: str | None
    sentido: Sentido
    ts: datetime            # primeira vez que a pessoa foi vista
    camera: str             # câmera da primeira identificação
    cameras: tuple[str, ...]
    confianca: float
    confirmado: bool        # duas câmeras do mesmo sentido em até 60 s
    observacao: str = ""


def nome_rosto(tipo: str, id_: str) -> str:
    """Nome usado na biblioteca do gravador. Só letras, números, '_' e '-'
    (restrições reais do Frigate: A CONFIRMAR)."""
    return f"{tipo}_{id_}"


def pessoa_de_nome_rosto(nome: str) -> tuple[str, str] | None:
    tipo, sep, id_ = nome.partition("_")
    if not sep or tipo not in ("residente", "visitante") or not id_:
        return None
    return tipo, id_


@dataclass
class Pessoa:
    """Linha de GET /api/seguranca/pessoas.json (formato assumido, ver docs/pendencias.md)."""
    id: str
    tipo: str                      # "residente" | "visitante"
    nome: str = ""
    ativo: bool = True             # residente ocupando vaga e habilitado
    bloqueado: bool = False
    foto_hash: str = ""            # muda quando a foto muda
    dias_agendados: list[str] = field(default_factory=list)  # visitante: "YYYY-MM-DD"

    @property
    def nome_rosto(self) -> str:
        return nome_rosto(self.tipo, self.id)

    @classmethod
    def de_json(cls, d: dict) -> "Pessoa":
        return cls(
            id=str(d["id"]),
            tipo=str(d["tipo"]),
            nome=str(d.get("nome", "")),
            ativo=bool(d.get("ativo", True)),
            bloqueado=bool(d.get("bloqueado", False)),
            foto_hash=str(d.get("foto_hash", "")),
            dias_agendados=list(d.get("dias_agendados") or []),
        )
