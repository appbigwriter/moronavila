# -*- coding: utf-8 -*-
"""
Roteamento com o Freerouting, em tres passos (o Freerouting roda pelo shell,
fora do Python):

  1. "C:\\Users\\OEM\\AppData\\Local\\Programs\\KiCad\\10.0\\bin\\python.exe" rotear.py exportar
       -> agua.dsn
  2. "C:\\Program Files\\Eclipse Adoptium\\jre-25.0.5.10002-hotspot\\bin\\java.exe" -jar
       C:\\Users\\OEM\\tools\\freerouting\\freerouting-2.6.0.jar -de agua.dsn -do agua.ses -mp 20
       --gui.enabled=false
  3. "...\\python.exe" rotear.py importar
       -> importa agua.ses em agua.kicad_pcb, preenche as zonas de GND e apaga .dsn/.ses

Rodar depois de gerar_pcb.py (que recria a placa sem trilhas).
"""

import os
import sys

import pcbnew

AQUI = os.path.dirname(os.path.abspath(__file__))
PCB = os.path.join(AQUI, "agua.kicad_pcb")
DSN = os.path.join(AQUI, "agua.dsn")
SES = os.path.join(AQUI, "agua.ses")


def exportar():
    board = pcbnew.LoadBoard(PCB)
    if not pcbnew.ExportSpecctraDSN(board, DSN):
        raise SystemExit("falha ao exportar o DSN")
    print(f"exportado {DSN}")


def importar():
    board = pcbnew.LoadBoard(PCB)
    if not pcbnew.ImportSpecctraSES(board, SES):
        raise SystemExit("falha ao importar o SES")
    filler = pcbnew.ZONE_FILLER(board)
    filler.Fill(board.Zones())
    board.Save(PCB)
    for f in (DSN, SES):
        if os.path.exists(f):
            os.remove(f)
    trilhas = sum(1 for t in board.GetTracks() if t.GetClass() == "PCB_TRACK")
    vias = sum(1 for t in board.GetTracks() if t.GetClass() == "PCB_VIA")
    print(f"importado: {trilhas} trilhas, {vias} vias")


if __name__ == "__main__":
    {"exportar": exportar, "importar": importar}[sys.argv[1]]()
