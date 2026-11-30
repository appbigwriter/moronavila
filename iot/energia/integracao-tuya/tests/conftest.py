import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from leitor_tuya.config import DP, Config, Disjuntor  # noqa: E402

# DPs FICTÍCIOS, só para os testes. Os do Alpha-705 ainda não são conhecidos.
DPS_TESTE = {
    "energia": DP("dp_energia_teste", 2, "kWh"),
    "potencia": DP("dp_potencia_teste", 1),
    "corrente": DP("dp_corrente_teste", 3),
    "tensao": DP("dp_tensao_teste", 1),
}


@pytest.fixture
def cfg(tmp_path):
    return Config(
        mqtt_host="broker.teste", mqtt_porta=1883, mqtt_usuario="u", mqtt_senha="s",
        intervalo_leitura_s=60, intervalo_envio_s=300, pasta_dados=tmp_path / "dados",
        tipo_energia="total", dps=dict(DPS_TESTE), atualizar_dps=[],
        disjuntores=[
            Disjuntor("quadro1", 1, "dev-a", "10.0.0.1", "chave-a", nome="quarto 1"),
            Disjuntor("quadro1", 2, "dev-b", "10.0.0.2", "chave-b", nome="quarto 1 chuveiro"),
            Disjuntor("quadro2", 1, "dev-c", "10.0.0.3", "chave-c", nome="areas"),
        ],
    )


class AparelhoFalso:
    """Devolve respostas como as do tinytuya: {'dps': {...}} ou {'Error': ..., 'Err': ...}."""

    def __init__(self, respostas):
        self.respostas = list(respostas)
        self.pedidos_update = []

    def status(self):
        r = self.respostas.pop(0) if len(self.respostas) > 1 else self.respostas[0]
        if isinstance(r, Exception):
            raise r
        return r

    def updatedps(self, index):
        self.pedidos_update.append(list(index))


def resposta(kwh_centesimos, w=None, a=None, v=None):
    dps = {"dp_energia_teste": kwh_centesimos}
    if w is not None:
        dps["dp_potencia_teste"] = w
    if a is not None:
        dps["dp_corrente_teste"] = a
    if v is not None:
        dps["dp_tensao_teste"] = v
    return {"dps": dps, "devId": "x"}


SEM_RESPOSTA = {"Error": "Network Error: Device Unreachable", "Err": "905", "Payload": None}


class PublicadorFalso:
    def __init__(self, conectado=True):
        self.on = conectado
        self.enviados = []

    def conectado(self):
        return self.on

    def publicar(self, topico, payload, retain=False):
        if not self.on:
            return False
        self.enviados.append((topico, payload, retain))
        return True


class Relogio:
    def __init__(self, t=1796083500.0):  # 2026-11-30T21:05:00-03:00
        self.t = t

    def __call__(self):
        return self.t

    def avancar(self, s):
        self.t += s
