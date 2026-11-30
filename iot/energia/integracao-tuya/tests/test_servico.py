import json

from leitor_tuya.persistencia import Fila
from leitor_tuya.servico import Servico
from leitor_tuya.tuya import Leitor

from conftest import DPS_TESTE, SEM_RESPOSTA, AparelhoFalso, PublicadorFalso, Relogio, resposta


def montar(cfg, roteiros, pub=None, relogio=None):
    """roteiros: dev_id -> lista de respostas (a última se repete)."""
    aparelhos = {k: AparelhoFalso(v) for k, v in roteiros.items()}
    leitor = Leitor(DPS_TESTE, [], lambda d: aparelhos[d.dev_id])
    pub = pub or PublicadorFalso()
    relogio = relogio or Relogio()
    return Servico(cfg, leitor, pub, relogio), pub, relogio


def telemetrias(pub, medidor):
    return [json.loads(p) for t, p, _ in pub.enviados if t == f"moronavila/energia/{medidor}/telemetria"]


def test_ciclo_normal_publica_contrato(cfg):
    s, pub, rel = montar(cfg, {
        "dev-a": [resposta(100_000, w=4320, a=3420, v=1274), resposta(100_010, w=4320, a=3420, v=1274)],
        "dev-b": [resposta(50_000), resposta(50_100)],
        "dev-c": [resposta(7)],
    })
    s.ler_todos()
    rel.avancar(300)
    s.ler_todos()
    s.registrar()
    assert s.esvaziar() == 2
    m1 = telemetrias(pub, "quadro1")[-1]
    assert m1["ts"] == "2026-11-30T21:10:00-03:00"
    assert m1["canais"][0] == {"canal": 1, "acumulado": 0.1, "v": 127.4, "a": 3.42, "w": 432.0}
    assert m1["canais"][1] == {"canal": 2, "acumulado": 1.0}
    assert telemetrias(pub, "quadro2")[-1]["canais"] == [{"canal": 1, "acumulado": 0.0}]
    assert ("moronavila/energia/quadro1/estado", "online", True) in pub.enviados


def test_reset_do_disjuntor_nao_diminui_o_total(cfg):
    s, pub, rel = montar(cfg, {
        "dev-a": [resposta(10_000), resposta(10_005), resposta(1), resposta(3)],
        "dev-b": [resposta(0)], "dev-c": [resposta(0)],
    })
    totais = []
    for _ in range(4):
        s.ler_todos()
        s.registrar()
        rel.avancar(60)
    s.esvaziar()
    for m in telemetrias(pub, "quadro1"):
        totais.append(m["canais"][0]["acumulado"])
    assert totais == [0.0, 0.05, 0.06, 0.08]
    assert totais == sorted(totais)


def test_broker_fora_guarda_na_fila_e_envia_em_ordem(cfg):
    pub = PublicadorFalso(conectado=False)
    s, pub, rel = montar(cfg, {"dev-a": [resposta(i) for i in range(0, 100, 10)],
                               "dev-b": [resposta(0)], "dev-c": [resposta(0)]}, pub=pub)
    for _ in range(5):
        s.ler_todos()
        s.registrar()
        s.esvaziar()
        rel.avancar(300)
    assert pub.enviados == []
    assert s.fila.tamanho() == 10  # 5 ciclos x 2 medidores
    pub.on = True
    s.esvaziar()
    q1 = [m["canais"][0]["acumulado"] for m in telemetrias(pub, "quadro1")]
    assert q1 == sorted(q1) and len(q1) == 5
    assert s.fila.tamanho() == 0


def test_disjuntor_sem_resposta_nao_derruba_e_fica_offline(cfg):
    s, pub, rel = montar(cfg, {"dev-a": [resposta(100)], "dev-b": [resposta(200)],
                               "dev-c": [SEM_RESPOSTA]})
    s.ler_todos()
    s.registrar()
    s.esvaziar()
    assert ("moronavila/energia/quadro2/estado", "offline", True) in pub.enviados
    assert telemetrias(pub, "quadro2") == []  # nunca lido: nada a informar
    assert len(telemetrias(pub, "quadro1")) == 1


def test_excecao_de_rede_nao_derruba(cfg):
    s, pub, rel = montar(cfg, {"dev-a": [OSError("timeout")], "dev-b": [resposta(1)], "dev-c": [resposta(1)]})
    s.ler_todos()
    s.registrar()
    s.esvaziar()
    assert telemetrias(pub, "quadro1")[0]["canais"] == [{"canal": 2, "acumulado": 0.0}]


def test_estado_sobrevive_ao_reinicio(cfg):
    s, pub, rel = montar(cfg, {"dev-a": [resposta(1000), resposta(1010)], "dev-b": [resposta(0)],
                               "dev-c": [resposta(0)]})
    s.ler_todos()
    rel.avancar(60)
    s.ler_todos()
    s.registrar()  # grava o estado: canal 1 com 100 Wh
    s.fila.fechar()
    s2, pub2, _ = montar(cfg, {"dev-a": [resposta(1020)], "dev-b": [resposta(0)], "dev-c": [resposta(0)]},
                         relogio=Relogio(rel.t + 120))
    s2.ler_todos()
    s2.registrar()
    s2.esvaziar()
    assert telemetrias(pub2, "quadro1")[-1]["canais"][0]["acumulado"] == 0.2


def test_fila_limita_por_medidor(tmp_path):
    f = Fila(tmp_path / "f.sqlite", capacidade=3)
    for i in range(5):
        f.inserir("q1", "t", str(i))
    f.inserir("q2", "t", "x")
    assert f.tamanho() == 4 and f.descartados == 2
    assert f.frente()[2] == "2"
