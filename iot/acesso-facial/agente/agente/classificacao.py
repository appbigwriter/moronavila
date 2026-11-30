"""Classificação da passagem conforme a tabela de docs/requisitos.md."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone, tzinfo

from .modelos import Classificacao, Passagem, Pessoa, pessoa_de_nome_rosto

try:
    from zoneinfo import ZoneInfo
    FUSO_CASA: tzinfo = ZoneInfo("America/Sao_Paulo")
except Exception:  # sem tzdata (Windows): o Brasil não tem horário de verão desde 2019
    FUSO_CASA = timezone(timedelta(hours=-3))

ALERTA = {
    Classificacao.RESIDENTE_ATIVO: False,
    Classificacao.VISITANTE_NO_DIA: False,
    Classificacao.VISITANTE_FORA_DO_DIA: True,
    Classificacao.EX_RESIDENTE_BLOQUEADO: True,
    Classificacao.NAO_IDENTIFICADO: True,
}


def classificar(p: Passagem, pessoas: dict[str, Pessoa],
                fuso: tzinfo = FUSO_CASA) -> tuple[Classificacao, Pessoa | None]:
    """`pessoas` é indexado por nome_rosto. Rosto que o sistema não conhece
    (removido da lista) conta como não identificado."""
    if p.nome_rosto is None:
        return Classificacao.NAO_IDENTIFICADO, None
    pessoa = pessoas.get(p.nome_rosto)
    if pessoa is None or pessoa_de_nome_rosto(p.nome_rosto) is None:
        return Classificacao.NAO_IDENTIFICADO, None

    if pessoa.bloqueado:
        return Classificacao.EX_RESIDENTE_BLOQUEADO, pessoa
    if pessoa.tipo == "residente":
        if pessoa.ativo:
            return Classificacao.RESIDENTE_ATIVO, pessoa
        return Classificacao.EX_RESIDENTE_BLOQUEADO, pessoa
    # visitante: vale o dia (fuso da casa) em que foi visto pela primeira vez
    dia = p.ts.astimezone(fuso).date().isoformat()
    if dia in pessoa.dias_agendados:
        return Classificacao.VISITANTE_NO_DIA, pessoa
    return Classificacao.VISITANTE_FORA_DO_DIA, pessoa
