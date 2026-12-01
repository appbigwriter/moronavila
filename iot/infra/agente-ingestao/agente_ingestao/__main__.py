"""Executa o agente: assina o broker local e envia à VPS. Variáveis de ambiente:

MQTT_HOST, MQTT_PORTA (1883), MQTT_USUARIO, MQTT_SENHA, IOT_API_URL, IOT_AGENT_TOKEN, PASTA_DADOS (./dados).
"""

from __future__ import annotations

import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path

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


def main() -> None:
    import paho.mqtt.client as mqtt  # fora do topo: os testes não precisam da biblioteca

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    url, token = os.environ["IOT_API_URL"], os.environ["IOT_AGENT_TOKEN"]
    pasta = Path(os.environ.get("PASTA_DADOS", "dados"))
    fila, contatos = FilaDisco(pasta / "fila.jsonl"), Contatos()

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
        fila.drenar(lambda rota, corpo: enviar(url, token, rota, corpo))
        for servico, codigo in contatos.sem_contato(time.time()):
            log.error("SEM CONTATO há mais de 1 h: %s/%s", servico, codigo)
            fila.empilhar(ROTA_CONTATO, {"servico": servico, "codigo": codigo})


if __name__ == "__main__":
    main()
