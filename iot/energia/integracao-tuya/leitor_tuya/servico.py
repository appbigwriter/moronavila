"""Laço do serviço: lê os disjuntores, soma o acumulado, enfileira e publica no MQTT.

Contrato (iot/_comum/medicao-por-unidade.md e iot/energia/docs/integracao.md):
  moronavila/energia/<medidor>/telemetria
  {"canais":[{"canal":1,"acumulado":1234.567,"v":127.4,"a":3.42,"w":432.0}],"ts":"2026-11-30T21:05:00-03:00"}
  moronavila/energia/<medidor>/estado   "online" / "offline" (retain)
"""

from __future__ import annotations

import json
import logging
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Callable, Protocol

from . import acumulado
from .config import Config, Disjuntor
from .persistencia import Estado, Fila, chave
from .tuya import ErroLeitura, Leitor, Leitura

log = logging.getLogger("leitor_tuya")
BRASILIA = timezone(timedelta(hours=-3))
ENVIOS_POR_VOLTA = 50


class Publicador(Protocol):
    def conectado(self) -> bool: ...
    def publicar(self, topico: str, payload: str, retain: bool = False) -> bool: ...


def hora_iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, tz=BRASILIA).isoformat(timespec="seconds")


def topico(medidor: str, sufixo: str) -> str:
    return f"moronavila/energia/{medidor}/{sufixo}"


class Servico:
    def __init__(self, cfg: Config, leitor: Leitor, publicador: Publicador,
                 relogio: Callable[[], float] = time.time):
        self.cfg = cfg
        self.leitor = leitor
        self.pub = publicador
        self.relogio = relogio
        self.estado = Estado(cfg.pasta_dados / "estado.json")
        self.fila = Fila(cfg.pasta_dados / "fila.sqlite")
        self.ao_vivo: dict[str, Leitura] = {}
        self.online: dict[str, bool] = {}
        self._estado_publicado: dict[str, bool] = {}

    # ------------------------------------------------------------------ leitura
    def ler_todos(self) -> None:
        for d in self.cfg.disjuntores:
            self.ler(d)

    def ler(self, d: Disjuntor) -> None:
        k = chave(d.medidor, d.canal)
        agora = self.relogio()
        try:
            leitura = self.leitor.ler(d)
        except ErroLeitura as e:
            log.warning("%s", e)
            self.ao_vivo.pop(k, None)
            return
        except Exception as e:  # rede, protocolo: não derruba o serviço
            log.warning("%s: falha inesperada: %s", d.nome or d.dev_id, e)
            self.ao_vivo.pop(k, None)
            return
        anterior = self.estado.ultima_leitura_epoch.get(k)
        segundos = (agora - anterior) if anterior and agora >= anterior else acumulado.SEM_TEMPO
        ev = acumulado.atualizar(self.estado.canal(d.medidor, d.canal), leitura.energia_wh, segundos)
        if ev in (acumulado.Evento.CONTADOR_ZEROU, acumulado.Evento.SALTO_DESCARTADO):
            log.warning("%s canal %s: %s (contador %s Wh)", d.medidor, d.canal, ev.value, leitura.energia_wh)
        self.estado.ultima_leitura_epoch[k] = agora
        self.ao_vivo[k] = leitura

    # ------------------------------------------------------------------ registro e envio
    def registrar(self) -> None:
        """Grava o estado e põe na fila uma mensagem por medidor (todos os canais conhecidos)."""
        agora = self.relogio()
        por_medidor: dict[str, list[Disjuntor]] = defaultdict(list)
        for d in self.cfg.disjuntores:
            por_medidor[d.medidor].append(d)
        self.estado.gravar()
        for medidor, disjs in por_medidor.items():
            canais = []
            for d in sorted(disjs, key=lambda x: x.canal):
                k = chave(medidor, d.canal)
                c = self.estado.canais.get(k)
                if c is None or not c.tem_base:
                    continue  # nunca lido: nada a informar
                item = {"canal": d.canal, "acumulado": round(c.kwh(), 3)}
                vivo = self.ao_vivo.get(k)
                if vivo is not None:
                    for campo, valor, casas in (("v", vivo.tensao_v, 1), ("a", vivo.corrente_a, 3),
                                                ("w", vivo.potencia_w, 1)):
                        if valor is not None:
                            item[campo] = round(valor, casas)
                canais.append(item)
            self.online[medidor] = any(chave(medidor, d.canal) in self.ao_vivo for d in disjs)
            if canais:
                payload = json.dumps({"canais": canais, "ts": hora_iso(agora)}, separators=(",", ":"))
                self.fila.inserir(medidor, topico(medidor, "telemetria"), payload)

    def esvaziar(self) -> int:
        enviados = 0
        if not self.pub.conectado():
            return 0
        for medidor, on in self.online.items():
            if self._estado_publicado.get(medidor) != on:
                if self.pub.publicar(topico(medidor, "estado"), "online" if on else "offline", retain=True):
                    self._estado_publicado[medidor] = on
        while enviados < ENVIOS_POR_VOLTA:
            item = self.fila.frente()
            if item is None:
                break
            ident, top, payload = item
            if not self.pub.publicar(top, payload):
                break
            self.fila.remover(ident)
            enviados += 1
        return enviados

    # ------------------------------------------------------------------ laço
    def rodar(self, parar: Callable[[], bool] = lambda: False) -> None:
        proxima_leitura = proximo_registro = 0.0
        primeiro = True
        while not parar():
            agora = self.relogio()
            if agora >= proxima_leitura:
                self.ler_todos()
                proxima_leitura = agora + self.cfg.intervalo_leitura_s
                if primeiro:  # envio logo ao iniciar
                    proximo_registro = agora
                    primeiro = False
            if agora >= proximo_registro:
                self.registrar()
                proximo_registro = agora + self.cfg.intervalo_envio_s
            self.esvaziar()
            time.sleep(1)
