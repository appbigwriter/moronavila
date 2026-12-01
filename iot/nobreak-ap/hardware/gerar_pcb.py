# -*- coding: utf-8 -*-
"""
Gera nobreak.kicad_pcb a partir de nobreak.net (rodar com o Python do KiCad 10):

  "C:/Users/OEM/AppData/Local/Programs/KiCad/10.0/bin/python.exe" gerar_pcb.py

Faz: contorno 80 x 60 mm, carrega os footprints, liga as redes, posiciona as
peças principais em posições fixas (blocos da seção 6 de projeto-placa.md) e
as passivas perto da peça a que se ligam, cria e preenche as zonas de cobre do
caminho de potência (F.Cu) e de GND (F.Cu e B.Cu). Não roteia as trilhas: ver
rotear.py (ponte para o Freerouting).
"""
import math
import os
import re
import sys

import pcbnew

AQUI = os.path.dirname(os.path.abspath(__file__))
FPDIR = os.environ.get("KICAD10_FOOTPRINT_DIR",
                       r"C:/Users/OEM/AppData/Local/Programs/KiCad/10.0/share/kicad/footprints")
W, H = 80.0, 60.0           # placa
OX, OY = 100.0, 100.0       # origem da placa na folha
MARGEM = 0.4                # distância mínima do courtyard à borda
FOLGA = 0.25                # folga entre courtyards

# Região de exclusão da antena (fica dentro do footprint como rule area; aqui só
# para o posicionamento automático não colocar nada embaixo).
ESP_X, ESP_Y = 69.8, 13.15
KEEPOUT = (ESP_X - 14.0, -10, 80, ESP_Y - 7.1 + 0.3)   # x0, y0, x1, y1

# ------------------------------------------------------------ posições fixas
# ref: (x, y, rotação) em mm da placa; ou (borda, centro, rotação) para conectores
FIXAS = {
    "U1": (ESP_X, ESP_Y, 0),          # antena na borda de cima
    "J1": ("esq", 8.0, 0),            # jack P4, abertura para a esquerda
    "J5": ("esq", 24.5, 90),          # borne de entrada
    "F1": (17.5, 16.6, 0),            # entre o jack e o borne
    "D1": (22.0, 9.5, 0),
    "C1": (26.0, 22.5, 0),
    "U2": (30.5, 5.5, 0),
    "L2": (39.5, 6.0, 0),
    "Q1": (50.0, 4.5, 180),           # diodo ideal da fonte (dreno à esquerda)
    "U4": (46.5, 11.5, 0),
    "Q3": (50.5, 22.5, 0),            # chave de saída (abaixo do módulo)
    "Q2": (50.0, 30.0, 0),            # diodo ideal da bateria
    "U6": (54.5, 30.0, 0),
    "J3": ("dir", 29.5, 270),         # saída 12 V
    "J2": ("dir", 45.0, 270),         # pacote
    "F2": (66.5, 45.5, 270),          # fusível do pacote, entre o shunt e o J2
    "F3": (65.4, 29.5, 0),            # polyfuse da saída, entre Q3 e o J3
    "RS1": (59.8, 45.5, 0),           # shunt Kelvin junto do J2
    "U5": (62.0, 39.0, 0),            # INA226
    "J4": ("baixo", 72.0, 0),         # NTC: longe do carregador e do buck
    "J6": ("baixo", 57.0, 0),         # USB-C, boca na borda de baixo
    "SW1": (22.0, 56.5, 0),
    "SW2": (31.0, 56.5, 0),
    "U3": (22.0, 41.0, 0),            # carregador
    "Q8": (14.0, 35.0, 90),
    "Q9": (14.0, 41.0, 90),
    "L3": (30.0, 34.0, 0),
    "R_SNS": (36.5, 34.0, 0),         # 40 mOhm do carregador
    "D2": (19.0, 31.0, 0),
    "U7": (39.0, 49.0, 0),            # 3,3 V
    "L7": (45.5, 49.0, 0),
}

