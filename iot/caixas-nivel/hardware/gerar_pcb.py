# -*- coding: utf-8 -*-
"""
Gera controlador_bombas.kicad_pcb a partir da netlist (rev. A, sem roteamento).

Rodar com o Python do KiCad 10 (tem o modulo pcbnew):
    "C:\\Users\\OEM\\AppData\\Local\\Programs\\KiCad\\10.0\\bin\\python.exe" gerar_pcb.py

O que faz:
  - contorno de 170 x 120 mm, 4 furos M3 nos cantos;
  - lado da rede eletrica (fonte, fusivel, varistor, contatos dos reles e
    seus bornes) na faixa de baixo, separado da logica por recortes de 1 mm
    na placa e pela regra de 6 mm entre redes HV e o resto (.kicad_dru);
  - bornes nas bordas: entradas em cima e nas laterais, RS485, 4-20 mA e
    USB nas laterais, reles e rede embaixo; modulo ESP32 no canto de cima,
    com o U.FL do modulo junto da borda;
  - componentes pequenos agrupados perto do bloco (campo "Bloco" da netlist);
  - zona de GND nas duas faces, so na area da logica.
Nao roteia (nao ha Freerouting aqui): as ligacoes ficam como "ratsnest".
"""
import json
import os
import sys

import pcbnew

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from gerar_esquematico import parse, filhos, filho  # noqa: E402

FP_DIR = os.environ.get(
    "KICAD10_FOOTPRINT_DIR", r"C:\Users\OEM\AppData\Local\Programs\KiCad\10.0\share\kicad\footprints")
NETLIST = os.path.join(AQUI, "controlador_bombas.net")
SAIDA = os.path.join(AQUI, "controlador_bombas.kicad_pcb")
PRO = os.path.join(AQUI, "controlador_bombas.kicad_pro")

W, H = 170.0, 120.0          # contorno
OX, OY = 20.0, 20.0          # origem da placa na folha
Y_HV = 75.0                  # acima disto: logica (zona de GND), 6 mm longe do COM dos reles
RELE_X = [62.0 + 17.5 * i for i in range(6)]
RELE_Y = 83.0                # pino 1 (COM) do G5LE-1
BORNE_RELE_Y = 113.5
SLOT_Y0, SLOT_Y1 = 89.5, 90.5

MM = pcbnew.FromMM


def p(x, y):
    return pcbnew.VECTOR2I(MM(OX + x), MM(OY + y))


# ---------------------------------------------------------------------------
# Netlist
# ---------------------------------------------------------------------------
net = parse(open(NETLIST, encoding="utf-8").read())
comps = {}
for c in filhos(filho(net, "components"), "comp"):
    campos = {}
    f = filho(c, "fields")
    if f:
        for fld in filhos(f, "field"):
            campos[filho(fld, "name")[1]] = fld[2] if len(fld) > 2 else ""
    comps[filho(c, "ref")[1]] = {
        "valor": filho(c, "value")[1],
        "fp": filho(c, "footprint")[1],
        "bloco": campos.get("Bloco", "?"),
    }
pino_rede = {}
for n in filhos(filho(net, "nets"), "net"):
    nome = filho(n, "name")[1]
    for nd in filhos(n, "node"):
        pino_rede[(filho(nd, "ref")[1], filho(nd, "pin")[1])] = nome
HV = [l.strip() for l in open(os.path.join(AQUI, "redes_alta_tensao.txt"), encoding="utf-8")
      if l.strip() and not l.startswith("#")]

# ---------------------------------------------------------------------------
# Placa, redes e footprints
# ---------------------------------------------------------------------------
board = pcbnew.BOARD()
redes = {}
for nome in sorted(set(pino_rede.values())):
    ni = pcbnew.NETINFO_ITEM(board, nome)
    board.Add(ni)
    redes[nome] = ni

