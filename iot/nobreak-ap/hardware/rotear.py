# -*- coding: utf-8 -*-
"""
Ponte entre o KiCad e o Freerouting (rodar com o Python do KiCad 10).

  python.exe rotear.py exportar   -> preenche as zonas e grava nobreak.dsn
  (rodar o Freerouting: java -jar freerouting.jar -de nobreak.dsn -do nobreak.ses -mp 20)
  python.exe rotear.py importar   -> importa nobreak.ses, preenche as zonas e grava a placa
"""
import os
import sys

import pcbnew

AQUI = os.path.dirname(os.path.abspath(__file__))
PCB = os.path.join(AQUI, "nobreak.kicad_pcb")
DSN = os.path.join(AQUI, "nobreak.dsn")
SES = os.path.join(AQUI, "nobreak.ses")


def preencher(board):
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())


def main():
    modo = sys.argv[1] if len(sys.argv) > 1 else ""
    board = pcbnew.LoadBoard(PCB)
    if modo == "exportar":
        # As zonas não vão para o DSN: o Freerouting trataria cada retângulo
        # como cobre cheio e bloquearia os pads de outras redes dentro dele.
        # Ele roteia tudo com trilha fina; as zonas voltam no "importar".
        for z in list(board.Zones()):
            board.Remove(z)
        if not pcbnew.ExportSpecctraDSN(board, DSN):
            sys.exit("falha ao exportar o DSN")
        print("gravado", DSN)
    elif modo == "importar":
        if not pcbnew.ImportSpecctraSES(board, SES):
            sys.exit("falha ao importar o SES")
        preencher(board)
        pcbnew.SaveBoard(PCB, board)
        print("placa roteada gravada:", PCB)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
