# -*- coding: utf-8 -*-
"""
Gera controlador_bombas.kicad_sch a partir da netlist do SKiDL.

O gerador de esquematico do proprio SKiDL 3.0 falha neste circuito
(schematizer: AttributeError em place.py), entao este script monta um
esquematico "por rotulos": cada simbolo da biblioteca do KiCad 10 vai numa
grade, organizado por bloco, e cada pino recebe um rotulo (label) com o
nome da rede. Pinos sem rede recebem marcador de nao-conectado. As redes de
alimentacao recebem PWR_FLAG. Serve para rodar o ERC do KiCad e para
navegar no circuito; o desenho nao e bonito.

Rodar (dentro de iot/caixas-nivel/hardware):
    py gerar_esquematico.py
"""
import os
import re
import uuid

AQUI = os.path.dirname(os.path.abspath(__file__))
SYM_DIR = os.environ.get(
    "KICAD10_SYMBOL_DIR", r"C:\Users\OEM\AppData\Local\Programs\KiCad\10.0\share\kicad\symbols")
NETLIST = os.path.join(AQUI, "controlador_bombas.net")
SAIDA = os.path.join(AQUI, "controlador_bombas.kicad_sch")
PROJETO = "controlador_bombas"
NS = uuid.UUID("6f1c3a4e-2b7d-4c55-9a51-0ca1a5000000")
REDES_POWER = ["+3V3", "VIN_BUCK", "VBUS", "AC_L", "AC_N"]  # GND e +24V ja sao saidas da PS1


def uid(*partes):
    return str(uuid.uuid5(NS, "/".join(str(p) for p in partes)))


