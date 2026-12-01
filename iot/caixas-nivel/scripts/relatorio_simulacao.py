"""Gera um relatorio HTML a partir dos cenarios do simulador da logica das bombas.

Uso:
  python scripts/relatorio_simulacao.py --exe firmware/.pio/msvc/simulador.exe [--saida relatorio.html]

Compile o simulador antes com firmware/simulador_msvc.bat. Cada cenario de
firmware/simulador/cenarios/*.txt e executado; o relatorio mostra o roteiro, a
saida, a contagem de partidas, paradas e falhas, e se o cenario terminou sem erro.
"""
import argparse
import html
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
CENARIOS = AQUI.parent / "firmware" / "simulador" / "cenarios"

RE_LIGOU = re.compile(r"^\[[\d:]+\] (B\d) LIGOU")
RE_DESLIGOU = re.compile(r"^\[[\d:]+\] (B\d) desligou")
RE_FALHA = re.compile(r"falha=(?!nenhuma\b)(\S+)")
RE_ALERTAS = re.compile(r"^\[[\d:]+\] alertas: (.*)$")


def resumir(saida):
    """Conta partidas, paradas, falhas e alertas distintos na saida do simulador."""
    partidas, paradas, falhas, alertas = {}, {}, set(), []
    for linha in saida.splitlines():
        m = RE_LIGOU.match(linha)
        if m:
            partidas[m.group(1)] = partidas.get(m.group(1), 0) + 1
        m = RE_DESLIGOU.match(linha)
        if m:
            paradas[m.group(1)] = paradas.get(m.group(1), 0) + 1
        if linha.startswith("[") and "motivo=" in linha:
            f = RE_FALHA.search(linha)
            if f:
                falhas.add(f.group(1))
        m = RE_ALERTAS.match(linha)
        if m and m.group(1) != "-":
            for a in m.group(1).split(","):
                if a not in alertas:
                    alertas.append(a)
    return {"partidas": partidas, "paradas": paradas, "falhas": sorted(falhas), "alertas": alertas}


def executar_exe(exe):
    def run(cenario):
        p = subprocess.run(
            [str(Path(exe).resolve()), str(cenario)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60
        )
        return p.returncode, p.stdout + p.stderr

    return run


def _contagem(d):
    return ", ".join("%s: %d" % (k, d[k]) for k in sorted(d)) or "nenhuma"


def _linha_html(linha):
    classe = ""
    if " LIGOU" in linha:
        classe = "liga"
    elif " desligou" in linha:
        classe = "desliga"
    elif "alertas:" in linha and not linha.rstrip().endswith("alertas: -"):
        classe = "alerta"
    elif RE_FALHA.search(linha) and "motivo=" in linha:
        classe = "falha"
    return '<span class="%s">%s</span>' % (classe, html.escape(linha))


def gerar(cenarios, executar, agora=None):
    """cenarios: lista de Path; executar(path) -> (codigo, saida). Devolve o HTML."""
    agora = agora or datetime.now()
    blocos, ok_total = [], 0
    for c in cenarios:
        codigo, saida = executar(c)
        ok = codigo == 0
        ok_total += ok
        resumo = resumir(saida)
        roteiro = Path(c).read_text(encoding="utf-8") if Path(c).exists() else ""
        corpo = "\n".join(_linha_html(l) for l in saida.splitlines())
        blocos.append(
            '<section id="%s"><h2>%s <span class="%s">%s</span></h2>'
            "<ul><li>Partidas: %s</li><li>Paradas: %s</li><li>Falhas: %s</li><li>Alertas: %s</li></ul>"
            "<details><summary>Roteiro</summary><pre>%s</pre></details>"
            "<h3>Saída</h3><pre>%s</pre></section>"
            % (
                html.escape(Path(c).stem),
                html.escape(Path(c).stem),
                "ok" if ok else "erro",
                "sem erro" if ok else "código %d" % codigo,
                html.escape(_contagem(resumo["partidas"])),
                html.escape(_contagem(resumo["paradas"])),
                html.escape(", ".join(resumo["falhas"]) or "nenhuma"),
                html.escape(", ".join(resumo["alertas"]) or "nenhum"),
                html.escape(roteiro),
                corpo,
            )
        )
    indice = "".join(
        '<li><a href="#%s">%s</a></li>' % (html.escape(Path(c).stem), html.escape(Path(c).stem)) for c in cenarios
    )
    return (
        '<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">'
        "<title>Simulação da lógica das bombas</title>"
        "<style>body{font-family:sans-serif;max-width:60rem;margin:2rem auto;padding:0 1rem}"
        "pre{background:#f4f4f4;padding:.6rem;overflow:auto;font-size:.85rem}"
        ".ok{color:#1a7f37}.erro{color:#c00}.liga{color:#1a7f37}.desliga{color:#555}"
        ".alerta{color:#b35900}.falha{color:#c00;font-weight:bold}</style></head><body>"
        "<h1>Simulação da lógica das bombas</h1>"
        "<p>Gerado em %s. %d de %d cenários terminaram sem erro. Simulação no PC, com a mesma "
        "<code>lib/logica</code> do firmware; não substitui a bancada.</p>"
        "<ul>%s</ul>%s</body></html>" % (agora.strftime("%d/%m/%Y %H:%M"), ok_total, len(cenarios), indice, "".join(blocos))
    )


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--exe", required=True, help="simulador compilado")
    ap.add_argument("--cenarios", default=str(CENARIOS), help="pasta dos cenarios .txt")
    ap.add_argument("--saida", default="relatorio-simulacao.html")
    a = ap.parse_args(argv)
    lista = sorted(Path(a.cenarios).glob("*.txt"))
    if not lista:
        print("nenhum cenario em", a.cenarios, file=sys.stderr)
        return 2
    Path(a.saida).write_text(gerar(lista, executar_exe(a.exe)), encoding="utf-8")
    print("relatorio em", a.saida)
    return 0


if __name__ == "__main__":
    sys.exit(main())
