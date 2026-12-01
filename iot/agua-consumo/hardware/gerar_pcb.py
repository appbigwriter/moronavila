# -*- coding: utf-8 -*-
"""
Gera agua.kicad_pcb a partir de agua.net: contorno, posicionamento, zonas de
GND e regras. NAO roteia (nao ha Freerouting instalado): as trilhas ficam
como pendencia e o DRC reporta as conexoes nao roteadas.

Rodar com o Python do KiCad 10 (tem o modulo pcbnew):
  "C:\\Users\\OEM\\AppData\\Local\\Programs\\KiCad\\10.0\\bin\\python.exe" gerar_pcb.py
"""

import json
import os
import re

import pcbnew

AQUI = os.path.dirname(os.path.abspath(__file__))
FP_DIR = r"C:\Users\OEM\AppData\Local\Programs\KiCad\10.0\share\kicad\footprints"
NET = os.path.join(AQUI, "agua.net")
SAIDA = os.path.join(AQUI, "agua.kicad_pcb")

# Placa (mm). Origem da placa em (ORX, ORY) na folha.
W, H = 112.0, 80.0
ORX, ORY = 50.0, 50.0


def mm(v):
    return pcbnew.FromMM(v)


def pt(x, y):
    return pcbnew.VECTOR2I(mm(ORX + x), mm(ORY + y))


# ------------------------------------------------------------ netlist
def ler_netlist(caminho):
    t = open(caminho, encoding="utf8").read()
    comps = {}
    for m in re.finditer(r'\(comp\s+\(ref\s+"([^"]+)"\)\s+\(value\s+"([^"]*)"\).*?\(footprint\s+"([^"]*)"\)',
                         t, re.S):
        comps[m.group(1)] = (m.group(2), m.group(3))
    nets = {}
    i = t.find("(nets")
    for blk in re.split(r"\(net\s+\(code", t[i:])[1:]:
        nome = re.search(r'\(name\s+"([^"]*)"', blk).group(1)
        for ref, pino in re.findall(r'\(node\s+\(ref\s+"([^"]+)"\)\s+\(pin\s+"([^"]+)"\)', blk):
            nets[(ref, pino)] = nome
    return comps, nets


# ------------------------------------------------------------ posicoes
# (x, y, rotacao em graus) do centro/origem do encapsulamento, em mm a partir
# do canto superior esquerdo da placa. "B" no fim = lado de baixo.
POS = {
    # bateria no alto, + (pad 1) do lado do carregador
    "BT1": (86.0, 13.0, 180),
    # furos M3 nos cantos
    "H1": (3.5, 3.5, 0), "H2": (W - 3.5, 3.5, 0), "H3": (3.5, H - 3.5, 0), "H4": (W - 3.5, H - 3.5, 0),
    # entrada de energia na borda direita (aberturas para fora)
    "J2": (W - 6.4, 14.0, 90),   # USB-C
    "J1": (W - 7.0, 30.5, 90),   # borne 5 V
    # carregador e caminho de energia (abaixo da bateria)
    "C1": (89.0, 27.5, 90),
    "D1": (85.0, 28.0, 90),
    "R5": (89.0, 31.5, 90),
    "Q1": (85.0, 35.0, 0),
    "U4": (80.5, 28.0, 0),
    "R3": (80.5, 31.5, 0),
    "C2": (76.5, 28.0, 90),
    "LED2": (80.5, 34.0, 0),
    "R4": (77.0, 34.0, 0),
    "C3": (72.5, 28.0, 90),
    # regulador (SOT-223) mais abaixo, longe da bateria
    "U3": (66.0, 40.0, 0),
    "C4": (60.5, 40.0, 90),
    "C5": (71.5, 40.0, 90),
    # USB CC
    "R1": (W - 9.5, 22.0, 90),
    "R2": (W - 11.5, 22.0, 90),
    # ESP32-C3 na borda direita (U.FL na borda)
    "U1": (W - 0.5 - 9.75, 44.0, 0),
    "C6": (80.0, 39.0, 90),
    "C7": (82.0, 39.0, 90),
    "R8": (86.5, 39.0, 90),
    "R9": (88.5, 39.0, 90),
    "R6": (80.0, 43.5, 90),
    "C8": (78.0, 43.5, 90),
    "R7": (76.0, 43.5, 90),
    "SW2": (86.0, 47.5, 0),
    "SW1": (86.0, 54.5, 0),
    "LED1": (W - 9.0, 54.5, 0),
    "R10": (W - 12.5, 54.5, 0),
    # tensao da bateria
    "R11": (60.0, 28.0, 90),
    "Q2": (60.0, 32.0, 0),
    "Q3": (55.5, 28.0, 0),
    "R12": (55.5, 31.5, 0),
    "R13": (51.5, 28.0, 90),
    "R14": (49.5, 28.0, 90),
    "C9": (47.5, 28.0, 90),
    # Schmitt triggers
    "U5": (30.0, 50.0, 90),
    "C10": (30.0, 45.0, 0),
    "U6": (68.0, 50.0, 90),
    "C11": (73.5, 50.0, 90),
    # alimentacao dos sensores: polyfuse + 10 uF por grupo de 4
    "F1": (12.0, 50.0, 0),
    "C12": (12.0, 53.5, 0),
    "F2": (50.0, 50.0, 0),
    "C13": (50.0, 53.5, 0),
    # limitacao de corrente (10 R) e TVS de cada trilho de sensores
    "R41": (20.5, 50.0, 0),
    "D2": (20.5, 54.5, 0),
    "R42": (58.5, 50.0, 0),
    "D3": (58.5, 54.5, 0),
}