# Caminho de potência: ligações pad a pad que recebem uma faixa de cobre larga
# (zona em F.Cu em forma de L, prioridade acima do GND). O preenchimento
# contorna pads de outras redes. O Freerouting roteia todas as ligações
# (inclusive estas) com trilha fina, então a continuidade não depende da zona;
# a zona só soma cobre para os 2 A contínuos / 5 A de pico.
# (ref, pad), (ref, pad), largura em mm[, pontos intermediários (x, y)].
# "R_SNS" = resistor de 40 mOhm do carregador.
LIGACOES_POTENCIA = [
    (("J1", "1"), ("F1", "1"), 2.5),
    (("J5", "1"), ("F1", "1"), 2.5),
    (("F1", "2"), ("U2", "3"), 2.0),
    (("F1", "2"), ("D2", "2"), 1.5),
    (("L2", "2"), ("Q1", "5"), 2.5),
    # fontes de Q1 (direita) descem e entram pelo alto nas fontes de Q3 (esquerda)
    (("Q1", "2"), ("Q3", "1"), 2.5, [(51.5, 19.6), (49.0, 19.6)]),
    # fontes de Q2 (esquerda) contornam Q3 pela esquerda (o gate de Q3 fica embaixo)
    (("Q2", "2"), ("Q3", "1"), 2.5, [(46.0, 29.68), (46.0, 21.53)]),
    (("Q3", "5"), ("F3", "1"), 2.5),
    (("F3", "2"), ("J3", "1"), 2.5),
    (("J2", "1"), ("F2", "1"), 2.5),
    (("F2", "2"), ("RS1", "4"), 2.5),
    (("RS1", "1"), ("Q2", "5"), 2.5),
    (("R_SNS", "2"), ("Q2", "5"), 1.5),
    (("D2", "1"), ("Q8", "3"), 1.5),
    (("Q8", "2"), ("L3", "1"), 1.5),
    (("Q9", "3"), ("L3", "1"), 1.5),
    (("L3", "2"), ("R_SNS", "1"), 1.5),
]


def mm(v):
    return pcbnew.FromMM(v)


def ponto(x, y):
    return pcbnew.VECTOR2I(mm(OX + x), mm(OY + y))


# ------------------------------------------------------------ netlist
def ler_netlist_robusto(caminho):
    """Leitor de S-expressão por pilha de parênteses."""
    t = open(caminho, encoding="utf-8").read()
    toks = re.findall(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()]+', t)
    pos = 0

    def ler():
        nonlocal pos
        tok = toks[pos]
        pos += 1
        if tok == "(":
            lista = []
            while toks[pos] != ")":
                lista.append(ler())
            pos += 1
            return lista
        if tok.startswith('"'):
            return tok[1:-1]
        return tok

    arv = ler()

    def filho(no, chave):
        for x in no:
            if isinstance(x, list) and x and x[0] == chave:
                return x
        return None

    comps, redes = {}, {}
    for c in filho(arv, "components")[1:]:
        ref = filho(c, "ref")[1]
        val = filho(c, "value")
        fp = filho(c, "footprint")
        comps[ref] = (val[1] if val and len(val) > 1 else "", fp[1] if fp and len(fp) > 1 else "")
    for n in filho(arv, "nets")[1:]:
        nome = filho(n, "name")[1]
        nos = []
        for x in n:
            if isinstance(x, list) and x and x[0] == "node":
                nos.append((filho(x, "ref")[1], filho(x, "pin")[1]))
        redes[nome] = nos
    return comps, redes


# ------------------------------------------------------------ geometria
def caixa(fp):
    """Courtyard (ou bbox) em mm da placa: x0, y0, x1, y1."""
    try:
        b = fp.GetCourtyard(pcbnew.F_CrtYd).BBox()
        if b.GetWidth() == 0:
            raise ValueError
    except Exception:
        b = fp.GetBoundingBox(False)
    return (pcbnew.ToMM(b.GetX()) - OX, pcbnew.ToMM(b.GetY()) - OY,
            pcbnew.ToMM(b.GetRight()) - OX, pcbnew.ToMM(b.GetBottom()) - OY)


def corpo(fp):
    """Caixa usada para colisão (courtyard)."""
    return caixa(fp)


def colide(a, b, folga=FOLGA):
    return not (a[2] + folga <= b[0] or b[2] + folga <= a[0] or a[3] + folga <= b[1] or b[3] + folga <= a[1])


def dentro(c):
    if c[0] < MARGEM or c[1] < MARGEM or c[2] > W - MARGEM or c[3] > H - MARGEM:
        return False
    return not colide(c, KEEPOUT, 0)


def mover(fp, x, y, rot):
    fp.SetOrientationDegrees(rot)
    fp.SetPosition(ponto(x, y))


