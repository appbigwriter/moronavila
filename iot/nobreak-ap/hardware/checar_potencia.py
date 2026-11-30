# -*- coding: utf-8 -*-
"""
Confere, na placa já preenchida, se cada ligação do caminho de potência
(LIGACOES_POTENCIA em gerar_pcb.py) ficou contínua em cobre largo, isto é, se
os dois pads tocam o mesmo pedaço de zona preenchida da rede em F.Cu.
Rodar com o Python do KiCad 10.
"""
import os

import pcbnew

from gerar_pcb import LIGACOES_POTENCIA

AQUI = os.path.dirname(os.path.abspath(__file__))
board = pcbnew.LoadBoard(os.path.join(AQUI, "nobreak.kicad_pcb"))
r_sns = next(f.GetReference() for f in board.GetFootprints() if f.GetValue().startswith("40m"))


def pad(ref, num):
    ref = r_sns if ref == "R_SNS" else ref
    fp = board.FindFootprintByReference(ref)
    return next(p for p in fp.Pads() if p.GetNumber() == num)


def pedacos(rede):
    """Polígonos preenchidos da rede em F.Cu."""
    out = []
    for z in board.Zones():
        if z.GetNetname() == rede and z.GetLayer() == pcbnew.F_Cu:
            fill = z.GetFilledPolysList(pcbnew.F_Cu)
            for i in range(fill.OutlineCount()):
                out.append(fill.Outline(i))
    return out


def toca(contorno, p):
    poly = p.GetEffectivePolygon(pcbnew.F_Cu)
    for i in range(poly.OutlineCount()):
        o = poly.Outline(i)
        for k in range(o.PointCount()):
            if contorno.PointInside(o.CPoint(k), 1):
                return True
    return contorno.PointInside(p.GetPosition(), 1)


ok = 0
for lig in LIGACOES_POTENCIA:
    (ra, na), (rb, nb), larg = lig[:3]
    pa, pb = pad(ra, na), pad(rb, nb)
    rede = pa.GetNetname()
    cont = any(toca(c, pa) and toca(c, pb) for c in pedacos(rede))
    ok += cont
    print("%-10s %s.%s -> %s.%s (%.1f mm): %s" % (rede, ra, na, rb, nb, larg, "contínua" if cont else "INTERROMPIDA"))
print("%d de %d ligações de potência contínuas em zona" % (ok, len(LIGACOES_POTENCIA)))
