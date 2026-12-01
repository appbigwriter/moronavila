"""Casos de borda e entradas malformadas: o agente não pode parar por causa de uma mensagem ruim."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from agente.biblioteca import Biblioteca
from agente.classificacao import FUSO_CASA, classificar
from agente.fila import Fila
from agente.frigate_mqtt import deteccao_de_mensagem
from agente.gravador import GravadorEmArquivos
from agente.modelos import Classificacao, Deteccao, Passagem, Pessoa, Sentido, pessoa_de_nome_rosto
from agente.passagem import Rastreador

T0 = datetime(2026, 12, 5, 15, 0, 0, tzinfo=timezone.utc)
MAPA = {"corredor_c2": "C2", "corredor_c4": "C4"}


def det(cam, seg, nome="residente_ana", conf=0.9):
    return Deteccao(cam, T0 + timedelta(seconds=seg), nome, conf)


def msg(tipo="update", **after):
    base = {"id": "1.1-abc", "camera": "corredor_c2", "label": "person", "frame_time": 1780000000.0}
    base.update({k: v for k, v in after.items() if v is not ...})
    for k, v in after.items():
        if v is ...:
            base.pop(k, None)
    return json.dumps({"type": tipo, "after": base})


# ---------- mensagens do Frigate malformadas (devem virar None, nunca exceção) ----------

@pytest.mark.parametrize("payload", [
    msg(frame_time=..., sub_label="residente_ana"),                   # sem horário nenhum
    msg(frame_time="ontem", sub_label="residente_ana"),               # horário não numérico
    msg(frame_time=1e30, sub_label="residente_ana"),                  # horário absurdo
    msg(frame_time=float("nan"), sub_label="residente_ana"),
    '[1, 2, 3]',                                                      # JSON que não é objeto
    '{"type": "update", "after": "texto"}',
    '{"type": "update", "after": null}',
    '{"after": {"camera": ["corredor_c2"], "label": "person"}}',      # camera não hashable
    b"\xff\xfe\x00",                                                  # bytes que não são UTF-8
    "",
    "null",
])
def test_frigate_payload_ruim_vira_none(payload):
    assert deteccao_de_mensagem(payload, MAPA) is None


def test_frigate_sub_label_lista_vazia_ou_nula_conta_como_sem_rosto():
    assert deteccao_de_mensagem(msg("update", sub_label=[]), MAPA) is None
    d = deteccao_de_mensagem(msg("end", sub_label=None), MAPA)
    assert d is not None and d.nome_rosto is None
    d = deteccao_de_mensagem(msg("end", sub_label=[]), MAPA)
    assert d is not None and d.nome_rosto is None


def test_frigate_confianca_ilegivel_vira_zero_sem_descartar_o_rosto():
    d = deteccao_de_mensagem(msg(sub_label="residente_ana", sub_label_score="alto"), MAPA)
    assert d.nome_rosto == "residente_ana" and d.confianca == 0.0
    d = deteccao_de_mensagem(msg(sub_label=["residente_ana", "alto"]), MAPA)
    assert d.nome_rosto == "residente_ana" and d.confianca == 0.0


def test_frigate_confianca_nula_fica_zero_e_limita_a_1():
    d = deteccao_de_mensagem(msg(sub_label=["residente_ana", None]), MAPA)
    assert d.confianca == 0.0
    d = deteccao_de_mensagem(msg(sub_label="residente_ana", sub_label_score=7), MAPA)
    assert d.confianca == 1.0


def test_frigate_usa_start_time_se_nao_ha_frame_time():
    d = deteccao_de_mensagem(msg(frame_time=..., start_time=1780000100.0, sub_label="residente_ana"), MAPA)
    assert d is not None and d.ts == datetime.fromtimestamp(1780000100.0, tz=timezone.utc)


def test_frigate_rotulo_com_nome_fora_do_padrao_e_ignorado():
    for nome in ("residente_", "_ana", "convidado_ana", "residente"):
        assert deteccao_de_mensagem(msg(sub_label=nome), MAPA) is None


# ---------- nomes de rosto ----------

def test_nome_de_rosto_so_aceita_o_padrao_do_agente():
    assert pessoa_de_nome_rosto("residente_ana") == ("residente", "ana")
    assert pessoa_de_nome_rosto("visitante_a_b") == ("visitante", "a_b")  # id com "_" continua valendo
    for ruim in ("", "_", "residente_", "ana", "admin_x", "Residente_ana"):
        assert pessoa_de_nome_rosto(ruim) is None


# ---------- rastreador ----------

def test_rastreador_descarregar_esquece_pessoas_antigas():
    r = Rastreador()
    r.registrar(det("C2", 0))
    r.registrar(det("C4", 10))  # confirmada: fica "fechada" para evitar repetição
    assert r._fechado_ate  # noqa: SLF001 (o teste olha o estado interno de propósito)
    r.descarregar(T0 + timedelta(hours=1))
    assert r._fechado_ate == {}  # noqa: SLF001
    assert r._slots == {}  # noqa: SLF001


def test_rastreador_mesma_pessoa_pode_entrar_de_novo_depois_do_esfriamento():
    r = Rastreador()
    r.registrar(det("C2", 0))
    assert r.registrar(det("C4", 10))[0].confirmado
    assert r.registrar(det("C2", 20)) == []            # ainda esfriando (até 10 + 60 s)
    r.registrar(det("C2", 300))
    out = r.registrar(det("C4", 310))
    assert len(out) == 1 and out[0].confirmado and out[0].ts == T0 + timedelta(seconds=300)


def test_rastreador_provavel_de_confirmacao_sozinha():
    r = Rastreador()
    r.registrar(det("C4", 0))
    out = r.descarregar(T0 + timedelta(seconds=61))
    assert len(out) == 1 and not out[0].confirmado and out[0].camera == "C4"
    assert out[0].observacao == "so a camera de confirmacao"


def test_rastreador_deteccao_exatamente_na_janela_ainda_conta():
    r = Rastreador()
    r.registrar(det("C2", 0))
    assert r.descarregar(T0 + timedelta(seconds=60)) == []  # 60 s exatos ainda esperam a confirmação


def test_rastreador_duas_pessoas_ao_mesmo_tempo():
    r = Rastreador()
    r.registrar(det("C2", 0, nome="residente_ana"))
    r.registrar(det("C2", 1, nome="residente_beto"))
    a = r.registrar(det("C4", 5, nome="residente_ana"))
    b = r.registrar(det("C4", 6, nome="residente_beto"))
    assert a[0].nome_rosto == "residente_ana" and a[0].confirmado
    assert b[0].nome_rosto == "residente_beto" and b[0].confirmado


# ---------- classificação ----------

def _p(nome, ts):
    return Passagem(nome, Sentido.ENTRADA, ts, "C2", ("C2", "C4"), 0.9, True)


def test_visitante_na_virada_do_dia_em_sao_paulo():
    pessoas = {"visitante_vi": Pessoa("vi", "visitante", dias_agendados=["2026-12-05"])}
    # 02:59 UTC de 06/12 = 23:59 de 05/12 em São Paulo: dentro do dia agendado
    antes = datetime(2026, 12, 6, 2, 59, tzinfo=timezone.utc)
    assert classificar(_p("visitante_vi", antes), pessoas)[0] == Classificacao.VISITANTE_NO_DIA
    # 03:00 UTC = 00:00 de 06/12: já é outro dia
    depois = datetime(2026, 12, 6, 3, 0, tzinfo=timezone.utc)
    assert classificar(_p("visitante_vi", depois), pessoas)[0] == Classificacao.VISITANTE_FORA_DO_DIA
    assert depois.astimezone(FUSO_CASA).date().isoformat() == "2026-12-06"


def test_visitante_sem_dias_agendados_e_fora_do_dia():
    pessoas = {"visitante_vi": Pessoa("vi", "visitante")}
    assert classificar(_p("visitante_vi", T0), pessoas)[0] == Classificacao.VISITANTE_FORA_DO_DIA


def test_tipo_desconhecido_no_sistema_nao_vira_residente():
    pessoas = {"residente_x": Pessoa("x", "morador")}  # tipo que o agente não conhece
    classe = classificar(_p("residente_x", T0), pessoas)[0]
    assert classe == Classificacao.VISITANTE_FORA_DO_DIA  # cai na regra mais restritiva e alerta


def test_pessoa_de_json_tolera_campos_faltando_e_ids_numericos():
    p = Pessoa.de_json({"id": 7, "tipo": "residente"})
    assert p.id == "7" and p.ativo is True and p.bloqueado is False and p.foto_hash == ""
    assert p.dias_agendados == [] and p.nome_rosto == "residente_7"
    p = Pessoa.de_json({"id": "x", "tipo": "visitante", "dias_agendados": None})
    assert p.dias_agendados == []
    with pytest.raises(KeyError):
        Pessoa.de_json({"tipo": "residente"})  # sem id: o chamador decide o que fazer


# ---------- fila ----------

def test_fila_ignora_arquivo_corrompido_e_continua(tmp_path):
    f = Fila(tmp_path)
    (tmp_path / "0000_ruim.json").write_text("{nao e json", encoding="utf-8")
    f.adicionar({"id": "e1", "ocorrido_em": "2026-12-05T15:00:00+00:00"})
    vistos = []
    assert f.esvaziar(lambda e: vistos.append(e["id"]) or "ok") == 1
    assert vistos == ["e1"]
    assert [p.name for p in f.rejeitados.glob("*.json")] == ["0000_ruim.json"]


def test_fila_nao_deixa_arquivo_temporario_no_envio(tmp_path):
    f = Fila(tmp_path)
    f.adicionar({"id": "e1", "ocorrido_em": "2026-12-05T15:00:00+00:00"})
    assert list(tmp_path.glob("*.tmp")) == []


# ---------- biblioteca ----------

def test_biblioteca_nao_mexe_em_rosto_cadastrado_a_mao(tmp_path):
    g = GravadorEmArquivos(tmp_path / "rostos")
    g.adicionar("zelador_antonio", b"x")  # fora do padrão do agente
    b = Biblioteca(g, tmp_path / "estado.json")
    b.sincronizar([], lambda i: b"")
    assert "zelador_antonio" in g.listar()


def test_biblioteca_sem_foto_nao_cadastra_e_remove_quem_perdeu_a_foto(tmp_path):
    g = GravadorEmArquivos(tmp_path / "rostos")
    b = Biblioteca(g, tmp_path / "estado.json")
    b.sincronizar([Pessoa("a", "residente", foto_hash="h1")], lambda i: b"jpg")
    assert g.listar() == {"residente_a"}
    c = b.sincronizar([Pessoa("a", "residente", foto_hash="")], lambda i: b"jpg")
    assert c["removidas"] == 1 and g.listar() == set()


def test_biblioteca_falha_ao_baixar_foto_conta_e_tenta_de_novo(tmp_path):
    g = GravadorEmArquivos(tmp_path / "rostos")
    b = Biblioteca(g, tmp_path / "estado.json")
    chamadas = []

    def baixar(i):
        chamadas.append(i)
        if len(chamadas) == 1:
            raise OSError("sem rede")
        return b"jpg"

    pessoas = [Pessoa("a", "residente", foto_hash="h1")]
    assert b.sincronizar(pessoas, baixar)["falhas"] == 1
    assert g.listar() == set()
    assert b.sincronizar(pessoas, baixar)["adicionadas"] == 1
    assert g.listar() == {"residente_a"}


def test_biblioteca_estado_corrompido_recomeca_sem_perder_rostos(tmp_path):
    g = GravadorEmArquivos(tmp_path / "rostos")
    estado = tmp_path / "estado.json"
    b = Biblioteca(g, estado)
    pessoas = [Pessoa("a", "residente", foto_hash="h1")]
    b.sincronizar(pessoas, lambda i: b"jpg")
    estado.write_text("lixo", encoding="utf-8")
    c = b.sincronizar(pessoas, lambda i: b"jpg")  # sem estado, recadastra em vez de quebrar
    assert c["falhas"] == 0 and g.listar() == {"residente_a"}
