#!/usr/bin/env python3
"""Gera firmware/include/calibracao.h a partir de um JSON de calibração.

Uso (dentro de firmware/):
    python scripts/gerar_calibracao.py                      # lê include/calibracao.json
    python scripts/gerar_calibracao.py outro.json -o saida.h
    python scripts/gerar_calibracao.py --validar calibracao.json   # só confere, não escreve

Só as chaves presentes no JSON viram #define; o resto fica no padrão de
lib/NobreakLogica/src/nobreak_calibracao.h. Os limites abaixo são os mesmos
dos static_assert desse cabeçalho (bateria 4S LiFePO4 com carregador BQ24650
regulando em 14,22 V). Sai com código 1 se algum valor for recusado.
"""
import argparse
import json
import sys
from pathlib import Path

# chave -> (macro, mínimo, máximo, unidade)
LIMITES = {
    "v_corte": ("NOBREAK_CAL_V_CORTE", 10.8, 12.4, "V"),
    "v_religa": ("NOBREAK_CAL_V_RELIGA", 11.3, 13.4, "V"),
    "t_confirma_s": ("NOBREAK_CAL_T_CONFIRMA_S", 1.0, 60.0, "s"),
    "v_presente": ("NOBREAK_CAL_V_PRESENTE", 12.0, 15.0, "V"),
    "v_ausente": ("NOBREAK_CAL_V_AUSENTE", 9.0, 14.0, "V"),
    "t_volta_s": ("NOBREAK_CAL_T_VOLTA_S", 0.5, 30.0, "s"),
    "capacidade_wh": ("NOBREAK_CAL_CAPACIDADE_WH", 5.0, 200.0, "Wh"),
    "reserva_frac": ("NOBREAK_CAL_RESERVA_FRAC", 0.05, 0.30, ""),
    "v_cheia": ("NOBREAK_CAL_V_CHEIA", 13.6, 14.2, "V"),
    "i_fim_carga_a": ("NOBREAK_CAL_I_FIM_CARGA_A", 0.02, 0.5, "A"),
    "t_fim_carga_s": ("NOBREAK_CAL_T_FIM_CARGA_S", 10.0, 600.0, "s"),
    "t_min_carga": ("NOBREAK_CAL_T_MIN_CARGA", 0.0, 10.0, "C"),
    "t_max_carga": ("NOBREAK_CAL_T_MAX_CARGA", 30.0, 45.0, "C"),
    "t_alerta": ("NOBREAK_CAL_T_ALERTA", 35.0, 60.0, "C"),
}

# Padrões do firmware, usados só para conferir as relações entre valores quando
# o JSON define apenas parte deles. Devem seguir nobreak_calibracao.h.
PADROES = {
    "v_corte": 11.6, "v_religa": 12.8, "t_confirma_s": 5.0, "v_presente": 13.0,
    "v_ausente": 12.0, "t_volta_s": 2.0, "capacidade_wh": 38.4, "reserva_frac": 0.10,
    "v_cheia": 14.0, "i_fim_carga_a": 0.10, "t_fim_carga_s": 60.0,
    "t_min_carga": 0.0, "t_max_carga": 45.0, "t_alerta": 50.0,
}


def validar(valores):
    """Devolve a lista de erros (vazia se estiver tudo certo)."""
    erros = []
    for chave, v in valores.items():
        if chave.startswith("_"):
            continue  # comentários no JSON
        if chave not in LIMITES:
            erros.append(f"chave desconhecida: {chave}")
            continue
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            erros.append(f"{chave}: precisa ser número")
            continue
        _, lo, hi, un = LIMITES[chave]
        if not (lo <= v <= hi):
            erros.append(f"{chave}={v}: fora de {lo} a {hi} {un}".rstrip())
    if erros:
        return erros
    ef = {**PADROES, **{k: v for k, v in valores.items() if not k.startswith("_")}}
    if ef["v_religa"] < ef["v_corte"] + 0.5:
        erros.append("v_religa precisa ficar 0,5 V ou mais acima de v_corte")
    if ef["v_religa"] > 13.4:
        erros.append("v_religa acima de 13,4 V")
    if not ef["v_ausente"] < ef["v_presente"]:
        erros.append("v_ausente precisa ser menor que v_presente")
    if ef["t_min_carga"] + 4.0 >= ef["t_max_carga"]:
        erros.append("faixa de carga estreita demais para a histerese de 2 C")
    if not (ef["t_max_carga"] < ef["t_alerta"] <= 60.0):
        erros.append("t_alerta precisa ficar acima de t_max_carga e em no máximo 60 C")
    return erros


def gerar_cabecalho(valores):
    linhas = [
        "// Gerado por scripts/gerar_calibracao.py. Não edite: mude calibracao.json e gere de novo.",
        "// Este arquivo está no .gitignore (vale só para esta placa).",
        "#pragma once",
        "",
    ]
    for chave, (macro, _, _, _) in LIMITES.items():
        if chave in valores and not chave.startswith("_"):
            linhas.append(f"#define {macro} {float(valores[chave])!r}f")
    return "\n".join(linhas) + "\n"


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("json", nargs="?", default=None, help="padrão: include/calibracao.json")
    ap.add_argument("-o", "--saida", default=None, help="padrão: include/calibracao.h")
    ap.add_argument("--validar", action="store_true", help="só confere os valores")
    args = ap.parse_args(argv)

    base = Path(__file__).resolve().parent.parent
    origem = Path(args.json) if args.json else base / "include" / "calibracao.json"
    destino = Path(args.saida) if args.saida else base / "include" / "calibracao.h"
    try:
        valores = json.loads(origem.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"ERRO ao ler {origem}: {e}")
        return 2
    if not isinstance(valores, dict):
        print("ERRO: o JSON precisa ser um objeto {chave: valor}")
        return 2
    erros = validar(valores)
    for e in erros:
        print("ERRO", e)
    if erros:
        return 1
    if args.validar:
        print(f"{origem}: ok ({sum(1 for k in valores if k in LIMITES)} valores)")
        return 0
    destino.write_text(gerar_cabecalho(valores), encoding="utf-8", newline="\n")
    print(f"{destino}: {sum(1 for k in valores if k in LIMITES)} valores gravados")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
