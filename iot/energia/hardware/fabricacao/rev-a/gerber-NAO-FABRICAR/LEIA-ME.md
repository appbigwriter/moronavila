# NÃO ROTEADO, NÃO FABRICAR

Estes Gerbers e arquivos de furação saíram da placa rev. A **sem nenhuma trilha**: as peças estão posicionadas, o contorno, o recorte de isolação e os planos de GND existem, mas as 65 ligações entre as peças ainda não foram desenhadas (não há roteador automático instalado).

Servem só para conferir contorno, furos, recorte e posição das peças num visualizador de Gerber. Uma placa feita a partir deles não funciona.

Antes de pedir:
1. Rotear a placa no KiCad (à mão ou com Freerouting) a partir de `../../../energia.kicad_pcb`.
2. Rodar o DRC de novo (`kicad-cli pcb drc`) e chegar a zero erros e zero ligações não roteadas.
3. Gerar os Gerbers de novo e conferir os códigos LCSC da BOM (`../BOM-energia-rev-a.csv`).
