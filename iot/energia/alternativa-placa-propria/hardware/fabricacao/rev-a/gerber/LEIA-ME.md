# Gerbers da placa rev. A (roteada)

Gerados de `../../../energia.kicad_pcb` depois do roteamento (Freerouting + o neutro AC_N desenhado por script em `../../../rotear.py`).

- DRC do KiCad 10.0.8: 0 erros, 0 ligações não roteadas, 66 avisos de serigrafia (texto sobre cobre ou sobreposto). Relatório em `../../../drc-rev-a.rpt`.
- Isolação: nenhuma trilha da rede passa de x = 17,7 mm e nenhuma trilha da lógica começa antes de x = 24,9 mm; o GND preenche a partir de x = 24 mm (faixa de 6 mm, com o recorte no meio).

Antes de pedir à fábrica (decisão do usuário):
1. Abrir a placa no KiCad e revisar o roteamento à vista, principalmente a alimentação (+5V, +3V3), o USB e o RS485.
2. Conferir os códigos LCSC que estão em branco na BOM (`../BOM-energia-rev-a.csv`) e a rotação das peças na pré-visualização da JLCPCB.
3. Ver `../../../../../docs/pendencias.md`.
