# Pendências da rev. A (medidor de água)

Escolhas que não estavam em `projeto-placa.md`, com a opção adotada e o motivo, e o que ainda precisa de alguém. Data: 30/11/2026.

## Precisam de decisão sua

1. **Roteamento da placa.** A placa está posicionada, com zonas de GND, mas sem trilhas (114 conexões não roteadas). O script `hardware/rotear.py` (Freerouting sem interface) foi escrito e não rodou: o brief proibia o Freerouting, e a autorização posterior chegou pelo coordenador, não por você, então o pedido de permissão foi negado. Se quiser o roteamento automático, rode `rotear.py` com o Python do KiCad ou libere o comando; depois, DRC de novo e Gerber sem o aviso. Roteamento à mão no KiCad também serve.
2. **Tamanho da placa: 102 × 68 mm, não 70 × 50.** O suporte 18650 da biblioteca (MPD BH-18650-PC) sozinho mede 79 × 22 mm. Alternativa para voltar a ~70 × 50: suporte com fios preso na caixa e um borne de 2 vias na placa. Confira se a caixa IP54 escolhida comporta 102 × 68.
3. **Correção pelo mostrador.** A tabela `iot_agua_leituras_manuais` guarda a leitura e a view mostra a diferença. Falta decidir a regra: proposta de marcar o fechamento como estimado quando a diferença passar de 1 % ou 50 L e deixar o administrador escolher.
4. **Senha padrão** do AP e da página: `moronavila`. A página avisa enquanto ela não for trocada. Se preferir uma senha por placa, dá para derivar do MAC e imprimir numa etiqueta.

## Desvios do projeto da placa

5. **Detecção de 5 V no GPIO8, não no GPIO2.** Sem 5 V o divisor fica em 0 V. No GPIO2 isso deixaria um pino de boot baixo ao ligar na bateria. O GPIO8 só precisa estar alto no modo de gravação, que só acontece com USB ligado (5 V presentes). O GPIO2 ficou com pull-up de 10 k (sempre alto no boot) e liga o divisor da bateria. Conferir no datasheet do ESP32-C3 a tabela de pinos de boot (item 3 do projeto).
6. **Divisor da bateria chaveado no lado alto.** Com o 2N7002 só no lado baixo, o pino do ADC ficaria em VBAT (até 4,2 V, acima dos 3,3 V do ESP32) com o divisor desligado. Foi acrescentado Q3, um segundo DMG2305UX, comandado por Q2 (2N7002), com 100 k de pull-up no gate.
7. **Símbolo do DMG2305UX.** Não existe na biblioteca do KiCad 10. Usei `Transistor_FET:DMG2301L` (Diodes, P-MOS SOT-23, G=1, S=2, D=3) com valor DMG2305UX. **Confirmar no datasheet do DMG2305UX** que a pinagem é a mesma.
8. **Símbolo do TVS:** `Power_Protection:PESD3V3L4UW` (o projeto citava `Diode:`). O `MCP73831-2-OT` existe com esse nome em `Battery_Management`.
9. **Botões:** o encapsulamento PTS125 é de 12 mm e não cabia. Troquei pelo XKB TS-1187A (5,1 mm).
10. **Um TVS para cada 4 canais**, entre os canais 2-3 e 6-7. Os canais das pontas ficam a ~12 mm do TVS. Se quiser a proteção mais colada, são 8 diodos simples ou 4 TVS duplos.
11. **USB-C e borne J1 ligados direto no +5V.** Com os dois ligados ao mesmo tempo, as fontes ficam em paralelo. Instruir para usar um ou outro, ou pôr um diodo em cada entrada na rev. B.
12. **Corrente de carga 303 mA** (R de PROG 3,3 k, a mais próxima de 300 mA).
13. **Regulador a ~16 mm da bateria** e o módulo a ~20 mm. Com placa maior, dava para afastar mais, se a temperatura medida justificar.

## Para conferir na bancada ou no datasheet

14. Posição do conector U.FL no ESP32-C3-WROOM-02U: a renderização 3D do KiCad o mostra no canto superior direito do módulo, que ficou na borda direita da placa. Confirmar no datasheet.
15. Consumo em sono leve com 8 canais (estimativa de ~1 mA do projeto). Cada pulso acorda a placa duas vezes (fecha e abre o reed), por ~25 ms cada.
16. Wake por nível de GPIO no sono leve do ESP32-C3 em todos os 8 pinos de pulso (0, 1, 3, 5, 6, 7, 10, 20) e no GPIO8. Testar cada canal com a placa na bateria.
17. Leitura da bateria: 30 ms de espera para o RC do divisor (50 k × 100 nF). Comparar com multímetro.
18. Modelo do hidrômetro (pulsos por litro, reed ou coletor aberto). O firmware aceita litros por pulso por canal (padrão 1 L).
19. Rotação do CPL na JLCPCB: algumas peças (SOT-23, SOIC, USB-C) costumam precisar de correção de rotação. Conferir na prévia da JLCPCB.
20. Códigos LCSC: todos "a confirmar" no BOM; nenhum foi conferido no site.
21. Furo mínimo de 0,2 mm por causa das vias térmicas do módulo. Na JLCPCB isso pode custar a mais; dá para trocar o encapsulamento por uma versão sem vias térmicas.

## Firmware e ferramentas

22. **Testes `native` não rodaram:** não há gcc/g++ no PC. Os 21 testes compilam (verificado com o compilador RISC-V do PlatformIO, só checagem de sintaxe). Instalar o MinGW-w64 e rodar `pio test -e native`.
23. **Esquemático KiCad:** o gerador do SKiDL (schematizer 0.2.0) produz um `.kicad_sch` com curtos entre +5V, +3V3 e GND e entre dois canais de pulso. Não foi salvo. A fonte de verdade é `hardware/agua.py` e `agua.net`. Para ter um esquemático revisável, desenhar no KiCad a partir da netlist.
24. **NTP:** sem hora certa a placa não detecta vazamento e manda leituras sem `ts`. Por padrão ela usa o broker como servidor NTP; o servidor local precisa responder NTP, ou configurar o roteador como servidor.
25. **QoS 0 na telemetria** (limite do PubSubClient). Sem problema para o consumo, porque cada mensagem leva o total.

## Candidatos à biblioteca comum (`_comum/firmware-lib`)

26. `firmware/lib/AguaRede`: configuração por AP e NVS (`AguaConfig`), fila de 7 dias em LittleFS (`AguaFila`) e página local com senha e `/api/leituras` (`AguaWeb`). A MoronaIoT de hoje lê Wi-Fi e MQTT de `credenciais.h` na compilação e não foi usada. O projeto de energia precisa das mesmas três coisas.
27. Se a MoronaIoT ganhar configuração em tempo de execução, o tópico e o formato do `<id>` já seguem o padrão dela.
