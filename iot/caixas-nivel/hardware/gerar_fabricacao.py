# -*- coding: utf-8 -*-
"""
Arquivos de fabricacao no formato JLCPCB (rev. A): BOM e posicionamento (CPL).

Rodar com o Python do KiCad 10:
    "C:\\Users\\OEM\\AppData\\Local\\Programs\\KiCad\\10.0\\bin\\python.exe" gerar_fabricacao.py

Gerber e furacao saem do kicad-cli (ver docs/relatorio-rev-a.md), so com DRC
sem erros.

A coluna "LCSC Part #" fica vazia: os codigos LCSC nao foram conferidos
(sem acesso ao catalogo nesta execucao). Preencher antes do pedido.
"""
import csv
import os
import re

import pcbnew

AQUI = os.path.dirname(os.path.abspath(__file__))
PCB = os.path.join(AQUI, "controlador_bombas.kicad_pcb")
OUT = os.path.join(AQUI, "fabricacao", "rev-a")
OX, OY = 20.0, 20.0     # origem da placa na folha (gerar_pcb.py)

os.makedirs(OUT, exist_ok=True)
board = pcbnew.LoadBoard(PCB)


def ordem(ref):
    m = re.match(r"([A-Z]+)(\d+)", ref)
    return (m.group(1), int(m.group(2))) if m else (ref, 0)


grupos = {}
cpl = []
for fp in sorted(board.GetFootprints(), key=lambda f: ordem(f.GetReference())):
    ref = fp.GetReference()
    if ref.startswith("H"):        # furos de fixacao
        continue
    nome_fp = fp.GetFPID().GetLibItemName().wx_str()
    smd = not any(p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH for p in fp.Pads())
    chave = (fp.GetValue(), nome_fp)
    g = grupos.setdefault(chave, {"refs": [], "smd": smd})
    g["refs"].append(ref)
    pos = fp.GetPosition()
    cpl.append([ref, "%.3fmm" % (pcbnew.ToMM(pos.x) - OX), "%.3fmm" % (-(pcbnew.ToMM(pos.y) - OY)),
                "Top" if fp.GetLayer() == pcbnew.F_Cu else "Bottom",
                "%.1f" % fp.GetOrientationDegrees()])

with open(os.path.join(OUT, "controlador_bombas_BOM_JLCPCB.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #", "Montagem", "Qtd"])
    for (valor, nome_fp), g in sorted(grupos.items(), key=lambda kv: ordem(kv[1]["refs"][0])):
        w.writerow([valor, ",".join(g["refs"]), nome_fp, "",
                    "SMT" if g["smd"] else "THT (manual ou JLC THT)", len(g["refs"])])

with open(os.path.join(OUT, "controlador_bombas_CPL_JLCPCB.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
    w.writerows(cpl)

print("BOM: %d linhas, CPL: %d pecas, em %s" % (len(grupos), len(cpl), OUT))
