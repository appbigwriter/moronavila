from datetime import datetime, timedelta, timezone

from agente.classificacao import FUSO_CASA, classificar
from agente.evento import montar_evento
from agente.fila import Fila
from agente.frigate_mqtt import deteccao_de_mensagem
from agente.modelos import Classificacao, Deteccao, Passagem, Pessoa, Sentido
from agente.passagem import Rastreador

T0 = datetime(2026, 12, 5, 15, 0, 0, tzinfo=timezone.utc)  # 12:00 em Sao Paulo
ANA = "residente_ana"


def det(cam, seg, nome=ANA, conf=0.9):
    return Deteccao(cam, T0 + timedelta(seconds=seg), nome, conf)


# ---------- confirmação e sentido ----------

def test_entrada_confirmada_c2_antes_de_c4():
    r = Rastreador()
    assert r.registrar(det("C2", 0)) == []
    out = r.registrar(det("C4", 20))
    assert len(out) == 1
    p = out[0]
    assert p.sentido == Sentido.ENTRADA and p.confirmado
    assert p.camera == "C2" and p.cameras == ("C2", "C4") and p.ts == T0


def test_saida_confirmada_c3_antes_de_c1():
    r = Rastreador()
    r.registrar(det("C3", 0))
    p = r.registrar(det("C1", 45))[0]
    assert p.sentido == Sentido.SAIDA and p.confirmado and p.camera == "C3"


def test_confianca_da_confirmacao_e_a_menor_das_duas():
    r = Rastreador()
    r.registrar(det("C2", 0, conf=0.95))
    assert r.registrar(det("C4", 5, conf=0.80))[0].confianca == 0.80


def test_limite_de_60s_confirma_e_61s_nao():
    r = Rastreador()
    r.registrar(det("C2", 0))
    assert r.registrar(det("C4", 60))[0].confirmado
    r = Rastreador()
    r.registrar(det("C2", 0))
    out = r.registrar(det("C4", 61))
    assert out == []  # não confirma
    provaveis = r.descarregar(T0 + timedelta(seconds=200))
    assert len(provaveis) == 2 and not any(p.confirmado for p in provaveis)


def test_uma_camera_so_vira_provavel_depois_da_janela():
    r = Rastreador()
    r.registrar(det("C2", 0))
    assert r.descarregar(T0 + timedelta(seconds=30)) == []
    out = r.descarregar(T0 + timedelta(seconds=61))
    assert len(out) == 1
    assert not out[0].confirmado and out[0].sentido == Sentido.ENTRADA
    assert r.descarregar(T0 + timedelta(seconds=300)) == []  # não repete


def test_ordem_invertida_nao_confirma():
    r = Rastreador()
    r.registrar(det("C4", 0))
    assert r.registrar(det("C2", 10)) == []
    out = r.descarregar(T0 + timedelta(seconds=100))
    assert len(out) == 2 and not any(p.confirmado for p in out)


def test_cameras_de_sentidos_diferentes_nao_se_misturam():
    r = Rastreador()
    r.registrar(det("C2", 0))      # entrada
    assert r.registrar(det("C1", 10)) == []   # saída (confirmação de saída)
    out = r.descarregar(T0 + timedelta(seconds=100))
    assert {p.sentido for p in out} == {Sentido.ENTRADA, Sentido.SAIDA}
    assert not any(p.confirmado for p in out)


def test_pessoas_diferentes_nao_se_misturam():
    r = Rastreador()
    r.registrar(det("C2", 0, nome="residente_ana"))
    assert r.registrar(det("C4", 10, nome="residente_beto")) == []


def test_repeticao_da_mesma_camera_nao_duplica():
    r = Rastreador()
    r.registrar(det("C2", 0, conf=0.7))
    r.registrar(det("C2", 3, conf=0.9))   # melhor leitura, mesmo instante inicial
    p = r.registrar(det("C4", 10, conf=0.95))[0]
    assert p.ts == T0 and p.confianca == 0.9
    assert r.registrar(det("C4", 12)) == []   # esfriamento: não gera outra passagem


def test_camera_fora_do_mapa_e_ignorada():
    assert Rastreador().registrar(det("C9", 0)) == []


def test_sem_rosto_vira_passagem_sem_pessoa_e_nao_confirmada():
    out = Rastreador().registrar(det("C3", 0, nome=None))
    assert len(out) == 1 and out[0].nome_rosto is None
    assert not out[0].confirmado and out[0].sentido == Sentido.SAIDA


# ---------- classificação ----------

def pessoas():
    return {
        "residente_ana": Pessoa("ana", "residente", ativo=True),
        "residente_ex": Pessoa("ex", "residente", ativo=False),
        "residente_blq": Pessoa("blq", "residente", ativo=True, bloqueado=True),
        "visitante_vi": Pessoa("vi", "visitante", dias_agendados=["2026-12-05"]),
        "visitante_vb": Pessoa("vb", "visitante", dias_agendados=["2026-12-06"]),
        "visitante_vx": Pessoa("vx", "visitante", dias_agendados=["2026-12-05"], bloqueado=True),
    }


def passagem(nome, ts=T0):
    return Passagem(nome, Sentido.ENTRADA, ts, "C2", ("C2", "C4"), 0.9, True)


def cls(nome, ts=T0):
    return classificar(passagem(nome, ts), pessoas())[0]


def test_classifica_residente_ativo():
    assert cls("residente_ana") == Classificacao.RESIDENTE_ATIVO


