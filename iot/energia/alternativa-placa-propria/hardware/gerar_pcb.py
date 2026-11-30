# Gera energia.kicad_pcb a partir de energia.net: contorno 60 x 45 mm, posição de
# cada peça, recorte de isolação, área proibida sob o PS1, zonas de GND e regras.
# NÃO roteia (não há Freerouting): as ligações ficam como "não roteadas" no DRC.
#
# Rodar com o Python que vem com o KiCad 10 (tem o módulo pcbnew):
#   "C:\Users\OEM\AppData\Local\Programs\KiCad\10.0\bin\python.exe" gerar_pcb.py

import json
import os
import re

import pcbnew

AQUI = os.path.dirname(os.path.abspath(__file__))
FP_DIR = r"C:\Users\OEM\AppData\Local\Programs\KiCad\10.0\share\kicad\footprints"
NET = os.path.join(AQUI, "energia.net")
PCB = os.path.join(AQUI, "energia.kicad_pcb")

# Origem da placa (canto superior esquerdo) no plano do KiCad
X0, Y0 = 100.0, 100.0
LARG, ALT = 60.0, 45.0

# Faixa de isolação entre rede e lógica: x de 18 a 24 mm (6 mm), recorte no meio.
BARREIRA = (18.0, 24.0)
RECORTE = (20.25, 21.75, 4.0, 41.0)  # x1, x2, y1, y2 (mm)


def mm(v):
    return pcbnew.FromMM(v)


def pt(x, y):
    return pcbnew.VECTOR2I(mm(X0 + x), mm(Y0 + y))


# --------------------------------------------------------------- netlist
def ler_netlist(caminho):
    t = open(caminho, encoding="utf8").read()
    comps = {}
    corpo = t[t.index("(components"):t.index("(nets")]
    for m in re.finditer(r'\(comp\s+\(ref "([^"]+)"\)\s+\(value "([^"]*)"\).*?\(footprint "([^"]*)"\)',
                         corpo, re.S):
        comps[m.group(1)] = (m.group(2), m.group(3))
    nets = {}
    corpo = t[t.index("(nets"):]
    for m in re.finditer(r'\(net\s+\(code "?\d+"?\)\s+\(name "([^"]*)"\)(.*?)(?=\(net\s+\(code|\Z)', corpo, re.S):
        nets[m.group(1)] = re.findall(r'\(ref "([^"]+)"\)\s+\(pin "([^"]+)"\)', m.group(2))
    return comps, nets


# --------------------------------------------------------------- posições (mm, graus)
# Área da rede: x < 18. Lógica: x > 24. PS1 atravessa a barreira (AC à esquerda, DC à direita).
POS = {
    # rede (x < 18)
    "J1": (9.0, 6.0, 180),     # borne L N na borda superior esquerda, entrada do fio para cima
    "RV1": (14.0, 13.5, 90),
    "F1": (3.0, 16.3, 0),
    "PS1": (6.0, 30.5, 0),     # pinos AC em x=6; pinos DC em x=35,08 (lado da lógica)
    # lógica, faixa de cima: USB-C na borda, módulo com o U.FL na borda superior direita
    "J2": (31.0, 4.3, 180),
    "U1": (50.0, 8.5, 0),
    "C4": (38.3, 2.5, 90),
    "C5": (38.3, 6.0, 90),
    "D2": (29.5, 11.5, 0),
    "R3": (35.0, 10.8, 0),
    "R4": (35.0, 12.8, 0),
    "R7": (38.6, 10.0, 0),
    "R8": (38.6, 12.0, 0),
    "R5": (26.0, 15.3, 0),
    "C6": (29.5, 15.3, 0),
    "R6": (33.0, 15.3, 0),
    "R11": (36.5, 15.3, 0),
    "R12": (39.3, 17.5, 90),
    "SW2": (27.0, 19.5, 0),
    "SW1": (33.0, 19.5, 0),
    # bloco de baixo à direita: expansão, LEDs, alimentação 5 V / 3,3 V
    "J4": (44.0, 19.2, 0),
    "R9": (49.8, 17.0, 0),
    "LED1": (53.3, 17.0, 0),
    "R10": (49.8, 19.0, 0),
    "LED2": (53.3, 19.0, 0),
    "C2": (43.7, 24.0, 0),
    "U2": (43.7, 27.0, 0),
    "C3": (43.7, 30.5, 0),
    "C1": (43.7, 33.0, 0),
    "D1": (43.7, 36.8, 0),
    "R1": (42.0, 40.0, 0),
    "R2": (45.5, 40.0, 0),
    # RS485: transceptor, polarização, terminação, TVS junto do borne na borda de baixo
    "U3": (51.6, 24.0, 0),
    "C7": (57.8, 22.0, 90),
    "R14": (57.8, 25.5, 90),
    "R15": (57.8, 29.0, 90),
    "R13": (57.8, 32.5, 90),
    "D3": (49.8, 30.6, 90),
    "D4": (53.6, 30.6, 90),
    "R16": (42.0, 42.6, 0),
    "JP1": (45.6, 42.6, 0),
    "J3": (49.8, 39.6, 0),     # borne A B GND, entrada do fio para a borda de baixo
}