fps = {}
for ref, c in comps.items():
    lib, nome = c["fp"].split(":")
    fp = pcbnew.FootprintLoad(os.path.join(FP_DIR, lib + ".pretty"), nome)
    if fp is None:
        sys.exit("footprint nao encontrado: " + c["fp"])
    fp.SetFPID(pcbnew.LIB_ID(lib, nome))
    fp.SetReference(ref)
    fp.SetValue(c["valor"])
    board.Add(fp)
    for pad in fp.Pads():
        r = pino_rede.get((ref, pad.GetNumber()))
        if r:
            pad.SetNet(redes[r])
    fps[ref] = fp


def por(ref, x, y, ang=0.0, verso=False):
    fp = fps[ref]
    fp.SetOrientationDegrees(ang)
    fp.SetPosition(p(x, y))
    if verso:
        fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_TOP_BOTTOM)


def tamanho(ref, ang):
    """Largura e altura do patio (courtyard) com a rotacao dada."""
    fp = fps[ref]
    fp.SetOrientationDegrees(ang)
    fp.SetPosition(pcbnew.VECTOR2I(0, 0))
    cy = fp.GetCourtyard(pcbnew.F_CrtYd)
    bb = cy.BBox() if cy.OutlineCount() else fp.GetBoundingBox(False)
    return pcbnew.ToMM(bb.GetWidth()), pcbnew.ToMM(bb.GetHeight()), bb


def empacotar(refs, x0, y0, x1, y1, ang=0.0, folga=0.6):
    """Coloca refs em linhas dentro do retangulo; erro se nao couber."""
    x, y, alt = x0, y0, 0.0
    for ref in [r for r in refs if not fixo(r)]:
        w, h, bb = tamanho(ref, ang)
        if x + w > x1 + 1e-6:
            x, y, alt = x0, y + alt + folga, 0.0
        if y + h > y1 + 1e-6:
            sys.exit("bloco nao coube: %s em (%.1f,%.1f)-(%.1f,%.1f)" % (ref, x0, y0, x1, y1))
        # posiciona de modo que o canto do patio caia em (x, y)
        dx = -pcbnew.ToMM(bb.GetX())
        dy = -pcbnew.ToMM(bb.GetY())
        por(ref, x + dx, y + dy, ang)
        x += w + folga
        alt = max(alt, h)


def fixo(ref):
    """Pecas posicionadas a mao (nao entram no empacotamento automatico)."""
    return ref.rstrip("0123456789") in ("J", "K", "PS", "H") or         ref in ("U1", "U2", "U4", "U6", "U7", "F1", "RV1")


def do_bloco(nome):
    return sorted([r for r, c in comps.items() if c["bloco"] == nome],
                  key=lambda r: (r.rstrip("0123456789"), int("0" + "".join(ch for ch in r if ch.isdigit()))))


# ---------------------------------------------------------------------------
# Posicionamento
# ---------------------------------------------------------------------------
# Bornes das entradas: J1..J4 na borda de cima, J5 na esquerda, J6 na direita
TOPO_X = [10.0, 43.0, 76.0, 109.0]
for i, x in enumerate(TOPO_X):
    por("J%d" % (i + 1), x, 6.0, 0)
por("J5", 6.0, 51.0, 90)
por("J6", 164.0, 22.0, 270)
por("J7", 6.0, 69.0, 90)              # 4-20 mA
por("J8", 164.0, 58.0, 270)           # RS485
por("J9", 166.5, 75.5, 90)            # USB-C, boca para a borda direita
por("U1", 150.0, 11.0, 0)             # ESP32-S3-MINI-1U (U.FL junto da borda de cima)

# Furos M3
for ref, (x, y) in zip(do_bloco("FURO"), [(4.5, 4.5), (166.0, 4.5), (4.5, 115.5), (166.0, 115.5)]):
    por(ref, x, y)