# --------------------------------------------------------------------------
# Leitor de S-expressions minimo
# --------------------------------------------------------------------------
TOKEN = re.compile(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"]+')


def parse(texto):
    pilha = [[]]
    for t in TOKEN.findall(texto):
        if t == "(":
            pilha.append([])
        elif t == ")":
            fim = pilha.pop()
            pilha[-1].append(fim)
        elif t.startswith('"'):
            pilha[-1].append(t[1:-1].replace('\\"', '"').replace("\\\\", "\\"))
        else:
            pilha[-1].append(t)
    return pilha[0][0]


def filhos(no, nome):
    return [x for x in no if isinstance(x, list) and x and x[0] == nome]


def filho(no, nome):
    f = filhos(no, nome)
    return f[0] if f else None


def bloco(texto, nome):
    """Texto bruto do simbolo de topo 'nome' dentro de um .kicad_sym."""
    i = texto.find('\n\t(symbol "%s"\n' % nome)
    if i < 0:
        raise KeyError(nome)
    i += 1
    d, j = 0, i
    while True:
        c = texto[j]
        if c == '"':
            j += 1
            while texto[j] != '"':
                if texto[j] == "\\":
                    j += 1
                j += 1
        elif c == "(":
            d += 1
        elif c == ")":
            d -= 1
            if d == 0:
                return texto[i:j + 1]
        j += 1


_libs = {}


def simbolo_achatado(lib, nome):
    """Devolve (texto, pinos) do simbolo com 'extends' resolvido e nome Lib:Nome."""
    if lib not in _libs:
        with open(os.path.join(SYM_DIR, lib + ".kicad_sym"), encoding="utf-8") as f:
            _libs[lib] = f.read()
    txt = _libs[lib]
    b = bloco(txt, nome)
    m = re.search(r'\(extends "([^"]+)"\)', b)
    if m:
        pai = m.group(1)
        bp = bloco(txt, pai)
        # propriedades do filho substituem as do pai
        props_filho = dict(re.findall(r'\(property "([^"]+)" "((?:[^"\\]|\\.)*)"', b))
        def troca(mo):
            k = mo.group(1)
            if k in props_filho:
                return '(property "%s" "%s"' % (k, props_filho[k])
            return mo.group(0)
        bp = re.sub(r'\(property "([^"]+)" "((?:[^"\\]|\\.)*)"', troca, bp)
        bp = bp.replace('(symbol "%s_' % pai, '(symbol "%s_' % nome)
        b = bp.replace('(symbol "%s"' % pai, '(symbol "%s"' % nome, 1)
    b = b.replace('(symbol "%s"' % nome, '(symbol "%s:%s"' % (lib, nome), 1)
    arv = parse(b)
    # pinos[unidade][numero] = [(x, y, angulo)]; pinos da unidade 0 (comum) vao para a unidade 1
    pinos = {}
    for sub in filhos(arv, "symbol"):
        mu = re.match(r".*_(\d+)_(\d+)$", sub[1])
        if mu and int(mu.group(2)) > 1:
            continue                      # corpo alternativo (De Morgan): ignorado
        unidade = max(1, int(mu.group(1)) if mu else 1)
        for p in filhos(sub, "pin"):
            at = filho(p, "at")
            num = filho(p, "number")[1]
            pinos.setdefault(unidade, {}).setdefault(num, []).append(
                (float(at[1]), float(at[2]), float(at[3]) if len(at) > 3 else 0.0))
    return b, pinos


def caixa(pinos):
    xs = [x for v in pinos.values() for x, _, _ in v] or [0]
    ys = [y for v in pinos.values() for _, y, _ in v] or [0]
    return min(xs), max(xs), min(ys), max(ys)


def grade(v, passo=2.54):
    return round(round(v / passo) * passo, 3)


def efeito(oculto=False, justify=None):
    s = '(effects (font (size 1.27 1.27))%s)' % (" (justify %s)" % justify if justify else "")
    return ("(hide yes) " if oculto else "") + s


def main():
    net = parse(open(NETLIST, encoding="utf-8").read())
    comps = []
    for c in filhos(filho(net, "components"), "comp"):
        src = filho(c, "libsource")
        comps.append({
            "ref": filho(c, "ref")[1],
            "valor": filho(c, "value")[1],
            "fp": (filho(c, "footprint") or [None, ""])[1],
            "lib": filho(src, "lib")[1],
            "nome": filho(src, "part")[1],
        })
    redes_por_pino = {}
    for n in filhos(filho(net, "nets"), "net"):
        nome = filho(n, "name")[1]
        for nd in filhos(n, "node"):
            redes_por_pino[(filho(nd, "ref")[1], filho(nd, "pin")[1])] = nome

    # Simbolos usados (+ PWR_FLAG)
    libsym, pinos_sym = {}, {}
    for c in comps + [{"lib": "power", "nome": "PWR_FLAG"}]:
        chave = "%s:%s" % (c["lib"], c["nome"])
        if chave not in libsym:
            libsym[chave], pinos_sym[chave] = simbolo_achatado(c["lib"], c["nome"])

    raiz = uid("raiz")
    saida = []
    w = saida.append

    # ---- posicionamento: blocos em ordem de criacao, empacotamento em prateleiras
    LARG_PAPEL, MARGEM = 1150.0, 30.0
    x, y, alt_linha = MARGEM, MARGEM, 0.0
    instancias = []
    pares = [(c, u) for c in comps for u in sorted(pinos_sym["%s:%s" % (c["lib"], c["nome"])])]
    for c, unidade in pares:
        chave = "%s:%s" % (c["lib"], c["nome"])
        x0, x1, y0, y1 = caixa(pinos_sym[chave][unidade])
        larg = (x1 - x0) + 2 * 22.0          # espaco para os rotulos dos dois lados
        alt = (y1 - y0) + 2 * 12.0
        if x + larg > LARG_PAPEL:
            x, y, alt_linha = MARGEM, y + alt_linha, 0.0
        cx = grade(x + 22.0 - x0)
        cy = grade(y + 12.0 + y1)              # y do simbolo e invertido
        instancias.append((c, chave, unidade, cx, cy))
        x += larg
        alt_linha = max(alt_linha, alt)
    y_fim = y + alt_linha

    # PWR_FLAG numa linha ao final
    flags = []
    x = MARGEM
    for i, rede in enumerate(REDES_POWER):
        flags.append((rede, grade(x + 10), grade(y_fim + 20)))
        x += 40
    altura_papel = max(841.0, y_fim + 60)

    w('(kicad_sch\n\t(version 20250114)\n\t(generator "eeschema")\n\t(generator_version "9.0")')
    w('\t(uuid "%s")' % raiz)
    w('\t(paper "User" 1189 %d)' % int(altura_papel + 1))
    w('\t(title_block\n\t\t(title "Controlador de bombas - caixas-nivel")\n\t\t(date "2026-12-01")'
      '\n\t\t(rev "A")\n\t\t(company "MoronaVila")'
      '\n\t\t(comment 1 "Gerado de controlador_bombas.net por gerar_esquematico.py (esquematico por rotulos)")'
      '\n\t\t(comment 2 "Nao editar a mao: altere controlador_bombas.py e gere de novo")\n\t)')
    w("\t(lib_symbols")
    for chave in sorted(libsym):
        w("\t\t" + libsym[chave].replace("\n", "\n\t"))
    w("\t)")

    def simbolo(lib_id, ref, valor, fp, cx, cy, sem_bom=False, unidade=1):
        u = uid("sym", ref, unidade)
        w('\t(symbol\n\t\t(lib_id "%s")\n\t\t(at %.3f %.3f 0)\n\t\t(unit %d)' % (lib_id, cx, cy, unidade))
        w('\t\t(exclude_from_sim no)\n\t\t(in_bom %s)\n\t\t(on_board %s)\n\t\t(dnp no)'
          % ("no" if sem_bom else "yes", "no" if sem_bom else "yes"))
        w('\t\t(uuid "%s")' % u)
        w('\t\t(property "Reference" "%s" (at %.3f %.3f 0) %s)' % (ref, cx, cy - 3.81, efeito(sem_bom)))
        w('\t\t(property "Value" "%s" (at %.3f %.3f 0) %s)' % (valor.replace('"', "'"), cx, cy + 3.81, efeito()))
        w('\t\t(property "Footprint" "%s" (at %.3f %.3f 0) %s)' % (fp, cx, cy, efeito(True)))
        w('\t\t(property "Datasheet" "" (at %.3f %.3f 0) %s)' % (cx, cy, efeito(True)))
        for num in sorted(pinos_sym[lib_id][unidade]):
            w('\t\t(pin "%s" (uuid "%s"))' % (num, uid("pin", ref, num)))
        w('\t\t(instances (project "%s" (path "/%s" (reference "%s") (unit %d))))\n\t)'
          % (PROJETO, raiz, ref, unidade))

    def rotulo(nome, px, py, ang_pino, chave_uid):
        rot = (int(ang_pino) + 180) % 360
        just = {0: "left bottom", 180: "right bottom", 90: "left bottom", 270: "right bottom"}[rot]
        w('\t(global_label "%s" (shape passive) (at %.3f %.3f %d) %s (uuid "%s"))'
          % (nome, px, py, rot, efeito(justify=just), uid("lbl", *chave_uid)))

    sem_rede = 0
    for c, chave, unidade, cx, cy in instancias:
        simbolo(chave, c["ref"], c["valor"], c["fp"], cx, cy, unidade=unidade)
        for num, lst in pinos_sym[chave][unidade].items():
            rede = redes_por_pino.get((c["ref"], num))
            for k, (px, py, ang) in enumerate(lst):
                ax, ay = round(cx + px, 3), round(cy - py, 3)
                if rede:
                    rotulo(rede, ax, ay, ang, (c["ref"], num, k))
                else:
                    sem_rede += 1
                    w('\t(no_connect (at %.3f %.3f) (uuid "%s"))' % (ax, ay, uid("nc", c["ref"], num, k)))

    for i, (rede, fx, fy) in enumerate(flags):
        ref = "#FLG%02d" % (i + 1)
        simbolo("power:PWR_FLAG", ref, "PWR_FLAG", "", fx, fy, sem_bom=True)
        (px, py, ang), = pinos_sym["power:PWR_FLAG"][1]["1"]
        rotulo(rede, round(fx + px, 3), round(fy - py, 3), ang, (ref, "1", 0))

    w('\t(sheet_instances\n\t\t(path "/"\n\t\t\t(page "1")\n\t\t)\n\t)\n\t(embedded_fonts no)\n)')
    with open(SAIDA, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(saida) + "\n")
    print("Esquematico: %s (%d simbolos, %d pinos sem rede marcados como NC)"
          % (SAIDA, len(instancias), sem_rede))


if __name__ == "__main__":
    main()