def carregar_fp(fpid):
    lib, nome = fpid.split(":", 1)
    fp = pcbnew.FootprintLoad(os.path.join(FP_DIR, lib + ".pretty"), nome)
    if fp is None:
        raise SystemExit(f"footprint não encontrado: {fpid}")
    fp.SetFPID(pcbnew.LIB_ID(lib, nome))
    return fp


def linha(board, camada, pontos, largura=0.1):
    for (xa, ya), (xb, yb) in zip(pontos, pontos[1:]):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(pt(xa, ya))
        s.SetEnd(pt(xb, yb))
        s.SetLayer(camada)
        s.SetWidth(mm(largura))
        board.Add(s)


def retangulo(board, camada, x1, y1, x2, y2, largura=0.1):
    linha(board, camada, [(x1, y1), (x2, y1), (x2, y2), (x1, y2), (x1, y1)], largura)


def poligono(x1, y1, x2, y2):
    c = pcbnew.SHAPE_LINE_CHAIN()
    for x, y in ((x1, y1), (x2, y1), (x2, y2), (x1, y2)):
        c.Append(pt(x, y))
    c.SetClosed(True)
    return c


def zona(board, camada, net, x1, y1, x2, y2, nome=""):
    z = pcbnew.ZONE(board)
    z.SetLayer(camada)
    z.Outline().AddOutline(poligono(x1, y1, x2, y2))
    if net is not None:
        z.SetNet(net)
    z.SetZoneName(nome)
    z.SetLocalClearance(mm(0.3))
    z.SetMinThickness(mm(0.25))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
    z.SetThermalReliefGap(mm(0.4))
    z.SetThermalReliefSpokeWidth(mm(0.4))
    board.Add(z)
    return z


def area_proibida(board, x1, y1, x2, y2, nome, sem_pour=True):
    z = pcbnew.ZONE(board)
    z.SetIsRuleArea(True)
    z.SetLayerSet(pcbnew.LSET.AllCuMask())
    z.Outline().AddOutline(poligono(x1, y1, x2, y2))
    z.SetDoNotAllowTracks(True)
    z.SetDoNotAllowVias(True)
    z.SetDoNotAllowZoneFills(sem_pour)
    z.SetDoNotAllowPads(False)
    z.SetDoNotAllowFootprints(False)
    z.SetZoneName(nome)
    board.Add(z)


def texto(board, camada, s, x, y, alt=1.2, rot=0, espelhar=False):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(s)
    t.SetLayer(camada)
    t.SetPosition(pt(x, y))
    t.SetTextSize(pcbnew.VECTOR2I(mm(alt), mm(alt)))
    t.SetTextThickness(mm(alt * 0.15))
    t.SetTextAngle(pcbnew.EDA_ANGLE(rot, pcbnew.DEGREES_T))
    if espelhar:
        t.SetMirrored(True)
    board.Add(t)