# Lado da rede
por("PS1", 21.0, 115.0, 90)           # IRM-10-24: AC embaixo, DC em cima
por("J10", 40.0, BORNE_RELE_Y, 0)     # borne da rede
por("F1", 39.0, 103.0, 0)
por("RV1", 50.0, 106.0, 90)
for i, x in enumerate(RELE_X):
    por("K%d" % (i + 1), x, RELE_Y, 0)
    por("J%d" % (11 + i), x - 2.54, BORNE_RELE_Y, 0)

# ULN2003A acima dos reles
# Saidas (pinos 9-16) para cima; as ligacoes das bobinas descem por baixo dele
# (ver rotas_fixas() mais abaixo). Faixa y 67,5-75 livre para essas trilhas.
por("U4", 104.0, 63.0, 90)
empacotar(do_bloco("ULN") + do_bloco("REL_PD"), 78.0, 53.0, 98.0, 59.0, 90)

# Fonte 24 V e buck
empacotar(do_bloco("24V"), 13.0, 59.0, 35.0, 71.5)
por("U2", 40.0, 76.5, 0)
empacotar([r for r in do_bloco("BUCK") if r != "U2"], 37.0, 58.0, 54.0, 74.0)

# ESP32: EN/BOOT, desacoplamento, LEDs
empacotar([r for r in do_bloco("ESP") if r != "U1"], 120.0, 23.0, 143.0, 36.0)
empacotar(do_bloco("LED"), 120.0, 37.0, 143.0, 42.0)

# MCP23017 e I2C
por("U6", 45.0, 32.0, 90)
por("U7", 95.0, 32.0, 90)
empacotar([r for r in do_bloco("MCP") if r not in ("U6", "U7")] + do_bloco("I2C"), 60.0, 26.0, 82.0, 38.0)
empacotar(do_bloco("PTC"), 60.0, 40.0, 82.0, 45.0)

# Entradas: 1 k, 10 k e 100 nF junto do pino de sinal de cada entrada; TVS a cada 4
def entrada(n):
    return [r for r in do_bloco("IN%d" % n) if not r.startswith("D")], \
           [r for r in do_bloco("IN%d" % n) if r.startswith("D")]


for n in range(1, 25):
    passivos, tvs = entrada(n)
    b, k = (n - 1) // 4, (n - 1) % 4
    if b < 4:        # borda de cima: pino de sinal em x = TOPO_X + 7,62k + 5,08
        xs = TOPO_X[b] + 7.62 * k + 5.08
        for j, r in enumerate(passivos):
            por(r, xs - 1.9 + 1.9 * j, 14.0, 90)
        for r in tvs:
            por(r, TOPO_X[b] + 14.0, 19.5, 0)
    elif b == 4:     # J5, borda esquerda, pinos subindo a partir de y = 51
        ys = 51.0 - (7.62 * k + 5.08)
        for j, r in enumerate(passivos):
            por(r, 14.5, ys - 1.9 + 1.9 * j, 0)
        for r in tvs:
            por(r, 19.5, 37.0, 0)
    else:            # J6, borda direita, pinos descendo a partir de y = 22
        ys = 22.0 + 7.62 * k + 5.08
        for j, r in enumerate(passivos):
            por(r, 155.5, ys - 1.9 + 1.9 * j, 0)
        for r in tvs:
            por(r, 150.5, 37.0, 0)

# 4-20 mA
empacotar(do_bloco("AI"), 22.0, 40.0, 58.0, 58.0)
# RS485
empacotar(do_bloco("RS485"), 126.0, 44.0, 152.0, 60.5)
# USB
empacotar([r for r in do_bloco("USB") if r != "J9"], 138.0, 61.0, 153.0, 67.0)

# ---------------------------------------------------------------------------
# Contorno, recortes de isolacao e zonas
# ---------------------------------------------------------------------------
def linha_borda(pts):
    for a, b in zip(pts, pts[1:] + pts[:1]):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(p(*a))
        s.SetEnd(p(*b))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(MM(0.1))
        board.Add(s)


