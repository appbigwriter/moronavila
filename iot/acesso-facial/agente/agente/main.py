"""Ponto de entrada: python -m agente.main"""
from __future__ import annotations

import logging
import os
import threading
import time
from datetime import datetime, timezone

from .biblioteca import Biblioteca
from .evento import montar_evento
from .entrada import FiltroEntrada
from .fila import Fila
from .frigate_mqtt import deteccao_de_mensagem
from .gravador import FrigateRostosAConfirmar, GravadorEmArquivos
from . import configuracao, logs
from .metricas import Metricas, servir
from .passagem import Rastreador
from .retry import PoliticaRetry
from .sistema import Sistema

log = logging.getLogger("agente")


def _env(nome: str, padrao: str | None = None) -> str:
    v = os.environ.get(nome, padrao)
    if v is None:
        raise SystemExit(f"Variável {nome} não definida (ver agente.exemplo.env)")
    return v


def main() -> None:
    logs.configurar(_env("LOG_NIVEL", "INFO"), _env("LOG_FORMATO", "json"),
                    [os.environ.get(n, "") for n in ("SECURITY_AGENT_TOKEN", "MQTT_SENHA", "METRICAS_TOKEN")])
    erros, avisos = configuracao.verificar(os.environ)
    for a in avisos:
        log.warning("configuração: %s", a)
    if erros:
        raise SystemExit("Configuração recusada:\n  - " + "\n  - ".join(erros))
    dados = _env("DADOS_DIR", "/dados")
    metricas = Metricas()
    intervalo = int(_env("SINCRONIZAR_A_CADA_S", "300"))
    servir(metricas, int(_env("METRICAS_PORTA", "0")), _env("METRICAS_HOST", "127.0.0.1"),
           _env("METRICAS_TOKEN", ""), saude=lambda: metricas.saude(sync_max_s=3 * intervalo + 900))
    sistema = Sistema(_env("SISTEMA_URL"), _env("SECURITY_AGENT_TOKEN"))
    try:
        entrada = FiltroEntrada.do_ambiente(os.environ, metricas)
        fila = Fila(f"{dados}/fila", int(_env("FILA_MAX", "20000")))
    except ValueError as e:
        raise SystemExit(f"Configuração inválida: {e}") from None
    if os.environ.get("GRAVADOR", "frigate") == "arquivos":
        gravador = GravadorEmArquivos(f"{dados}/rostos")
    else:
        gravador = FrigateRostosAConfirmar(
            _env("FRIGATE_URL", "http://frigate:5000"),
            _env("FRIGATE_ROSTOS_LISTAR", ""), _env("FRIGATE_ROSTOS_ADICIONAR", ""),
            _env("FRIGATE_ROSTOS_REMOVER", ""),
            metodo_remover=_env("FRIGATE_ROSTOS_REMOVER_METODO", "POST"),
            campo_arquivo=_env("FRIGATE_ROSTOS_CAMPO_ARQUIVO", "file"))
    biblioteca = Biblioteca(gravador, f"{dados}/biblioteca.json")
    mapa = {_env(f"CAMERA_{c}", f"corredor_{c.lower()}"): c for c in ("C1", "C2", "C3", "C4")}

    rastreador = Rastreador()
    pessoas: dict = {}
    trava = threading.Lock()

    def sincronizar() -> None:
        lista = sistema.pessoas()
        biblioteca.sincronizar(lista, sistema.foto)
        metricas.incrementar("sincronizacoes_ok_total")
        metricas.agora("ultima_sincronizacao_unix")
        with trava:
            pessoas.clear()
            pessoas.update({p.nome_rosto: p for p in lista})

    def emitir(passagens) -> None:
        with trava:
            for p in passagens:
                ev = montar_evento(p, pessoas)
                if fila.adicionar(ev) is None:
                    metricas.incrementar("eventos_descartados_total")
                    log.error("fila cheia: evento %s descartado", ev["id"], extra={"evento_id": ev["id"]})
                    continue
                metricas.incrementar("eventos_criados_total")
                log.info("evento %s %s %s confirmado=%s", ev["classificacao"],
                         ev["sentido"], ev["camera"], ev["confirmado"],
                         extra={"evento_id": ev["id"], "classificacao": ev["classificacao"],
                                "sentido": ev["sentido"], "camera": ev["camera"],
                                "confirmado": ev["confirmado"], "alerta": ev["alerta"]})

    import paho.mqtt.client as mqtt

    prefixo = _env("FRIGATE_MQTT_PREFIXO", "frigate")

    def ao_receber(_c, _u, msg) -> None:
        # Exceção aqui derrubaria a thread de rede do MQTT e o agente ficaria
        # mudo sem sair do processo: registra e segue com a próxima mensagem.
        metricas.incrementar("mensagens_frigate_total")
        if not entrada.aceita(msg.payload):
            return
        try:
            d = deteccao_de_mensagem(msg.payload, mapa)
            if d is not None:
                with trava:
                    passagens = rastreador.registrar(d)
                emitir(passagens)
        except Exception:
            metricas.incrementar("mensagens_frigate_ignoradas_total")
            log.exception("mensagem do Frigate ignorada (%s)", getattr(msg, "topic", "?"))

    cli = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="agente-acesso-facial",
                      clean_session=False)
    cli.username_pw_set(_env("MQTT_USUARIO", ""), _env("MQTT_SENHA", ""))
    cli.on_message = ao_receber
    def ao_conectar(c, *_) -> None:
        metricas.definir("mqtt_conectado", 1)
        c.subscribe(f"{prefixo}/events", qos=1)

    def ao_desconectar(*_) -> None:
        metricas.definir("mqtt_conectado", 0)
        metricas.incrementar("mqtt_desconexoes_total")
        log.warning("conexão com o broker MQTT perdida")

    cli.on_connect = ao_conectar
    cli.on_disconnect = ao_desconectar
    cli.connect_async(_env("MQTT_HOST", "mosquitto"), int(_env("MQTT_PORTA", "1883")))
    cli.loop_start()

    try:
        retry_envio = PoliticaRetry.do_ambiente(os.environ, "ENVIO_RETRY")
        retry_sync = PoliticaRetry.do_ambiente(os.environ, "SYNC_RETRY", base_s=30, maximo_s=900)
    except ValueError as e:
        raise SystemExit(f"Configuração de retry inválida: {e}") from None
    adiou = [False]

    def enviar(ev: dict) -> str:
        inicio = time.monotonic()
        r = sistema.enviar_evento(ev)
        metricas.incrementar("envio_duracao_segundos_soma", time.monotonic() - inicio)
        metricas.incrementar("envio_duracao_segundos_contagem")
        adiou[0] = adiou[0] or r not in ("ok", "rejeitado")
        if r == "ok":
            metricas.incrementar("envios_ok_total")
            metricas.agora("ultimo_envio_ok_unix")
        elif r == "rejeitado":
            metricas.incrementar("envios_rejeitados_total")
        else:
            metricas.incrementar("envios_adiados_total")
        return r

    ultimo_sync = 0.0
    while True:
        agora = time.time()
        if agora - ultimo_sync >= intervalo and retry_sync.pode_tentar(agora):
            try:
                sincronizar()
                ultimo_sync = agora
                retry_sync.sucesso()
            except Exception:
                metricas.incrementar("sincronizacoes_falhas_total")
                espera = retry_sync.falhou(agora)
                log.exception("sincronização falhou; tenta de novo em %.0f s", espera,
                              extra={"falhas_seguidas": retry_sync.falhas, "espera_s": round(espera, 1)})
        try:
            with trava:
                prontos = rastreador.descarregar(datetime.now(timezone.utc))
            emitir(prontos)
            if retry_envio.pode_tentar(agora):
                adiou[0] = False
                fila.esvaziar(enviar)
                if adiou[0]:
                    espera = retry_envio.falhou(agora)
                    log.warning("envio adiado; próxima tentativa em %.0f s", espera,
                                extra={"falhas_seguidas": retry_envio.falhas, "espera_s": round(espera, 1)})
                else:
                    retry_envio.sucesso()
            metricas.definir("fila_pendentes", len(fila.pendentes()))
            metricas.definir("fila_mais_antiga_s", fila.mais_antigo_s(time.time()))
            metricas.definir("fila_rejeitados", len(list(fila.rejeitados.glob("*.json"))))
        except Exception:
            log.exception("ciclo de envio falhou; tenta de novo em 5 s")
        time.sleep(5)


if __name__ == "__main__":
    main()