# Bornes dos sensores (3 vias: 3V3, GND, sinal) na borda de baixo, canal 1 a 8
# da esquerda para a direita, cada um com a protecao (pull-up, R serie, C)
# logo acima e os TVS entre canais.
PASSO = 12.0
X0 = 10.75            # pino 1 do canal 1
Y_BORNE = H - 5.6     # linha dos pinos; abertura do borne voltada para a borda
for ch in range(1, 9):
    x1 = X0 + PASSO * (ch - 1)
    cx = x1 + 7.0     # coluna da protecao sobre o pino de sinal (pino 3)
    POS[f"J{ch + 2}"] = (x1, Y_BORNE, 0)
    POS[f"R{13 + 2 * ch}"] = (cx - 1.3, 64.5, 90)   # pull-up 10 k
    POS[f"R{14 + 2 * ch}"] = (cx + 1.3, 64.5, 90)   # serie 1 k
    POS[f"C{13 + ch}"] = (cx, 59.5, 0)              # filtro 100 nF
CX = [X0 + PASSO * i + 7.0 for i in range(8)]
POS["U7"] = ((CX[1] + CX[2]) / 2, 64.5, 0)   # canais 1-4
POS["U8"] = ((CX[5] + CX[6]) / 2, 64.5, 0)   # canais 5-8