# ------------------------------------------------------------ montagem
def main():
    comps, redes = ler_netlist_robusto(os.path.join(AQUI, "nobreak.net"))
    pcb_path = os.path.join(AQUI, "nobreak.kicad_pcb")
    board = pcbnew.CreateEmptyBoard() if hasattr(pcbnew, "CreateEmptyBoard") else pcbnew.BOARD()

    # Regras (JLCPCB 2 camadas, 1 oz): folga 0,2 mm, trilha 0,25 mm, via 0,6/0,3
    ds = board.GetDesignSettings()
    ds.m_MinClearance = mm(0.2)
    ds.m_TrackMinWidth = mm(0.2)
    ds.m_ViasMinSize = mm(0.6)
    ds.m_MinThroughDrill = mm(0.2)   # vias térmicas do footprint do ESP32-C3
    ds.m_CopperEdgeClearance = mm(0.3)
    ds.SetCopperLayerCount(2)

    # Contorno
    cantos = [(0, 0), (W, 0), (W, H), (0, H)]
    for k in range(4):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(ponto(*cantos[k]))
        s.SetEnd(ponto(*cantos[(k + 1) % 4]))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(mm(0.1))
        board.Add(s)

    # Redes
    netinfo = {}
    for nome in redes:
        if nome.startswith("__NOCONNECT"):
            continue
        ni = pcbnew.NETINFO_ITEM(board, nome)
        board.Add(ni)
        netinfo[nome] = ni
    pino_rede = {}
    for nome, nos in redes.items():
        for ref, pino in nos:
            pino_rede[(ref, pino)] = nome

    # Footprints
    fps = {}
    for ref, (val, fpname) in sorted(comps.items()):
        lib, nome = fpname.split(":")
        fp = pcbnew.FootprintLoad(os.path.join(FPDIR, lib + ".pretty"), nome)
        if fp is None:
            sys.exit("footprint não encontrado: " + fpname)
        fp.SetReference(ref)
        fp.SetValue(val)
        fp.SetFPID(pcbnew.LIB_ID(lib, nome))
        board.Add(fp)
        for pad in fp.Pads():
            n = pino_rede.get((ref, pad.GetNumber()))
            if n and n in netinfo:
                pad.SetNet(netinfo[n])
        fps[ref] = fp

    # Apelido do resistor de 40 mOhm do carregador (referência automática da SKiDL)
    for ref, (val, _) in comps.items():
        if val.startswith("40m"):
            fps["R_SNS"] = fps[ref]

    # Posições fixas
    ocupado = []
    for ref, (a, b, rot) in FIXAS.items():
        fp = fps[ref]
        if isinstance(a, str):
            mover(fp, 40, 30, rot)
            c = caixa(fp)
            cx, cy = (c[0] + c[2]) / 2, (c[1] + c[3]) / 2
            px, py = pcbnew.ToMM(fp.GetPosition().x) - OX, pcbnew.ToMM(fp.GetPosition().y) - OY
            if a == "esq":
                dx, dy = (0.3 - c[0]), b - cy
            elif a == "dir":
                dx, dy = (W - 0.3 - c[2]), b - cy
            else:  # baixo
                dx, dy = b - cx, (H - 0.3 - c[3])
            mover(fp, px + dx, py + dy, rot)
        else:
            mover(fp, a, b, rot)
        ocupado.append((ref, corpo(fp)))
    for r1, c1 in ocupado:
        for r2, c2 in ocupado:
            if r1 < r2 and colide(c1, c2, 0):
                print("AVISO: sobreposição entre", r1, r2)

    # Faixas de cobre do caminho de potência (só peças fixas nas pontas)
    def pad(ref, num):
        for p in fps[ref].Pads():
            if p.GetNumber() == num:
                return p
        raise KeyError((ref, num))

    def xy(p):
        v = p.GetPosition()
        return pcbnew.ToMM(v.x) - OX, pcbnew.ToMM(v.y) - OY

    todos_pads = [p for r in FIXAS for p in fps[r].Pads()]

    def estranhos(ret, rede):
        """Pads de outras redes dentro do retângulo (para escolher o L)."""
        n = 0
        for p in todos_pads:
            if p.GetNetname() != rede:
                x, y = xy(p)
                if ret[0] <= x <= ret[2] and ret[1] <= y <= ret[3]:
                    n += 1
        return n

    faixas = {}
    def faixa_l(rede, a, b, h):
        """Faixa em L de a até b: escolhe o L com menos pads de outras redes."""
        (xa, ya), (xb, yb) = a, b
        opcoes = []
        for canto in ((xb, ya), (xa, yb)):
            r1 = (min(xa, canto[0]) - h, min(ya, canto[1]) - h, max(xa, canto[0]) + h, max(ya, canto[1]) + h)
            r2 = (min(xb, canto[0]) - h, min(yb, canto[1]) - h, max(xb, canto[0]) + h, max(yb, canto[1]) + h)
            opcoes.append((estranhos(r1, rede) + estranhos(r2, rede), r1, r2))
        _, r1, r2 = min(opcoes, key=lambda o: o[0])
        for r in (r1, r2):
            r = (max(r[0], 0.3), max(r[1], 0.3), min(r[2], W - 0.3), min(r[3], H - 0.3))
            if r[2] - r[0] > 0.3 and r[3] - r[1] > 0.3:
                faixas.setdefault(rede, []).append(r)

    faixas = {}
    for lig in LIGACOES_POTENCIA:
        (ra, na), (rb, nb), larg = lig[:3]
        meio = lig[3] if len(lig) > 3 else []
        pa, pb = pad(ra, na), pad(rb, nb)
        rede = pa.GetNetname()
        assert rede == pb.GetNetname(), (ra, na, rb, nb)
        pontos = [xy(pa)] + list(meio) + [xy(pb)]
        for k in range(len(pontos) - 1):
            faixa_l(rede, pontos[k], pontos[k + 1], larg / 2)

    # As faixas viram obstáculos para o posicionamento automático das passivas.
    for rets in faixas.values():
        for r in rets:
            ocupado.append(("_faixa", r))

    # Passivas e pequenas peças: perto do pad da peça já posicionada com que
    # dividem uma rede (ignorando GND e +3V3, que estão em toda parte).
    comuns = {"GND", "+3V3"}
    fixos = {id(fps[r]) for r in FIXAS}
    pendentes = [r for r in fps if r != "R_SNS" and id(fps[r]) not in fixos]

    def ancora(ref):
        melhor = None
        for pad in fps[ref].Pads():
            n = pad.GetNetname()
            if not n or n in comuns:
                continue
            for r2, _ in ocupado:
                if r2.startswith("_"):
                    continue
                for p2 in fps[r2].Pads():
                    if p2.GetNetname() == n:
                        peso = 3 if r2[0] in "UQ" else 1
                        if melhor is None or peso > melhor[0]:
                            melhor = (peso, p2.GetPosition(), r2)
        return melhor

    while pendentes:
        # primeiro quem tem âncora mais forte
        pendentes.sort(key=lambda r: -(ancora(r) or (0,))[0])
        ref = pendentes.pop(0)
        fp = fps[ref]
        a = ancora(ref)
        if a is None:
            alvo = (40.0, 30.0)
        else:
            alvo = (pcbnew.ToMM(a[1].x) - OX, pcbnew.ToMM(a[1].y) - OY)
        feito = False
        for raio in [r * 0.5 for r in range(0, 80)]:
            passos = max(1, int(2 * math.pi * raio / 0.5))
            for k in range(passos):
                ang = 2 * math.pi * k / passos
                x, y = alvo[0] + raio * math.cos(ang), alvo[1] + raio * math.sin(ang)
                for rot in (0, 90):
                    mover(fp, x, y, rot)
                    c = corpo(fp)
                    if dentro(c) and all(not colide(c, o) for _, o in ocupado):
                        ocupado.append((ref, c))
                        feito = True
                        break
                if feito:
                    break
            if feito:
                break
        if not feito:
            print("ERRO: sem lugar para", ref)

    # Zonas: potência em F.Cu (prioridade 2) e GND em F.Cu (1) e B.Cu (0)
    def zona(rede, camada, ret, prioridade, solida=True):
        z = pcbnew.ZONE(board)
        z.SetLayer(camada)
        z.SetNet(netinfo[rede])
        z.SetAssignedPriority(prioridade)
        z.SetLocalClearance(mm(0.25))
        z.SetMinThickness(mm(0.25))
        # GND: alívio térmico só nos pads THT (solda manual); SMD ligados direto
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL if solida else pcbnew.ZONE_CONNECTION_THT_THERMAL)
        z.SetThermalReliefGap(mm(0.3))
        z.SetThermalReliefSpokeWidth(mm(0.6))
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        if ret is not None:
            o = z.Outline()
            o.NewOutline()
            x0, y0, x1, y1 = ret
            for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
                o.Append(mm(OX + x), mm(OY + y))
        board.Add(z)
        return z

    # Une as faixas de cada rede (zonas da mesma rede não podem se sobrepor) e
    # dá uma prioridade diferente a cada rede.
    for prioridade, (rede, rets) in enumerate(sorted(faixas.items()), start=2):
        uniao = pcbnew.SHAPE_POLY_SET()
        for x0, y0, x1, y1 in rets:
            r = pcbnew.SHAPE_POLY_SET()
            r.NewOutline()
            for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
                r.Append(mm(OX + x), mm(OY + y))
            uniao.BooleanAdd(r)
        uniao.Simplify()
        for i in range(uniao.OutlineCount()):
            z = zona(rede, pcbnew.F_Cu, None, prioridade)
            z.Outline().AddOutline(uniao.Outline(i))
            for j in range(uniao.HoleCount(i)):
                z.Outline().AddHole(uniao.Hole(i, j))

    zona("GND", pcbnew.F_Cu, (0, 0, W, H), 1, solida=False)
    zona("GND", pcbnew.B_Cu, (0, 0, W, H), 0, solida=False)

    board.BuildConnectivity()
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    board.SetFileName(pcb_path)
    pcbnew.SaveBoard(pcb_path, board)
    print("gravado", pcb_path, "com", len(fps), "footprints")


if __name__ == "__main__":
    main()