linha_borda([(0, 0), (W, 0), (W, H), (0, H)])

# Recortes (fresados de 1 mm): para cada rele, um "L" de cada lado do COM,
# separando o pino COM e os contatos das bobinas.
for i, cx in enumerate(RELE_X):
    xe = 36.0 if i == 0 else cx - 8.0      # o primeiro continua ate a area da fonte
    linha_borda([(cx - 3.5, 80.0), (cx - 2.5, 80.0), (cx - 2.5, SLOT_Y1), (xe, SLOT_Y1),
                 (xe, SLOT_Y0), (cx - 3.5, SLOT_Y0)])
    linha_borda([(cx + 2.5, 80.0), (cx + 3.5, 80.0), (cx + 3.5, SLOT_Y0), (cx + 8.0, SLOT_Y0),
                 (cx + 8.0, SLOT_Y1), (cx + 2.5, SLOT_Y1)])


def zona(nome_rede, camada, pts, prioridade=0):
    z = pcbnew.ZONE(board)
    z.SetLayer(camada)
    z.SetNet(redes[nome_rede])
    z.SetAssignedPriority(prioridade)
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
    z.SetLocalClearance(MM(0.2))
    z.SetMinThickness(MM(0.15))
    ol = z.Outline()
    ol.NewOutline()
    for x, y in pts:
        v = p(x, y)
        ol.Append(v.x, v.y)
    board.Add(z)
    return z


AREA_LOGICA = [(0.5, 0.5), (W - 0.5, 0.5), (W - 0.5, 81.0), (160.0, 81.0), (160.0, Y_HV), (36.0, Y_HV),
               (36.0, 72.0), (0.5, 72.0)]
for camada in (pcbnew.F_Cu, pcbnew.B_Cu):
    zona("GND", camada, AREA_LOGICA)

# Area de exclusao de cobre embaixo do modulo, na regiao do conector U.FL nao ha
# antena impressa (versao -1U), entao nao e preciso keepout de antena.

# Textos de identificacao
for txt, x, y, tam in (("MoronaVila - controlador de bombas", 85.0, 47.0, 1.5),
                       ("REV A - REVISAR ANTES DE FABRICAR", 85.0, 50.0, 1.5),
                       ("PERIGO 127/220 V", 100.0, 106.0, 2.0)):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(txt)
    t.SetPosition(p(x, y))
    t.SetLayer(pcbnew.F_SilkS)
    t.SetTextSize(pcbnew.VECTOR2I(MM(tam), MM(tam)))
    t.SetTextThickness(MM(tam * 0.15))
    board.Add(t)


# ---------------------------------------------------------------------------
# Rotas fixas (travadas) da regiao dos reles e da rede, feitas aqui e nao pelo
# Freerouting: a geometria e regular e precisa respeitar a isolacao.
#   - bobinas: ULN2003A -> via -> B.Cu desce -> via -> F.Cu horizontal (uma
#     altura por rele, y 68,6-73,6) -> via -> B.Cu desce ate o pino 2 do rele
#     num segmento unico (que entra no patio do rele);
#   - +24 V das bobinas: barramento em F.Cu a y 74,4 e descida em B.Cu ao pino 5;
#   - contatos (rede): COM em F.Cu ate o borne; NA/NF em B.Cu ate o borne;
#   - entrada da rede: borne -> fusivel -> varistor -> fonte.
# ---------------------------------------------------------------------------
def pad_xy(ref, num):
    for pd in fps[ref].Pads():
        if pd.GetNumber() == num:
            v = pd.GetPosition()
            return (round(pcbnew.ToMM(v.x) - OX, 3), round(pcbnew.ToMM(v.y) - OY, 3))
    raise KeyError((ref, num))


