# -*- coding: utf-8 -*-
"""
Roteia controlador_bombas.kicad_pcb com o Freerouting (rev. A).

Rodar com o Python do KiCad 10, depois de gerar_pcb.py:
    "C:\\Users\\OEM\\AppData\\Local\\Programs\\KiCad\\10.0\\bin\\python.exe" rotear_pcb.py

Passos: exporta o DSN, roda o Freerouting sem interface, importa o SES,
preenche as zonas e confere que nenhuma trilha atravessa a isolacao:
  - trilha de rede HV nao pode entrar na area da logica;
  - trilha de rede da logica nao pode entrar na faixa da rede eletrica.
"""
import os
import subprocess
import sys

import pcbnew

AQUI = os.path.dirname(os.path.abspath(__file__))
PCB = os.path.join(AQUI, "controlador_bombas.kicad_pcb")
DSN = os.path.join(AQUI, "controlador_bombas.dsn")
SES = os.path.join(AQUI, "controlador_bombas.ses")
JAVA = r"C:\Program Files\Eclipse Adoptium\jre-25.0.5.10002-hotspot\bin\java.exe"
JAR = r"C:\Users\OEM\tools\freerouting\freerouting-2.6.0.jar"
PASSES = os.environ.get("FR_PASSES", "20")

sys.path.insert(0, AQUI)
OX, OY = 20.0, 20.0
HV = {l.strip() for l in open(os.path.join(AQUI, "redes_alta_tensao.txt"), encoding="utf-8")
      if l.strip() and not l.startswith("#")}
RELE_X = [62.0 + 17.5 * i for i in range(6)]


def area_hv(x, y):
    """Faixa da rede eletrica (coordenadas da placa, mm)."""
    x, y = x - OX, y - OY
    if y >= 90.5 and x >= 36.0:                       # contatos, bornes dos reles e rede
        return True
    if y >= 90.0 and x >= 9.0:                        # lado AC da fonte (embaixo do IRM-10)
        return True
    for cx in RELE_X:                                 # ilha do COM entre os recortes
        if cx - 2.5 <= x <= cx + 2.5 and 79.0 <= y <= 90.5:
            return True
    return False


# O DSN so leva a folga da classe de rede (nao as regras do .kicad_dru). Para o
# Freerouting manter a logica a 6 mm da rede eletrica, o DSN sai de uma copia
# do projeto (pasta roteamento/) em que a classe HV tem folga de 6 mm, mais
# restritiva que a do projeto. O projeto original nao e alterado.
import json  # noqa: E402
import shutil  # noqa: E402
# Uso: rotear_pcb.py [exportar|importar]. Sem argumento faz tudo (chama o java).
# "exportar" so gera o DSN; "importar" so le o SES (o java roda a parte, no shell).
MODO = sys.argv[1] if len(sys.argv) > 1 else "tudo"
TMP = os.path.join(AQUI, "roteamento")
os.makedirs(TMP, exist_ok=True)
shutil.copy(PCB, os.path.join(TMP, "controlador_bombas.kicad_pcb"))
pro = json.load(open(os.path.join(AQUI, "controlador_bombas.kicad_pro"), encoding="utf-8"))
for c in pro["net_settings"]["classes"]:
    if c["name"] == "HV":
        c["clearance"] = 6.0
with open(os.path.join(TMP, "controlador_bombas.kicad_pro"), "w", encoding="utf-8") as f:
    json.dump(pro, f, indent=2)
if MODO in ("tudo", "exportar"):
    board = pcbnew.LoadBoard(os.path.join(TMP, "controlador_bombas.kicad_pcb"))
    if not pcbnew.ExportSpecctraDSN(board, DSN):
        sys.exit("falha ao exportar o DSN")
    shutil.rmtree(TMP, ignore_errors=True)
    if MODO == "exportar":
        print("DSN:", DSN)
        sys.exit(0)

if MODO == "tudo":
    cmd = [JAVA, "-jar", JAR, "-de", DSN, "-do", SES, "-mp", PASSES, "--gui.enabled=false"]
    print("Freerouting:", " ".join(cmd))
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
    log = (r.stdout or "") + (r.stderr or "")
    open(os.path.join(AQUI, "freerouting.log"), "w", encoding="utf-8").write(log)
if not os.path.exists(SES):
    sys.exit("Freerouting nao gerou o SES; ver freerouting.log")

board = pcbnew.LoadBoard(PCB)
if not pcbnew.ImportSpecctraSES(board, SES):
    sys.exit("falha ao importar o SES")
# O Freerouting estreita a trilha ao entrar em pads finos (USB-C, TSSOP). Minimo
# da JLCPCB para 2 camadas: 0,127 mm.
for t in board.GetTracks():
    if t.GetClass() == "PCB_TRACK" and t.GetWidth() < pcbnew.FromMM(0.127):
        t.SetWidth(pcbnew.FromMM(0.127))
for z in board.Zones():   # zona chega nos pads de passo fino (TSSOP, SOT-665)
    z.SetLocalClearance(pcbnew.FromMM(0.2))
    z.SetMinThickness(pcbnew.FromMM(0.15))
pcbnew.ZONE_FILLER(board).Fill(board.Zones())
board.Save(PCB)

# Conferencia da isolacao
erros = []
for t in board.GetTracks():
    rede = t.GetNetname()
    pontos = [t.GetStart(), t.GetEnd()]
    if t.GetClass() == "PCB_TRACK" or t.GetClass() == "PCB_ARC":
        a, b = t.GetStart(), t.GetEnd()
        pontos = [pcbnew.VECTOR2I(int(a.x + (b.x - a.x) * k / 10), int(a.y + (b.y - a.y) * k / 10))
                  for k in range(11)]
    for pt in pontos:
        hv = area_hv(pcbnew.ToMM(pt.x), pcbnew.ToMM(pt.y))
        if (rede in HV) != hv:
            erros.append("%s %s em (%.1f, %.1f)" % (t.GetClass(), rede, pcbnew.ToMM(pt.x) - OX,
                                                     pcbnew.ToMM(pt.y) - OY))
            break
n_trilhas = len([t for t in board.GetTracks() if t.GetClass() == "PCB_TRACK"])
n_vias = len([t for t in board.GetTracks() if t.GetClass() == "PCB_VIA"])
print("Trilhas: %d, vias: %d" % (n_trilhas, n_vias))
with open(os.path.join(AQUI, "isolacao.rpt"), "w", encoding="utf-8") as f:
    f.write("Conferencia da isolacao rede eletrica x logica (rotear_pcb.py)\n")
    f.write("Trilhas: %d, vias: %d\n" % (n_trilhas, n_vias))
    f.write("Itens fora da propria area: %d\n" % len(erros))
    for e in erros:
        f.write(e + "\n")
print("Itens que atravessam a isolacao:", len(erros))
for e in erros[:30]:
    print("  ", e)
