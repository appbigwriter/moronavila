#!/usr/bin/env python3
"""Valida o docs/BACKLOG.md de um projeto IoT.

Confere, para cada story ("### US-NN titulo"):
  - campos Descricao, Aceite, Dependencias e Status presentes;
  - status entre todo, doing, done e blocked;
  - story "done" com SHA entre crases que existe no repositorio git (ou marcada "nao aplicada"/etc.
    no texto, o SHA continua obrigatorio);
  - dependencias apontando para stories que existem (ou "nenhuma" / texto livre sem "US-");
  - ausencia de ciclo entre dependencias;
  - numeracao sem repeticao.

Uso:  python scripts/validar_backlog.py [caminho/do/BACKLOG.md] [--sem-git]
Sai com codigo 1 se houver erro. Nao altera nenhum arquivo.
"""
import re
import subprocess
import sys
from pathlib import Path

STATUS_VALIDOS = {"todo", "doing", "done", "blocked"}
CAMPOS = ("Descrição", "Aceite", "Dependências", "Status")


def ler_stories(texto):
    """Devolve {id: {"titulo", "campos", "linha"}} e a lista de ids repetidos."""
    stories, repetidos = {}, []
    atual = None
    for n, linha in enumerate(texto.splitlines(), 1):
        m = re.match(r"^###\s+(US-\d+)\s+(.*)$", linha)
        if m:
            atual = m.group(1)
            if atual in stories:
                repetidos.append(atual)
            stories[atual] = {"titulo": m.group(2).strip(), "campos": {}, "linha": n}
            continue
        if linha.startswith("#"):
            atual = None
            continue
        m = re.match(r"^- (Descrição|Aceite|Dependências|Status):\s*(.*)$", linha)
        if m and atual:
            stories[atual]["campos"][m.group(1)] = m.group(2).strip()
    return stories, repetidos


def commit_existe(sha, raiz):
    r = subprocess.run(["git", "-C", str(raiz), "cat-file", "-e", f"{sha}^{{commit}}"],
                       capture_output=True, text=True)
    return r.returncode == 0


def tem_ciclo(deps):
    visitando, ok = set(), set()

    def visita(u):
        if u in ok:
            return False
        if u in visitando:
            return True
        visitando.add(u)
        achou = any(visita(v) for v in deps.get(u, ()) if v in deps)
        visitando.discard(u)
        ok.add(u)
        return achou

    return [u for u in deps if visita(u)]


def validar(caminho, usar_git=True):
    texto = Path(caminho).read_text(encoding="utf-8")
    stories, repetidos = ler_stories(texto)
    erros = [f"{i}: numeração repetida" for i in repetidos]
    if not stories:
        erros.append("nenhuma story encontrada (### US-NN)")
    deps = {}
    for uid, s in stories.items():
        c = s["campos"]
        for campo in CAMPOS:
            if campo not in c or not c[campo]:
                erros.append(f"{uid}: falta o campo '{campo}'")
        status_txt = c.get("Status", "")
        palavra = re.match(r"^(\w+)", status_txt)
        status = palavra.group(1) if palavra else ""
        if status not in STATUS_VALIDOS:
            erros.append(f"{uid}: status '{status}' inválido (use {', '.join(sorted(STATUS_VALIDOS))})")
        shas = re.findall(r"`([0-9a-f]{7,40})`", status_txt)
        if status == "done":
            if not shas:
                erros.append(f"{uid}: story 'done' sem SHA entre crases")
            elif usar_git:
                for sha in shas:
                    if not commit_existe(sha, Path(caminho).resolve().parent):
                        erros.append(f"{uid}: SHA {sha} não existe no repositório")
        elif shas:
            erros.append(f"{uid}: status '{status}' com SHA (só 'done' leva SHA)")
        deps[uid] = set(re.findall(r"US-\d+", c.get("Dependências", "")))
        for d in deps[uid]:
            if d not in stories:
                erros.append(f"{uid}: depende de {d}, que não existe")
            if d == uid:
                erros.append(f"{uid}: depende de si mesma")
    for uid in tem_ciclo(deps):
        erros.append(f"{uid}: faz parte de um ciclo de dependências")
    resumo = {}
    for s in stories.values():
        m = re.match(r"^(\w+)", s["campos"].get("Status", ""))
        k = m.group(1) if m else "?"
        resumo[k] = resumo.get(k, 0) + 1
    return erros, resumo, len(stories)


def main(argv):
    args = [a for a in argv[1:] if not a.startswith("--")]
    caminho = args[0] if args else str(Path(__file__).resolve().parent.parent / "docs" / "BACKLOG.md")
    erros, resumo, total = validar(caminho, usar_git="--sem-git" not in argv)
    for e in sorted(set(erros)):
        print("ERRO", e)
    contagem = ", ".join(f"{k}={v}" for k, v in sorted(resumo.items()))
    print(f"{total} stories ({contagem}); {len(set(erros))} erro(s)")
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