def trilha(rede, camada, pts, larg):
    for a, b in zip(pts, pts[1:]):
        t = pcbnew.PCB_TRACK(board)
        t.SetStart(p(*a))
        t.SetEnd(p(*b))
        t.SetLayer(camada)
        t.SetWidth(MM(larg))
        t.SetNet(redes[rede])
        t.SetLocked(True)
        board.Add(t)


def via(rede, xy):
    v = pcbnew.PCB_VIA(board)
    v.SetPosition(p(*xy))
    v.SetWidth(MM(0.8))
    v.SetDrill(MM(0.4))
    v.SetNet(redes[rede])
    v.SetLocked(True)
    board.Add(v)


F, B = pcbnew.F_Cu, pcbnew.B_Cu
for i in range(6):
    rede = "K%d_BOBINA" % (i + 1)
    k = "K%d" % (i + 1)
    px, py = pad_xy("U4", str(16 - i))          # O1..O6 = pinos 16..11
    y_via = py - 1.9                            # via logo acima do pino (lado oposto ao corpo)
    y_run = 68.6 + 1.0 * i                      # uma altura por rele (F.Cu nao se cruza)
    bx, by = pad_xy(k, "2")
    trilha(rede, F, [(px, py), (px, y_via)], 0.4)
    via(rede, (px, y_via))
    trilha(rede, B, [(px, y_via), (px, y_run)], 0.4)
    via(rede, (px, y_run))
    trilha(rede, F, [(px, y_run), (bx, y_run)], 0.4)
    via(rede, (bx, y_run))
    trilha(rede, B, [(bx, y_run), (bx, by)], 0.4)

Y_BUS = 74.6
xs = [pad_xy("K%d" % (i + 1), "5")[0] for i in range(6)]
trilha("+24V", F, [(xs[0], Y_BUS), (xs[-1], Y_BUS)], 0.6)
for i in range(6):
    x5, y5 = pad_xy("K%d" % (i + 1), "5")
    via("+24V", (x5, Y_BUS))
    trilha("+24V", B, [(x5, Y_BUS), (x5, y5)], 0.6)

for i in range(6):
    k, j = "K%d" % (i + 1), "J%d" % (11 + i)
    cx, cy = pad_xy(k, "1")
    j1, j2 = pad_xy(j, "1"), pad_xy(j, "2")
    trilha("K%d_COM" % (i + 1), F, [(cx, cy), (cx, j1[1] - 5.0), (j1[0], j1[1] - 2.5), j1], 1.0)
    if i % 2 == 0:   # NA: pino 3, do lado esquerdo
        nx, ny = pad_xy(k, "3")
        trilha("K%d_NA" % (i + 1), B, [(nx, ny), (nx, ny + 6.0), (j2[0], j2[1] - 6.0), j2], 1.0)
    else:            # NF: pino 4, do lado direito
        nx, ny = pad_xy(k, "4")
        trilha("K%d_NF" % (i + 1), B, [(nx, ny), (nx, j2[1] - 6.5), (j2[0], j2[1] - 3.0), j2], 1.0)

# Rede: fase pelo fusivel, neutro direto; varistor depois do fusivel
jl, jn = pad_xy("J10", "1"), pad_xy("J10", "2")
f1, f2 = pad_xy("F1", "1"), pad_xy("F1", "2")
r1, r2 = pad_xy("RV1", "1"), pad_xy("RV1", "2")   # 1 = AC_L, 2 = AC_N
psn, psl = pad_xy("PS1", "1"), pad_xy("PS1", "2")
trilha("AC_L_IN", B, [jl, f1], 1.0)
trilha("AC_L", F, [f2, r1], 1.0)
trilha("AC_L", F, [r1, (r1[0] - 2.5, r1[1] + 2.3), (psl[0] + 1.75, r1[1] + 2.3), (psl[0], r1[1] + 4.0), psl], 1.0)
trilha("AC_N", F, [jn, (jn[0] + 3.0, jn[1] + 3.0), (r2[0] + 2.3, jn[1] + 3.0), (r2[0] + 2.3, r2[1] + 2.5), r2], 1.0)
trilha("AC_N", B, [r2, (r2[0] - 2.7, r2[1] - 2.5), (psn[0] + 2.0, r2[1] - 2.5), (psn[0], r2[1] - 0.5), psn], 1.0)