def main():
    comps, nets = ler_netlist(NET)
    faltando = sorted(set(comps) - set(POS))
    if faltando:
        raise SystemExit(f"sem posicao: {faltando}")

    board = pcbnew.BOARD()
    board.SetCopperLayerCount(2)

    # regras (classe padrao): isolacao 0,2 mm, trilha 0,25 mm, via 0,6/0,3
    ds = board.GetDesignSettings()
    ds.m_MinClearance = mm(0.2)
    ds.m_TrackMinWidth = mm(0.2)
    ds.m_ViasMinSize = mm(0.6)
    ds.m_MinThroughDrill = mm(0.2)   # vias termicas do modulo (0,2 mm)
    ds.m_CopperEdgeClearance = mm(0.5)
    nc = ds.m_NetSettings.GetDefaultNetclass()
    nc.SetClearance(mm(0.2))
    nc.SetTrackWidth(mm(0.25))
    nc.SetViaDiameter(mm(0.6))
    nc.SetViaDrill(mm(0.3))

    # redes
    netinfo = {}
    for nome in sorted(set(nets.values())):
        ni = pcbnew.NETINFO_ITEM(board, nome)
        board.Add(ni)
        netinfo[nome] = ni

    # encapsulamentos
    for ref in sorted(comps):
        valor, fp_id = comps[ref]
        lib, nome = fp_id.split(":")
        fp = pcbnew.FootprintLoad(os.path.join(FP_DIR, lib + ".pretty"), nome)
        if fp is None:
            raise SystemExit(f"encapsulamento nao encontrado: {fp_id}")
        fp.SetFPIDAsString(fp_id)
        fp.SetReference(ref)
        fp.SetValue(valor)
        x, y, rot = POS[ref]
        fp.SetPosition(pt(x, y))
        fp.SetOrientationDegrees(rot)
        board.Add(fp)
        for pad in fp.Pads():
            n = nets.get((ref, pad.GetNumber()))
            if n:
                pad.SetNet(netinfo[n])
                # GND do USB-C (pads estreitos) e do regulador (dissipa pelo cobre): ligacao cheia
                if ref in ("J2", "U3") and n == "GND":
                    pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
        # bornes dos hidrometros: o numero do canal no silk substitui a referencia
        if ref in {f"J{c + 2}" for c in range(1, 9)}:
            fp.Reference().SetVisible(False)
        # referencias menores para caber entre os passivos
        if ref[0] in "RC" or ref.startswith(("LED", "Q")):
            fp.Reference().SetTextSize(pcbnew.VECTOR2I(mm(0.8), mm(0.8)))
            fp.Reference().SetTextThickness(mm(0.12))

    # contorno
    cantos = [(0, 0), (W, 0), (W, H), (0, H)]
    for (x1, y1), (x2, y2) in zip(cantos, cantos[1:] + cantos[:1]):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(pt(x1, y1))
        s.SetEnd(pt(x2, y2))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(mm(0.1))
        board.Add(s)

    # zonas de GND nas duas faces
    for camada in (pcbnew.F_Cu, pcbnew.B_Cu):
        z = pcbnew.ZONE(board)
        z.SetLayer(camada)
        z.SetNet(netinfo["GND"])
        z.SetLocalClearance(mm(0.3))
        z.SetMinThickness(mm(0.25))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
        z.SetIsFilled(False)
        ol = z.Outline()
        ol.NewOutline()
        for x, y in [(0.5, 0.5), (W - 0.5, 0.5), (W - 0.5, H - 0.5), (0.5, H - 0.5)]:
            ol.Append(mm(ORX + x), mm(ORY + y))
        board.Add(z)

    # textos na serigrafia
    def texto(s, x, y, tam=1.0, camada=pcbnew.F_SilkS):
        t = pcbnew.PCB_TEXT(board)
        t.SetText(s)
        t.SetPosition(pt(x, y))
        t.SetLayer(camada)
        t.SetTextSize(pcbnew.VECTOR2I(mm(tam), mm(tam)))
        t.SetTextThickness(mm(tam * 0.15))
        board.Add(t)

    for ch in range(1, 9):
        texto(str(ch), X0 + PASSO * (ch - 1) + 3.5, Y_BORNE - 4.6, 1.2)
    texto("MoronaVila agua rev. A (TCRT5000)", 24.0, 28.5, 1.0)
    # remover depois de rotear (rotear.py) e conferir o DRC
    texto("NAO ROTEADO - NAO FABRICAR", 24.0, 31.0, 1.0)
    texto("5V", W - 2.5, 36.0, 1.0)

    filler = pcbnew.ZONE_FILLER(board)
    filler.Fill(board.Zones())

    board.Save(SAIDA)

    # Regras de projeto ficam no .kicad_pro (o kicad-cli le de la no DRC).
    # Furo minimo 0,2 mm por causa das vias termicas do modulo ESP32-C3.
    pro = {
        "board": {"design_settings": {"rules": {
            "min_clearance": 0.2, "min_copper_edge_clearance": 0.5,
            "min_hole_clearance": 0.25, "min_hole_to_hole": 0.25,
            "min_through_hole_diameter": 0.2, "min_track_width": 0.2,
            "min_via_annular_width": 0.1, "min_via_diameter": 0.5,
            "min_text_height": 0.8, "min_text_thickness": 0.08,
        }}},
        "net_settings": {"classes": [{
            "name": "Default", "clearance": 0.2, "track_width": 0.25,
            "via_diameter": 0.6, "via_drill": 0.3,
        }], "meta": {"version": 3}},
        "meta": {"filename": "agua.kicad_pro", "version": 1},
    }
    with open(os.path.join(AQUI, "agua.kicad_pro"), "w", encoding="utf8") as f:
        json.dump(pro, f, indent=2)

    # Tabela de bibliotecas do projeto (so as usadas), para o DRC achar os
    # encapsulamentos sem depender da configuracao global do KiCad.
    libs = sorted({fp.split(":")[0] for _, fp in comps.values()})
    with open(os.path.join(AQUI, "fp-lib-table"), "w", encoding="utf8") as f:
        f.write("(fp_lib_table\n  (version 7)\n")
        for lib in libs:
            f.write(f'  (lib (name "{lib}")(type "KiCad")(uri "${{KICAD10_FOOTPRINT_DIR}}/{lib}.pretty")'
                    '(options "")(descr ""))\n')
        f.write(")\n")
    print(f"salvo {SAIDA}: {len(comps)} encapsulamentos, {len(netinfo)} redes")


if __name__ == "__main__":
    main()