def main():
    comps, nets = ler_netlist(NET)
    faltando = set(comps) - set(POS)
    if faltando:
        raise SystemExit(f"sem posição definida: {sorted(faltando)}")

    board = pcbnew.BOARD()
    ds = board.GetDesignSettings()
    ds.SetCopperLayerCount(2)
    ds.m_TrackMinWidth = mm(0.2)
    ds.m_MinClearance = mm(0.2)
    ds.m_ViasMinSize = mm(0.6)
    ds.m_MinThroughDrill = mm(0.2)  # vias térmicas do módulo ESP32 (0,2 mm)
    ds.m_HoleClearance = mm(0.25)
    ds.m_CopperEdgeClearance = mm(0.5)

    # redes
    netinfo = {}
    for nome in nets:
        ni = pcbnew.NETINFO_ITEM(board, nome)
        board.Add(ni)
        netinfo[nome] = ni
    pino_rede = {}
    for nome, pinos in nets.items():
        for ref, pino in pinos:
            pino_rede[(ref, pino)] = netinfo[nome]

    # peças
    for ref, (valor, fpid) in sorted(comps.items()):
        fp = carregar_fp(fpid)
        fp.SetReference(ref)
        fp.SetValue(valor)
        x, y, rot = POS[ref]
        fp.SetPosition(pt(x, y))
        fp.SetOrientationDegrees(rot)
        board.Add(fp)
        for pad in fp.Pads():
            n = pino_rede.get((ref, pad.GetNumber()))
            if n is not None:
                pad.SetNet(n)

    # contorno e recorte de isolação (Edge.Cuts)
    retangulo(board, pcbnew.Edge_Cuts, 0, 0, LARG, ALT)
    rx1, rx2, ry1, ry2 = RECORTE
    retangulo(board, pcbnew.Edge_Cuts, rx1, ry1, rx2, ry2)

    # faixa de 6 mm sem cobre de nenhum tipo entre rede e lógica
    area_proibida(board, BARREIRA[0], 0, BARREIRA[1], ALT, "isolacao_6mm")
    # sob o corpo do PS1, do lado da lógica, nada de trilha nem plano (até a coluna dos pinos DC)
    area_proibida(board, BARREIRA[1], 21.5, 33.0, ALT, "sob_PS1")
    # módulo: sem cobre sob o conector U.FL / borda superior do módulo
    area_proibida(board, 40.0, 0.0, LARG, 1.2, "borda_antena")

    # zonas de GND só do lado da lógica (as duas faces)
    gnd = netinfo["GND"]
    for camada in (pcbnew.F_Cu, pcbnew.B_Cu):
        zona(board, camada, gnd, BARREIRA[1], 0, LARG, ALT, "GND")

    # silk de aviso na área da rede
    texto(board, pcbnew.B_SilkS, "PERIGO 127/220 V", 9.0, 10.0, 1.5, 90, espelhar=True)
    texto(board, pcbnew.B_SilkS, "NAO TOCAR COM A PLACA LIGADA", 13.0, 22.0, 1.0, 90, espelhar=True)
    texto(board, pcbnew.F_SilkS, "PERIGO 127/220V", 1.2, 33.0, 1.0, 90)
    texto(board, pcbnew.F_SilkS, "MoronaVila energia rev A", 42.0, 44.0, 0.8, 0)
    texto(board, pcbnew.F_SilkS, "A B GND", 57.5, 36.5, 0.8, 90)
    texto(board, pcbnew.F_SilkS, "L N", 6.5, 0.9, 0.8, 0)
    # linha da barreira no silk da face de cima
    linha(board, pcbnew.F_SilkS, [(BARREIRA[0], 0.5), (BARREIRA[0], 21.0)], 0.15)
    linha(board, pcbnew.F_SilkS, [(BARREIRA[1], 0.5), (BARREIRA[1], 21.0)], 0.15)

    filler = pcbnew.ZONE_FILLER(board)
    filler.Fill(board.Zones())

    board.Save(PCB)

    # tabela de footprints do projeto (as bibliotecas padrão do KiCad 10 usadas aqui)
    libs = sorted({fpid.split(":")[0] for _, fpid in comps.values()})
    with open(os.path.join(AQUI, "fp-lib-table"), "w", encoding="utf8") as f:
        f.write("(fp_lib_table\n  (version 7)\n")
        for lib in libs:
            f.write(f'  (lib (name "{lib}")(type "KiCad")'
                    f'(uri "${{KICAD10_FOOTPRINT_DIR}}/{lib}.pretty")(options "")(descr ""))\n')
        f.write(")\n")
    # projeto mínimo: as regras de placa ficam aqui (o KiCad guarda no .kicad_pro, não no .kicad_pcb)
    projeto = {
        "meta": {"filename": "energia.kicad_pro", "version": 3},
        "board": {"design_settings": {"rules": {
            "min_clearance": 0.2,
            "min_track_width": 0.15,
            "min_via_diameter": 0.6,
            "min_through_hole_diameter": 0.2,  # vias térmicas do footprint do ESP32-C3-WROOM-02U
            "min_hole_clearance": 0.18,  # furo NPTH do USB-C HCTL (biblioteca); 0,25 no .kicad_dru para o resto
            "min_hole_to_hole": 0.25,
            "min_copper_edge_clearance": 0.5,
        }}},
        # classes de rede: o Freerouting só enxerga estas larguras e folgas (não lê o .kicad_dru)
        "net_settings": {
            "meta": {"version": 4},
            "classes": [
                {"name": "Default", "clearance": 0.2, "track_width": 0.25, "via_diameter": 0.6,
                 "via_drill": 0.3, "priority": 2147483647},
                {"name": "Rede_AC", "clearance": 2.0, "track_width": 0.8, "via_diameter": 2.0,
                 "via_drill": 1.0, "priority": 0},
                {"name": "Alimentacao", "clearance": 0.2, "track_width": 0.6, "via_diameter": 0.8,
                 "via_drill": 0.4, "priority": 1},
            ],
            "netclass_patterns": [
                {"netclass": "Rede_AC", "pattern": "AC_*"},
                {"netclass": "Alimentacao", "pattern": "+5V*"},
                {"netclass": "Alimentacao", "pattern": "+3V3"},
                {"netclass": "Alimentacao", "pattern": "VBUS"},
                {"netclass": "Alimentacao", "pattern": "GND"},
            ],
        },
    }
    with open(os.path.join(AQUI, "energia.kicad_pro"), "w", encoding="utf8") as f:
        json.dump(projeto, f, indent=2)
    print(f"{PCB}: {len(comps)} peças, {len(nets)} redes")


if __name__ == "__main__":
    main()