board.Save(SAIDA)

# ---------------------------------------------------------------------------
# Projeto: classes de rede (HV e potencia) e regras; .kicad_dru com a isolacao
# ---------------------------------------------------------------------------
def classe(nome, folga, trilha, prioridade):
    return {"name": nome, "clearance": folga, "track_width": trilha, "via_diameter": 0.8,
            "via_drill": 0.4, "microvia_diameter": 0.3, "microvia_drill": 0.1,
            "diff_pair_gap": 0.25, "diff_pair_via_gap": 0.25, "diff_pair_width": 0.2,
            "bus_width": 12, "wire_width": 6, "line_style": 0, "priority": prioridade,
            "pcb_color": "rgba(0, 0, 0, 0.000)", "schematic_color": "rgba(0, 0, 0, 0.000)"}


pro = json.load(open(PRO, encoding="utf-8")) if os.path.exists(PRO) else {}
pro.setdefault("meta", {"filename": "controlador_bombas.kicad_pro", "version": 3})
# Regras minimas da placa = capacidade da JLCPCB em 2 camadas (trilha/folga
# 0,127 mm). O Freerouting estreita a trilha ao entrar em pads finos (USB-C,
# TSSOP, SOT-665); a folga entre redes continua 0,2 mm pela classe Default.
pro.setdefault("board", {}).setdefault("design_settings", {}).setdefault("rules", {}).update(
    {"min_track_width": 0.127, "min_clearance": 0.127})
pro["net_settings"] = {
    "classes": [classe("Default", 0.2, 0.25, 2147483647), classe("HV", 2.0, 1.5, 0),
                classe("Potencia", 0.2, 0.5, 1)],
    "meta": {"version": 4},
    "net_colors": None,
    "netclass_assignments": None,
    "netclass_patterns": [{"netclass": "HV", "pattern": n} for n in HV] +
                         [{"netclass": "Potencia", "pattern": n} for n in
                          ("+24V", "VIN_BUCK", "BUCK_SW", "K?_BOBINA", "+24V_S?", "AI?_LACO_P")],
}
with open(PRO, "w", encoding="utf-8", newline="\n") as f:
    json.dump(pro, f, indent=2)
    f.write("\n")

DRU = """(version 1)
# Isolacao entre a rede eletrica (classe HV) e a logica: 6 mm.
# Excecao: dentro do patio do rele G5LE-1 (bobina e contato sem uso x COM)
# vale 3 mm, que e a distancia do proprio rele; ali os recortes de 1 mm
# alongam o escoamento.
(rule "HV x logica"
  (condition "A.NetClass == 'HV' && B.NetClass != 'HV'")
  (constraint clearance (min 6mm)))
(rule "COM do rele x bobina"
  (condition "A.NetClass == 'HV' && B.NetClass != 'HV' && A.intersectsCourtyard('K*') && B.intersectsCourtyard('K*')")
  (constraint clearance (min 3mm)))
(rule "HV x HV"
  (condition "A.NetClass == 'HV' && B.NetClass == 'HV' && A.Net != B.Net")
  (constraint clearance (min 2mm)))
"""
with open(os.path.join(AQUI, "controlador_bombas.kicad_dru"), "w", encoding="utf-8", newline="\n") as f:
    f.write(DRU)

# Recarrega com o projeto (classes e regras) e preenche as zonas respeitando a isolacao
board = pcbnew.LoadBoard(SAIDA)
pcbnew.ZONE_FILLER(board).Fill(board.Zones())
board.Save(SAIDA)
print("PCB:", SAIDA, "-", len(fps), "footprints,", len(redes), "redes")
