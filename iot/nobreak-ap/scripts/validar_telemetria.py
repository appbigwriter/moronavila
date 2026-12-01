#!/usr/bin/env python3
"""Valida mensagens de telemetria do mini nobreak contra docs/contrato-mqtt.md.

Serve para o agente local (descartar lixo antes de gravar no banco) e para
conferir, na bancada, o que a placa realmente publica.

Uso:
    python scripts/validar_telemetria.py amostra.json          # um objeto ou uma lista
    mosquitto_sub -t 'moronavila/nobreak-ap/+/telemetria' -C 1 | python scripts/validar_telemetria.py -
Sai com código 1 se alguma mensagem tiver erro. Avisos (coerência duvidosa)
não alteram o código de saída.
"""
import json
import re
import sys

ALERTAS = ("bateria_baixa", "temperatura_alta", "saida_cortada", "trocar_celulas",
           "sensor_temperatura", "medidor", "sobrecorrente")
EVENTOS = ("queda", "volta", "corte", "religamento", "alerta", "teste_inicio", "teste_fim", "carga_completa")
MOTIVOS_FIM = ("concluido", "cancelado", "queda_real", "tensao_minima", "carga_minima", "medidor_falhou")
RECUSAS = ("sem_rede", "bateria_insuficiente", "duracao_invalida", "teste_em_andamento")


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def validar(msg, capacidade_nominal_wh=38.4):
    """Devolve (erros, avisos) de uma mensagem já convertida de JSON."""
    erros, avisos = [], []
    if not isinstance(msg, dict):
        return ["a mensagem precisa ser um objeto JSON"], avisos

    def exige(campo, tipo_ok, descricao, anulavel=False):
        if campo not in msg:
            erros.append(f"falta o campo '{campo}'")
            return False
        v = msg[campo]
        if v is None and anulavel:
            return False
        if not tipo_ok(v):
            erros.append(f"'{campo}' precisa ser {descricao}")
            return False
        return True

    def faixa(campo, lo, hi, anulavel=False):
        if exige(campo, _num, "número", anulavel) and not (lo <= msg[campo] <= hi):
            erros.append(f"'{campo}'={msg[campo]} fora de {lo} a {hi}")

    if exige("id", lambda v: isinstance(v, str), "texto") and not re.fullmatch(r"[0-9A-F]{6}", msg["id"]):
        erros.append("'id' precisa ter 6 dígitos hexadecimais maiúsculos")
    exige("fw", lambda v: isinstance(v, str) and v != "", "texto não vazio")
    for b in ("rede", "saida", "carregador", "calibrado"):
        exige(b, lambda v: isinstance(v, bool), "verdadeiro/falso")
    faixa("bateria_v", 0.0, 20.0, anulavel=True)
    faixa("corrente_a", -20.0, 20.0, anulavel=True)
    faixa("bateria_pct", 0, 100)
    faixa("carga_w", 0.0, 300.0)
    faixa("temp_c", -30.0, 100.0, anulavel=True)
    faixa("vin_v", 0.0, 30.0)
    faixa("energia_wh", 0.0, 500.0)
    faixa("potencia_ref_w", 0.0, 300.0)
    faixa("wh_carregados", 0.0, 1e9)
    faixa("wh_descarregados", 0.0, 1e9)
    faixa("ts_ms", 0, 2**32 - 1)
    if exige("autonomia_min", lambda v: isinstance(v, int) and not isinstance(v, bool), "inteiro ou null", True):
        if msg["autonomia_min"] < 0:
            erros.append("'autonomia_min' negativa (deve ser null quando não há estimativa)")
    if "capacidade_medida_wh" in msg:
        faixa("capacidade_medida_wh", 1.0, 500.0)
    # Campos de diagnóstico (firmware depois da US-34): opcionais para aceitar mensagens antigas
    if "bateria_w" in msg:
        faixa("bateria_w", -300.0, 300.0, anulavel=True)
    if "capacidade_nominal_wh" in msg:
        faixa("capacidade_nominal_wh", 1.0, 500.0)
    if "reserva_wh" in msg:
        faixa("reserva_wh", 0.0, 500.0)
    if "uptime_s" in msg:
        faixa("uptime_s", 0, 2**32 - 1)
    if "rssi_dbm" in msg:
        faixa("rssi_dbm", -127, 0, anulavel=True)
    if "heap_livre_b" in msg:
        faixa("heap_livre_b", 0, 2**32 - 1)

    al = msg.get("alertas")
    if not isinstance(al, dict):
        erros.append("falta o objeto 'alertas'")
    else:
        for nome in ALERTAS:
            if nome not in al:
                erros.append(f"alertas: falta '{nome}'")
            elif not isinstance(al[nome], bool):
                erros.append(f"alertas.{nome} precisa ser verdadeiro/falso")
        for nome in al:
            if nome not in ALERTAS:
                erros.append(f"alertas: '{nome}' não consta no contrato")

    t = msg.get("teste")
    if not isinstance(t, dict) or not isinstance(t.get("ativo"), bool):
        erros.append("'teste' precisa ser objeto com 'ativo' verdadeiro/falso")
    elif t["ativo"]:
        for c in ("decorrido_s", "duracao_s"):
            if not _num(t.get(c)):
                erros.append(f"teste ativo sem '{c}'")
        if _num(t.get("decorrido_s")) and _num(t.get("duracao_s")) and t["decorrido_s"] > t["duracao_s"] + 5:
            avisos.append("teste: decorrido_s maior que duracao_s")

    ev = msg.get("eventos")
    if ev is not None:
        if not isinstance(ev, list) or not ev:
            erros.append("'eventos' só aparece como lista não vazia")
        else:
            for e in ev:
                if e not in EVENTOS:
                    erros.append(f"evento desconhecido: {e!r}")
            if "teste_fim" in ev and "resultado_teste" not in msg:
                erros.append("evento teste_fim sem 'resultado_teste'")
    if "resultado_teste" in msg:
        r = msg["resultado_teste"]
        if not isinstance(r, dict):
            erros.append("'resultado_teste' precisa ser objeto")
        else:
            if r.get("motivo_fim") not in MOTIVOS_FIM:
                erros.append(f"resultado_teste.motivo_fim inválido: {r.get('motivo_fim')!r}")
            if not isinstance(r.get("valido"), bool):
                erros.append("resultado_teste.valido precisa ser verdadeiro/falso")
            if "pct_inicial" in r and "pct_final" in r and _num(r["pct_inicial"]) and _num(r["pct_final"]):
                if r["pct_final"] > r["pct_inicial"]:
                    avisos.append("resultado_teste: pct_final maior que pct_inicial")
    if "teste_recusado" in msg and msg["teste_recusado"] not in RECUSAS:
        erros.append(f"teste_recusado inválido: {msg['teste_recusado']!r}")

    if erros:
        return erros, avisos
    # Coerência entre campos (só avisos: podem acontecer em transições)
    # Durante o teste de autonomia o buck está desligado: com rede e carga na bateria é normal.
    if msg["rede"] and msg["carga_w"] > 0.5 and not msg["teste"].get("ativo"):
        avisos.append("rede presente mas carga_w > 0 (a carga deveria vir da fonte)")
    if _num(msg.get("corrente_a")) and msg["corrente_a"] >= 0 and msg["carga_w"] > 0.5:
        avisos.append("corrente_a não negativa mas carga_w > 0")
    if al["saida_cortada"] == msg["saida"]:
        avisos.append("alertas.saida_cortada contradiz 'saida'")
    if msg["bateria_v"] is None and not al["medidor"]:
        avisos.append("bateria_v null sem o alerta 'medidor'")
    if msg.get("bateria_w") is not None and msg["bateria_w"] > 0.5 and msg["carga_w"] > 0.5:
        avisos.append("bateria_w positivo (carregando) mas carga_w > 0")
    if msg["temp_c"] is None and not al["sensor_temperatura"]:
        avisos.append("temp_c null sem o alerta 'sensor_temperatura'")
    if capacidade_nominal_wh > 0:
        esperado = 100.0 * msg["energia_wh"] / capacidade_nominal_wh
        if msg["calibrado"] and abs(esperado - msg["bateria_pct"]) > 3.0 and "capacidade_medida_wh" not in msg:
            avisos.append(f"bateria_pct={msg['bateria_pct']} não bate com energia_wh ({esperado:.0f} %)")
    if msg["teste"].get("ativo") and msg["carregador"]:
        avisos.append("teste ativo com o carregador habilitado")
    if not msg["rede"] and msg["carregador"]:
        avisos.append("sem rede e com o carregador habilitado")
    return erros, avisos


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 2
    texto = sys.stdin.read() if argv[1] == "-" else open(argv[1], encoding="utf-8").read()
    try:
        dados = json.loads(texto)
    except ValueError as e:
        print("ERRO JSON inválido:", e)
        return 1
    mensagens = dados if isinstance(dados, list) else [dados]
    ruim = False
    for n, m in enumerate(mensagens, 1):
        erros, avisos = validar(m)
        for e in erros:
            print(f"#{n} ERRO {e}")
        for a in avisos:
            print(f"#{n} aviso {a}")
        ruim = ruim or bool(erros)
    print(f"{len(mensagens)} mensagem(ns), {'com erros' if ruim else 'sem erros'}")
    return 1 if ruim else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