def test_classifica_ex_residente_e_bloqueado():
    assert cls("residente_ex") == Classificacao.EX_RESIDENTE_BLOQUEADO
    assert cls("residente_blq") == Classificacao.EX_RESIDENTE_BLOQUEADO
    assert cls("visitante_vx") == Classificacao.EX_RESIDENTE_BLOQUEADO


def test_visitante_no_dia_e_fora_do_dia():
    assert cls("visitante_vi") == Classificacao.VISITANTE_NO_DIA
    assert cls("visitante_vb") == Classificacao.VISITANTE_FORA_DO_DIA


def test_dia_do_visitante_usa_fuso_da_casa():
    # 01:30 UTC de 06/12 ainda é 22:30 de 05/12 em São Paulo
    ts = datetime(2026, 12, 6, 1, 30, tzinfo=timezone.utc)
    assert cls("visitante_vi", ts) == Classificacao.VISITANTE_NO_DIA
    assert ts.astimezone(FUSO_CASA).date().isoformat() == "2026-12-05"


def test_nao_identificado_sem_rosto_ou_rosto_desconhecido():
    assert cls(None) == Classificacao.NAO_IDENTIFICADO
    assert cls("residente_apagado") == Classificacao.NAO_IDENTIFICADO


def test_alerta_por_classe():
    ps = pessoas()
    assert montar_evento(passagem("residente_ana"), ps)["alerta"] is False
    assert montar_evento(passagem("visitante_vi"), ps)["alerta"] is False
    assert montar_evento(passagem("visitante_vb"), ps)["alerta"] is True
    assert montar_evento(passagem("residente_ex"), ps)["alerta"] is True
    assert montar_evento(passagem(None), ps)["alerta"] is True


# ---------- evento e fila ----------

def test_id_do_evento_e_estavel_e_distinto():
    ps = pessoas()
    a = montar_evento(passagem("residente_ana"), ps)
    assert a == montar_evento(passagem("residente_ana"), ps)
    assert a["id"] != montar_evento(passagem("residente_ana", T0 + timedelta(minutes=5)), ps)["id"]
    assert a["pessoa_id"] == "ana" and a["pessoa_tipo"] == "residente"
    assert a["confirmado"] is True and a["classificacao"] == "residente_ativo"


def test_fila_repete_ate_o_sistema_aceitar(tmp_path):
    f = Fila(tmp_path)
    ev = montar_evento(passagem("residente_ana"), pessoas())
    f.adicionar(ev)
    f.adicionar(ev)  # duplicado não cria segundo arquivo
    assert len(f.pendentes()) == 1

    assert f.esvaziar(lambda e: "tentar_depois") == 0
    assert len(f.pendentes()) == 1                      # sobreviveu à falha

    vistos = []
    assert f.esvaziar(lambda e: vistos.append(e["id"]) or "ok") == 1
    assert vistos == [ev["id"]] and f.pendentes() == []


def test_fila_sobrevive_a_reinicio_e_mantem_ordem(tmp_path):
    ps = pessoas()
    e1 = montar_evento(passagem("residente_ana"), ps)
    e2 = montar_evento(passagem("residente_ana", T0 + timedelta(minutes=5)), ps)
    Fila(tmp_path).adicionar(e2)
    Fila(tmp_path).adicionar(e1)
    ordem = []
    Fila(tmp_path).esvaziar(lambda e: ordem.append(e["id"]) or "ok")
    assert ordem == [e1["id"], e2["id"]]


def test_fila_para_no_primeiro_erro_e_isola_rejeitado(tmp_path):
    ps = pessoas()
    f = Fila(tmp_path)
    e1 = montar_evento(passagem("residente_ana"), ps)
    e2 = montar_evento(passagem("residente_ana", T0 + timedelta(minutes=5)), ps)
    f.adicionar(e1)
    f.adicionar(e2)
    assert f.esvaziar(lambda e: "rejeitado" if e["id"] == e1["id"] else "tentar_depois") == 0
    assert len(f.pendentes()) == 1 and len(list(f.rejeitados.glob("*.json"))) == 1


# ---------- mensagem do Frigate ----------

MAPA = {"corredor_c2": "C2"}


def msg(**after):
    base = {"id": "1.1-abc", "camera": "corredor_c2", "label": "person", "frame_time": 1780000000.0}
    base.update(after)
    return '{"type": "update", "after": %s}' % __import__("json").dumps(base)


def test_frigate_sub_label_texto_e_lista():
    d = deteccao_de_mensagem(msg(sub_label="residente_ana", sub_label_score=0.88), MAPA)
    assert d.camera == "C2" and d.nome_rosto == "residente_ana" and d.confianca == 0.88
    d = deteccao_de_mensagem(msg(sub_label=["visitante_vi", 0.7]), MAPA)
    assert d.nome_rosto == "visitante_vi" and d.confianca == 0.7


def test_frigate_ignora_camera_desconhecida_outro_rotulo_e_lixo():
    assert deteccao_de_mensagem(msg(camera="garagem"), MAPA) is None
    assert deteccao_de_mensagem(msg(label="car"), MAPA) is None
    assert deteccao_de_mensagem(msg(sub_label="abc"), MAPA) is None
    assert deteccao_de_mensagem(b"nao e json", MAPA) is None


def test_frigate_sem_rosto_so_no_fim_do_objeto():
    assert deteccao_de_mensagem(msg(), MAPA) is None   # type=update, ainda pode reconhecer
    fim = msg().replace('"update"', '"end"')
    assert deteccao_de_mensagem(fim, MAPA).nome_rosto is None
