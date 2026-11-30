# BOM e posicionamento (CPL) no formato da JLCPCB, a partir de energia.kicad_pcb.
# Rodar com o Python do KiCad 10:
#   "C:\Users\OEM\AppData\Local\Programs\KiCad\10.0\bin\python.exe" gerar_fabricacao.py
#
# Códigos LCSC: só os conferidos (nome da peça devolvido pela própria LCSC/EasyEDA em
# 30/11/2026). Os vazios ficam para conferir antes do pedido (docs/pendencias.md).

import csv
import os
from collections import OrderedDict

import pcbnew

AQUI = os.path.dirname(os.path.abspath(__file__))
SAIDA = os.path.join(AQUI, "fabricacao", "rev-a")
X0, Y0, ALT = 100.0, 100.0, 45.0  # canto superior esquerdo e altura da placa (mm)

# (valor, footprint) -> código LCSC conferido
LCSC = {
    ("AP2112K-3.3", "SOT-23-5"): "C51118",
    ("SP3485EN", "SOIC-8_3.9x4.9mm_P1.27mm"): "C8963",
    ("SS14", "D_SMA"): "C2480",
    ("I2C", "JST_SH_SM04B-SRSS-TB_1x04-1MP_P1.00mm_Horizontal"): "C160404",
    ("BOOT", "SW_SPST_B3U-1000P"): "C231329",
    ("RESET", "SW_SPST_B3U-1000P"): "C231329",
}

# Peças que a montadora não coloca (soldar à mão ou montagem THT à parte)
THT = {"J1", "J3", "F1", "RV1", "PS1"}
# Jumper de solda: é cobre da própria placa, não é peça
SEM_PECA = {"JP1"}


def main():
    os.makedirs(SAIDA, exist_ok=True)
    board = pcbnew.LoadBoard(os.path.join(AQUI, "energia.kicad_pcb"))
    fps = sorted(board.GetFootprints(), key=lambda f: (f.GetReference()[0], len(f.GetReference()), f.GetReference()))

    grupos = OrderedDict()
    for fp in fps:
        chave = (fp.GetValue(), str(fp.GetFPID().GetLibItemName()))
        grupos.setdefault(chave, []).append(fp.GetReference())

    with open(os.path.join(SAIDA, "BOM-energia-rev-a.csv"), "w", newline="", encoding="utf8") as f:
        w = csv.writer(f)
        w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #", "Qtd", "Observacao"])
        for (valor, fpn), refs in grupos.items():
            if set(refs) <= SEM_PECA:
                w.writerow([valor, ",".join(refs), fpn, "", len(refs), "jumper de solda na placa, sem peca"])
                continue
            obs = "THT, soldar a mao" if set(refs) <= THT else ""
            if not LCSC.get((valor, fpn)):
                obs = (obs + "; " if obs else "") + "codigo LCSC a conferir"
            w.writerow([valor, ",".join(refs), fpn, LCSC.get((valor, fpn), ""), len(refs), obs])

    with open(os.path.join(SAIDA, "CPL-energia-rev-a.csv"), "w", newline="", encoding="utf8") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        for fp in fps:
            if fp.GetReference() in THT | SEM_PECA:
                continue
            p = fp.GetPosition()
            x = pcbnew.ToMM(p.x) - X0
            y = (Y0 + ALT) - pcbnew.ToMM(p.y)  # origem no canto inferior esquerdo, Y para cima
            camada = "Top" if fp.GetLayer() == pcbnew.F_Cu else "Bottom"
            rot = fp.GetOrientationDegrees() % 360
            w.writerow([fp.GetReference(), f"{x:.3f}mm", f"{y:.3f}mm", camada, f"{rot:.0f}"])
    print("BOM:", len(grupos), "linhas;", "CPL:", len([f for f in fps if f.GetReference() not in THT | SEM_PECA]), "peças")


if __name__ == "__main__":
    main()
