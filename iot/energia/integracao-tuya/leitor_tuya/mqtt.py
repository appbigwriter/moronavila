"""Publicador MQTT (paho-mqtt), QoS 1, com reconexão automática."""

from __future__ import annotations

import logging

log = logging.getLogger("leitor_tuya")


class PublicadorMqtt:
    def __init__(self, host: str, porta: int, usuario: str, senha: str, client_id: str = "leitor-tuya-energia"):
        import paho.mqtt.client as mqtt  # importado aqui: os testes não precisam da biblioteca

        self._c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id, clean_session=False)
        if usuario:
            self._c.username_pw_set(usuario, senha)
        self._c.reconnect_delay_set(min_delay=1, max_delay=60)
        self._c.connect_async(host, porta, keepalive=60)
        self._c.loop_start()

    def conectado(self) -> bool:
        return self._c.is_connected()

    def publicar(self, topico: str, payload: str, retain: bool = False) -> bool:
        info = self._c.publish(topico, payload, qos=1, retain=retain)
        try:
            info.wait_for_publish(timeout=5)
        except (RuntimeError, ValueError) as e:
            log.warning("MQTT: %s", e)
            return False
        return info.is_published()

    def fechar(self) -> None:
        self._c.loop_stop()
        self._c.disconnect()
