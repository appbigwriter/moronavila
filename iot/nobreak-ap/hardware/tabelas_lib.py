# Gera sym-lib-table e fp-lib-table do projeto com as bibliotecas padrão do
# KiCad 10 usadas pelo esquemático e pela netlist. Assim o ERC/DRC do
# kicad-cli funciona mesmo sem as tabelas globais configuradas na máquina.
import os
import re

AQUI = os.path.dirname(os.path.abspath(__file__))
sch = open(os.path.join(AQUI, "nobreak.kicad_sch"), encoding="utf-8").read()
net = open(os.path.join(AQUI, "nobreak.net"), encoding="utf-8").read()
simbolos = sorted(set(re.findall(r'\(lib_id "([^":]+):', sch)))
footprints = sorted(set(re.findall(r'\(footprint "([^":]+):', net)))

with open(os.path.join(AQUI, "sym-lib-table"), "w", encoding="utf-8", newline="\n") as f:
    f.write("(sym_lib_table\n  (version 7)\n")
    for s in simbolos:
        f.write('  (lib (name "%s")(type "KiCad")(uri "${KICAD10_SYMBOL_DIR}/%s.kicad_sym")(options "")(descr ""))\n' % (s, s))
    f.write(")\n")

with open(os.path.join(AQUI, "fp-lib-table"), "w", encoding="utf-8", newline="\n") as f:
    f.write("(fp_lib_table\n  (version 7)\n")
    for s in footprints:
        f.write('  (lib (name "%s")(type "KiCad")(uri "${KICAD10_FOOTPRINT_DIR}/%s.pretty")(options "")(descr ""))\n' % (s, s))
    f.write(")\n")

print("símbolos:", simbolos)
print("footprints:", footprints)
