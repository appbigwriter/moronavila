# Roteamento com o Freerouting, em três passos (rodar DEPOIS de gerar_pcb.py):
#
#   1. "C:\Users\OEM\AppData\Local\Programs\KiCad\10.0\bin\python.exe" rotear.py exportar
#   2. cd rotas
#      "C:\Program Files\Eclipse Adoptium\jre-25.0.5.10002-hotspot\bin\java.exe" -jar
#         C:\Users\OEM\tools\freerouting\freerouting-2.6.0.jar -de energia.dsn -do energia.ses
#         -mp 20 --gui.enabled=false
#   3. "C:\Users\OEM\AppData\Local\Programs\KiCad\10.0\bin\python.exe" rotear.py importar
#
# O Freerouting só enxerga as classes de rede do energia.kicad_pro (larguras e folgas),
# não o .kicad_dru: a isolação de 6 mm da rede vem das áreas proibidas (faixa de 18 a
# 24 mm e recorte) e é conferida pelo DRC do KiCad depois da importação.

import os
import sys

import pcbnew

AQUI = os.path.dirname(os.path.abspath(__file__))
PCB = os.path.join(AQUI, "energia.kicad_pcb")
DSN = os.path.join(AQUI, "rotas", "energia.dsn")
SES = os.path.join(AQUI, "rotas", "energia.ses")


def exportar():
    os.makedirs(os.path.dirname(DSN), exist_ok=True)
    board = pcbnew.LoadBoard(PCB)
    # Sem as zonas de GND no DSN: o Freerouting trataria o GND como plano e daria a rede por
    # ligada mesmo com ilhas soltas. Assim ele roteia o GND também; as zonas voltam ao importar
    # (o arquivo .kicad_pcb não é alterado nesta etapa).
    for z in list(board.Zones()):
        if not z.GetIsRuleArea():
            board.Remove(z)
    if not pcbnew.ExportSpecctraDSN(board, DSN):
        raise SystemExit("falha ao exportar o DSN")
    print("DSN:", DSN)


# Trilhas desenhadas por script onde o Freerouting não conseguiu (o neutro, AC_N, com
# 2 mm de folga entre os condutores da rede, não cabia entre o fusível e o varistor).
# Coordenadas em mm a partir do canto superior esquerdo da placa; tudo na face de baixo,
# do lado da rede (x < 18 mm), longe da faixa de isolação.
X0, Y0 = 100.0, 100.0
ROTAS_MANUAIS = [
    # rede, largura, camada, pontos
    ("AC_N", 0.6, pcbnew.B_Cu, [(9.0, 6.0), (16.2, 6.0)]),                        # J1.1 -> RV1.2
    ("AC_N", 0.6, pcbnew.B_Cu, [(16.2, 6.0), (17.4, 7.2), (17.4, 19.5), (13.0, 23.9),
                                (13.0, 35.5), (6.0, 35.5)]),                       # RV1.2 -> PS1.2
]


def desenhar_manuais(board):
    redes = board.GetNetsByName()
    for nome, largura, camada, pontos in ROTAS_MANUAIS:
        rede = redes[nome]
        for (xa, ya), (xb, yb) in zip(pontos, pontos[1:]):
            t = pcbnew.PCB_TRACK(board)
            t.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(X0 + xa), pcbnew.FromMM(Y0 + ya)))
            t.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(X0 + xb), pcbnew.FromMM(Y0 + yb)))
            t.SetWidth(pcbnew.FromMM(largura))
            t.SetLayer(camada)
            t.SetNet(rede)
            board.Add(t)


def importar():
    board = pcbnew.LoadBoard(PCB)
    if not pcbnew.ImportSpecctraSES(board, SES):
        raise SystemExit("falha ao importar o SES")
    desenhar_manuais(board)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    board.Save(PCB)
    trilhas = [t for t in board.GetTracks() if t.Type() == pcbnew.PCB_TRACE_T]
    vias = [t for t in board.GetTracks() if t.Type() == pcbnew.PCB_VIA_T]
    print(f"importado: {len(trilhas)} trilhas, {len(vias)} vias")


if __name__ == "__main__":
    passo = sys.argv[1] if len(sys.argv) > 1 else ""
    if passo == "exportar":
        exportar()
    elif passo == "importar":
        importar()
    else:
        raise SystemExit("uso: rotear.py exportar | importar")
