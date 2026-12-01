"""Contrato das rotas /api/seguranca/* contra o agente e a migration access_events."""
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest

from agente import contrato
from agente.evento import montar_evento
from agente.modelos import Classificacao, Passagem, Pessoa, Sentido

MIGRATION = Path(__file__).resolve().parents[4] / "supabase" / "migrations" / "20261201_iot_acesso-facial.sql"
T0 = datetime(2026, 12, 5, 15, 0, 0, tzinfo=timezone.utc)
ID_ANA = str(uuid.UUID(int=1))
ID_VIS = str(uuid.UUID(int=2))


def passagem(nome, confirmado=True, cameras=("C1", "C2")):
    return Passagem(nome_rosto=nome, sentido=Sentido.ENTRADA, ts=T0, camera=cameras[0], cameras=cameras,
                    confianca=0.912, confirmado=confirmado)


PESSOAS = {
    f"residente_{ID_ANA}": Pessoa(id=ID_ANA, tipo="residente", nome="Ana"),
    f"visitante_{ID_VIS}": Pessoa(id=ID_VIS, tipo="visitante", nome="Vis", dias_agendados=["2026-12-05"]),
}


@pytest.mark.parametrize("nome", [f"residente_{ID_ANA}", f"visitante_{ID_VIS}", None, "residente_fora_da_lista"])
def test_evento_montado_pelo_agente_cumpre_o_contrato(nome):
    ev = montar_evento(passagem(nome), PESSOAS)
    assert contrato.validar_evento(ev) == []


def test_evento_com_ids_nao_uuid_e_apontado():
    pessoas = {"residente_1": Pessoa(id="1", tipo="residente", nome="Ana")}
    ev = montar_evento(passagem("residente_1"), pessoas)
    assert any("pessoa_id" in e and "uuid" in e for e in contrato.validar_evento(ev))


def _evento(**mud):
    ev = montar_evento(passagem(f"residente_{ID_ANA}"), PESSOAS)
    ev.update(mud)
    return ev


@pytest.mark.parametrize("mud, trecho", [
    (dict(sentido="lateral"), "sentido"),
    (dict(camera="C9"), "camera"),
    (dict(cameras=[]), "cameras"),
    (dict(cameras=["C2"]), "camera precisa estar"),
    (dict(confianca=1.5), "confianca"),
    (dict(confianca=True), "confianca"),
    (dict(confirmado="sim"), "confirmado"),
    (dict(classificacao="visitante"), "classificacao"),
    (dict(ocorrido_em="2026-12-05T15:00:00"), "fuso"),
    (dict(ocorrido_em="ontem"), "ocorrido_em"),
    (dict(id="123"), "id precisa"),
    (dict(pessoa_tipo="gerente"), "pessoa_tipo"),
    (dict(pessoa_tipo=None), "juntos"),
    (dict(classificacao="nao_identificado"), "nao_identificado"),
    (dict(observacao=None), "observacao"),
    (dict(extra=1), "fora do contrato"),
])
def test_evento_fora_do_contrato(mud, trecho):
    erros = contrato.validar_evento(_evento(**mud))
    assert any(trecho in e for e in erros), erros


def test_evento_sem_campo_e_nao_objeto():
    ev = _evento()
    del ev["alerta"]
    assert any("faltam campos: alerta" in e for e in contrato.validar_evento(ev))
    assert contrato.validar_evento([]) == ["o evento precisa ser um objeto"]


def test_pessoa_valida_e_invalida():
    assert contrato.validar_pessoa({"id": ID_ANA, "tipo": "residente", "nome": "Ana", "ativo": True,
                                    "bloqueado": False, "foto_hash": "abc"}) == []
    assert contrato.validar_pessoa({"id": ID_VIS, "tipo": "visitante", "dias_agendados": ["2026-12-05"]}) == []
    assert contrato.validar_pessoa({"id": ID_ANA, "tipo": "residente", "dias_agendados": ["2026-12-05"]})
    assert contrato.validar_pessoa({"id": "1", "tipo": "residente"})
    assert contrato.validar_pessoa({"id": ID_ANA, "tipo": "gerente"})
    assert contrato.validar_pessoa({"id": ID_VIS, "tipo": "visitante", "dias_agendados": ["05/12/2026"]})
    assert contrato.validar_pessoa({"id": ID_ANA, "tipo": "residente", "ativo": "sim"})
    assert contrato.validar_pessoa({"tipo": "residente"}) == ["falta o campo id"]


# ---- paridade com a migration (o arquivo SQL é a fonte do banco) ----

@pytest.fixture(scope="module")
def sql():
    if not MIGRATION.exists():
        pytest.skip("migration não encontrada (teste fora do repositório completo)")
    return MIGRATION.read_text(encoding="utf-8")


def _lista_check(sql, coluna):
    m = re.search(rf"\b{coluna}\s+text\s+(?:NOT NULL\s+)?CHECK \(\s*{coluna} IN \(([^)]*)\)", sql)
    assert m, f"CHECK de {coluna} não encontrado"
    return re.findall(r"'([^']+)'", m.group(1))


def test_enums_do_agente_batem_com_os_check_da_migration(sql):
    assert _lista_check(sql, "sentido") == [s.value for s in Sentido]
    assert _lista_check(sql, "camera") == list(contrato.CAMERAS)
    assert _lista_check(sql, "pessoa_tipo") == list(contrato.TIPOS)
    assert _lista_check(sql, "classificacao") == [c.value for c in Classificacao]


def test_todo_campo_do_evento_tem_coluna_na_migration(sql):
    corpo = sql[sql.index("CREATE TABLE IF NOT EXISTS access_events"):]
    corpo = corpo[:corpo.index(");")]
    colunas = set(re.findall(r"^\s+([a-z_]+)\s+(?:uuid|text|timestamptz|boolean|numeric)", corpo, re.M))
    for campo in contrato.CAMPOS_EVENTO:
        if campo == "pessoa_id":
            assert {"resident_id", "visitor_id"} <= colunas
        else:
            assert campo in colunas, campo
    assert "confianca" in colunas and "numeric(4,3)" in corpo  # 3 casas: o agente arredonda a 3
