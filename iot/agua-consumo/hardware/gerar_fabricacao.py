# -*- coding: utf-8 -*-
"""
Arquivos de fabricacao da rev. A no formato da JLCPCB:
  fabricacao/rev-a/agua-bom-jlcpcb.csv   (Comment, Designator, Footprint, LCSC Part #, MPN)
  fabricacao/rev-a/agua-cpl-jlcpcb.csv   (Designator, Mid X, Mid Y, Layer, Rotation)
  fabricacao/rev-a/gerber-NAO-ROTEADO-NAO-FABRICAR/  (so se o DRC nao tiver
      erro alem das conexoes nao roteadas)

Rodar com o Python comum:  py gerar_fabricacao.py
O codigo LCSC fica em branco ("a confirmar"): nenhum foi conferido no site.
"""

import collections
import csv
import os
import re
import subprocess

AQUI = os.path.dirname(os.path.abspath(__file__))
KICAD_CLI = r"C:\Users\OEM\AppData\Local\Programs\KiCad\10.0\bin\kicad-cli.exe"
PCB = os.path.join(AQUI, "agua.kicad_pcb")
NET = os.path.join(AQUI, "agua.net")
OUT = os.path.join(AQUI, "fabricacao", "rev-a")
GERBER = os.path.join(OUT, "gerber-NAO-ROTEADO-NAO-FABRICAR")

# pecas sem montagem (furos de fixacao)
SEM_MONTAGEM = re.compile(r"^H\d+$")


def natural(ref):
    m = re.match(r"([A-Z]+)(\d+)", ref)
    return (m.group(1), int(m.group(2))) if m else (ref, 0)


def ler_comps():
    t = open(NET, encoding="utf8").read()
    comps = []
    for blk in re.split(r"\(comp\s+", t)[1:]:
        ref = re.search(r'\(ref\s+"([^"]+)"\)', blk).group(1)
        val = re.search(r'\(value\s+"([^"]*)"\)', blk).group(1)
        fp = re.search(r'\(footprint\s+"([^"]*)"\)', blk).group(1)
        mpn = re.search(r'\(field\s+\(name\s+"MPN"\)\s+"([^"]*)"\)', blk)
        comps.append((ref, val, fp, mpn.group(1) if mpn else ""))
    return comps


def bom(comps):
    grupos = collections.OrderedDict()
    for ref, val, fp, mpn in sorted(comps, key=lambda c: natural(c[0])):
        if SEM_MONTAGEM.match(ref):
            continue
        if "TerminalBlock" in fp:
            val = mpn   # bornes: mesmo item, nomes diferentes so no esquema
        grupos.setdefault((val, fp, mpn), []).append(ref)
    caminho = os.path.join(OUT, "agua-bom-jlcpcb.csv")
    with open(caminho, "w", newline="", encoding="utf8") as f:
        w = csv.writer(f)
        w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #", "MPN", "Qtd"])
        for (val, fp, mpn), refs in grupos.items():
            w.writerow([val, ",".join(refs), fp.split(":")[1], "a confirmar", mpn, len(refs)])
    return caminho, len(grupos)


def cpl():
    bruto = os.path.join(OUT, "_pos.csv")
    subprocess.run([KICAD_CLI, "pcb", "export", "pos", "--format", "csv", "--units", "mm",
                    "--side", "both", "-o", bruto, PCB], check=True,
                   capture_output=True)
    caminho = os.path.join(OUT, "agua-cpl-jlcpcb.csv")
    with open(bruto, encoding="utf8") as fi, open(caminho, "w", newline="", encoding="utf8") as fo:
        r = csv.DictReader(fi)
        w = csv.writer(fo)
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        n = 0
        for row in sorted(r, key=lambda x: natural(x["Ref"])):
            if SEM_MONTAGEM.match(row["Ref"]):
                continue
            camada = "Top" if row["Side"].lower().startswith("top") else "Bottom"
            w.writerow([row["Ref"], f'{float(row["PosX"]):.3f}mm', f'{float(row["PosY"]):.3f}mm',
                        camada, f'{float(row["Rot"]):.0f}'])
            n += 1
    os.remove(bruto)
    return caminho, n


def drc_ok():
    rpt = os.path.join(AQUI, "drc.rpt")
    subprocess.run([KICAD_CLI, "pcb", "drc", "--severity-all", "-o", rpt, PCB], check=False,
                   capture_output=True)
    texto = open(rpt, encoding="utf8").read()
    erros = 0
    for bloco in re.split(r"\n(?=\[)", texto):
        m = re.match(r"\[([a-z_]+)\]", bloco)
        if m and "; error" in bloco and m.group(1) != "unconnected_items":
            erros += 1
    nao_roteadas = len(re.findall(r"^\[unconnected_items\]", texto, re.M))
    return erros, nao_roteadas


def gerber():
    os.makedirs(GERBER, exist_ok=True)
    subprocess.run([KICAD_CLI, "pcb", "export", "gerbers", "-o", GERBER + os.sep, "--layers",
                    "F.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts",
                    PCB], check=True, capture_output=True)
    subprocess.run([KICAD_CLI, "pcb", "export", "drill", "--format", "excellon",
                    "--excellon-separate-th", "-o", GERBER + os.sep, PCB], check=True,
                   capture_output=True)
    with open(os.path.join(GERBER, "LEIA-ME.txt"), "w", encoding="utf8") as f:
        f.write("NAO ROTEADO - NAO FABRICAR.\n"
                "Placa sem trilhas (so posicionamento e zonas de GND). Gerado apenas para\n"
                "conferir contorno, furos e serigrafia. Ver docs/relatorio-rev-a.md.\n")
    return sorted(os.listdir(GERBER))


def main():
    os.makedirs(OUT, exist_ok=True)
    comps = ler_comps()
    b, nb = bom(comps)
    c, nc = cpl()
    print(f"BOM: {b} ({nb} linhas)")
    print(f"CPL: {c} ({nc} pecas)")
    erros, nr = drc_ok()
    print(f"DRC: {erros} erros (fora as nao roteadas), {nr} conexoes nao roteadas")
    if erros == 0:
        arquivos = gerber()
        print(f"Gerber/furacao em {GERBER}: {len(arquivos)} arquivos")
    else:
        print("Gerber NAO gerado: o DRC tem erros alem das conexoes nao roteadas")


if __name__ == "__main__":
    main()
