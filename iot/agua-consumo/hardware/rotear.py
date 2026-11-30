# -*- coding: utf-8 -*-
"""
Roteia agua.kicad_pcb com o Freerouting (sem interface grafica):
  1. exporta agua.dsn pela API do pcbnew;
  2. roda o Freerouting e gera agua.ses;
  3. importa o .ses, preenche as zonas de GND e salva agua.kicad_pcb.

Rodar com o Python do KiCad 10, depois de gerar_pcb.py:
  "C:\\Users\\OEM\\AppData\\Local\\Programs\\KiCad\\10.0\\bin\\python.exe" rotear.py [passes]
"""

import os
import subprocess
import sys

import pcbnew

AQUI = os.path.dirname(os.path.abspath(__file__))
PCB = os.path.join(AQUI, "agua.kicad_pcb")
DSN = os.path.join(AQUI, "agua.dsn")
SES = os.path.join(AQUI, "agua.ses")
JAVA = r"C:\Program Files\Eclipse Adoptium\jre-25.0.5.10002-hotspot\bin\java.exe"
FREEROUTING = r"C:\Users\OEM\tools\freerouting\freerouting-2.6.0.jar"


def main():
    passes = sys.argv[1] if len(sys.argv) > 1 else "20"
    board = pcbnew.LoadBoard(PCB)
    if not pcbnew.ExportSpecctraDSN(board, DSN):
        raise SystemExit("falha ao exportar o DSN")

    cmd = [JAVA, "-jar", FREEROUTING, "-de", DSN, "-do", SES, "-mp", passes, "--gui.enabled=false"]
    print(" ".join(cmd))
    r = subprocess.run(cmd, capture_output=True, text=True)
    print(r.stdout[-3000:])
    if r.returncode != 0 or not os.path.exists(SES):
        print(r.stderr[-3000:])
        raise SystemExit("Freerouting falhou")

    board = pcbnew.LoadBoard(PCB)
    if not pcbnew.ImportSpecctraSES(board, SES):
        raise SystemExit("falha ao importar o SES")
    filler = pcbnew.ZONE_FILLER(board)
    filler.Fill(board.Zones())
    board.Save(PCB)
    for f in (DSN, SES):
        os.remove(f)
    print(f"roteado: {len(board.GetTracks())} trilhas/vias")


if __name__ == "__main__":
    main()
