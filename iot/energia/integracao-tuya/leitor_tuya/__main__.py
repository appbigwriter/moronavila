"""python -m leitor_tuya config.toml"""

from __future__ import annotations

import logging
import signal
import sys

from .config import ConfigInvalida, carregar
from .mqtt import PublicadorMqtt
from .servico import Servico
from .tuya import Leitor


def main(argv: list[str]) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if len(argv) != 2:
        print("uso: python -m leitor_tuya config.toml", file=sys.stderr)
        return 2
    try:
        cfg = carregar(argv[1])
    except ConfigInvalida as e:
        print(f"configuração inválida: {e}", file=sys.stderr)
        return 1
    pub = PublicadorMqtt(cfg.mqtt_host, cfg.mqtt_porta, cfg.mqtt_usuario, cfg.mqtt_senha)
    servico = Servico(cfg, Leitor(cfg.dps, cfg.atualizar_dps), pub)
    parar = {"sim": False}
    signal.signal(signal.SIGINT, lambda *_: parar.update(sim=True))
    signal.signal(signal.SIGTERM, lambda *_: parar.update(sim=True))
    try:
        servico.rodar(lambda: parar["sim"])
    finally:
        servico.registrar()  # grava o estado e enfileira o último total antes de sair
        servico.esvaziar()
        pub.fechar()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
