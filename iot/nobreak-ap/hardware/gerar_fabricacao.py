# -*- coding: utf-8 -*-
"""
BOM e posicionamento (CPL) no formato da JLCPCB, a partir de nobreak.kicad_pcb.
Rodar com o Python do KiCad 10. Grava em fabricacao/rev-a/.

Os Gerbers só são gerados quando o DRC não tiver erro nenhum (a placa ainda
não está roteada; ver docs/pendencias.md).
"""
import csv
import os
from collections import OrderedDict

import pcbnew

AQUI = os.path.dirname(os.path.abspath(__file__))
SAIDA = os.path.join(AQUI, "fabricacao", "rev-a")
board = pcbnew.LoadBoard(os.path.join(AQUI, "nobreak.kicad_pcb"))
# Coordenadas a partir do canto inferior esquerdo da placa, Y para cima.
borda = board.GetBoardEdgesBoundingBox()
X0, Y0 = borda.GetX(), borda.GetBottom()

# Peças que não vão na montagem SMT da JLCPCB (pontos de teste não são peça;
# conectores THT e o eletrolítico podem ir, mas costumam sair mais baratos
# soldados à mão: ficam marcados para decisão).
NAO_MONTAR = {"TestPoint"}
MAO = ("J1", "J2", "J3", "J4", "J5")

os.makedirs(SAIDA, exist_ok=True)
grupos = OrderedDict()
cpl = []
for fp in sorted(board.GetFootprints(), key=lambda f: f.GetReference()):
    ref = fp.GetReference()
    nome_fp = str(fp.GetFPID().GetLibItemName())
    if any(n in nome_fp for n in NAO_MONTAR):
        continue
    chave = (fp.GetValue(), nome_fp)
    grupos.setdefault(chave, []).append(ref)
    pos = fp.GetPosition()
    x = pcbnew.ToMM(pos.x - X0)
    y = pcbnew.ToMM(Y0 - pos.y)
    cpl.append([ref, "%.3f" % x, "%.3f" % y, "Top" if fp.GetLayer() == pcbnew.F_Cu else "Bottom",
                "%.1f" % (fp.GetOrientationDegrees() % 360)])

with open(os.path.join(SAIDA, "nobreak-bom-jlcpcb.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #", "Observacao"])
    for (valor, nome_fp), refs in grupos.items():
        obs = "soldar a mao (THT)" if any(r in MAO for r in refs) else ""
        # Código LCSC em branco: não houve consulta ao estoque na execução.
        w.writerow([valor, ",".join(refs), nome_fp, "", obs])

with open(os.path.join(SAIDA, "nobreak-cpl-jlcpcb.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
    w.writerows(cpl)

print("BOM: %d linhas, CPL: %d peças em %s" % (len(grupos), len(cpl), SAIDA))
