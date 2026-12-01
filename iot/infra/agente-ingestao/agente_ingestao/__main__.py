"""Executa o agente: assina o broker local e envia à VPS. Variáveis de ambiente:

MQTT_HOST, MQTT_PORTA (1883), MQTT_USUARIO, MQTT_SENHA, IOT_API_URL, IOT_AGENT_TOKEN, PASTA_DADOS (./dados).
"""

from __future__ import annotations

import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from .backoff import Backoff
from .contato import Contatos
from .envio import enviar
from .fila import FilaDisco
from .mensagens import MensagemInvalida, converter_alerta, converter_estado, converter_telemetria, separar_topico

log = logging.getLogger("agente_ingestao")
ROTA = "/api/iot/leituras"
ROTA_CONTATO = "/api/iot/sem-contato"


def processar(topico: str, payload: bytes, chegada: datetime, fila: FilaDisco, contatos: Contatos) -> None:
    """Converte uma mensagem e a põe na fila. Mensagem inválida é registrada e ignorada."""
    try:
        servico, codigo, tipo = separar_topico(topico)
        if tipo == "telemetria":
            corpo = converter_telemetria(servico, codigo, payload, chegada)
            contatos.visto(servico, codigo, chegada.timestamp())
        elif tipo == "estado":
            corpo = converter_estado(servico, codigo, payload)
            if corpo["estado"] == "online":
                contatos.visto(servico, codigo, chegada.timestamp())
        elif tipo == "alerta":
            corpo = converter_alerta(servico, codigo, payload, chegada)
        else:
            return  # 'cmd' e outros: não são do agente
    except MensagemInvalida as e:
        log.warning("ignorado %s: %s", topico, e)
        return
    fila.empilhar(ROTA, corpo)


def ciclo_envio(fila: FilaDisco, enviar_fn, backoff: Backoff, agora: float) -> int:
    """Uma rodada de envio respeitando o backoff. Devolve quantos itens saíram da fila."""
    if not len(fila) or not backoff.pode_tentar(agora):
        return 0
    n = fila.drenar(enviar_fn)
    if n:
        backoff.deu_certo()  # houve progresso: a espera recomeça do início se ainda sobrou item
    if len(fila):  # sobrou item: a VPS falhou neste ponto
        backoff.falhou(agora)
    return n


def main() -> None:
    import paho.mqtt.client as mqtt  # fora do topo: os testes não precisam da biblioteca

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    url, token = os.environ["IOT_API_URL"], os.environ["IOT_AGENT_TOKEN"]
    pasta = Path(os.environ.get("PASTA_DADOS", "dados"))
    fila, contatos, backoff = FilaDisco(pasta / "fila.jsonl"), Contatos(), Backoff()

    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="agente-ingestao", clean_session=False)
    if os.environ.get("MQTT_USUARIO"):
        c.username_pw_set(os.environ["MQTT_USUARIO"], os.environ.get("MQTT_SENHA", ""))

    def ao_conectar(cl, *_):
        for s in ("energia", "agua-consumo"):
            for t in ("telemetria", "estado", "alerta"):
                cl.subscribe(f"moronavila/{s}/+/{t}", qos=1)

    def ao_receber(cl, ud, m):
        processar(m.topic, m.payload, datetime.now(timezone.utc), fila, contatos)

    c.on_connect, c.on_message = ao_conectar, ao_receber
    c.reconnect_delay_set(min_delay=1, max_delay=60)
    c.connect_async(os.environ["MQTT_HOST"], int(os.environ.get("MQTT_PORTA", "1883")), keepalive=60)
    c.loop_start()
    while True:
        time.sleep(5)
        ciclo_envio(fila, lambda rota, corpo: enviar(url, token, rota, corpo), backoff, time.time())
        for servico, codigo in contatos.sem_contato(time.time()):
            log.error("SEM CONTATO há mais de 1 h: %s/%s", servico, codigo)
            fila.empilhar(ROTA_CONTATO, {"servico": servico, "codigo": codigo})


if __name__ == "__main__":
    main()
