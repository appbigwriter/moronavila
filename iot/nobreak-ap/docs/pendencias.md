# Pendências e escolhas da rev. A (mini nobreak 12 V)

Cada item é uma escolha que não estava em `projeto-placa.md`, ou um ponto que ficou em aberto na execução autônoma de 30/11/2026. Formato: o que foi adotado, por quê, e o que falta.

Legenda: **[usuário]** precisa de decisão ou ação sua; **[bancada]** só se resolve medindo a placa montada; **[info]** só registro.

## Processo

1. **[info] `iot/_comum/BRIEF-EXECUCAO.md` não existe no repositório.** A execução seguiu as regras repetidas na ordem de serviço e em `ROTEIRO-AUTONOMO.md`: branch `iot/nobreak-ap-rev-a`, um commit por etapa, nada fora de `iot/nobreak-ap/` além da migration, sem push, nada aplicado no banco, sem Freerouting.
2. **[info] Símbolo do carregador.** O roteiro mandava criar o símbolo do CN3722 em `_comum/kicad-lib/` se não houvesse BQ24650 nem CN3722. A biblioteca do KiCad 10 tem `Battery_Management:BQ24650`, então U3 é o BQ24650 e nenhum símbolo próprio foi criado (a pasta `hardware/lib/` não foi necessária).

## Circuito (etapa 1)

3. **[info] Carregador U3 = BQ24650**, com valores tirados do datasheet TI SLUSA75B (rev. jan/2020):
   - tensão de carga 2,1 V × (1 + 820k/140k) = **14,40 V**;
   - corrente 40 mV / 40 mΩ = **1 A** (tabela 1 do datasheet: 15 µH, 10 µF, 40 mΩ para 1 A);
   - MPPSET 499k/47k: a corrente começa a cair se a entrada do carregador baixar de ~13,9 V (protege a fonte de 15 V de sobrecarga);
   - terminação ligada (TERM_EN em VREF); recarga automática quando a bateria cai 50 mV/2,1 V abaixo do alvo (≈ 14,06 V);
   - MOSFETs síncronos AO3400A (30 V, SOT-23), diodo de bootstrap BAT54W, resistor de 10 Ω + 1 µF no VCC, como pede o datasheet.
4. **[usuário] Segundo NTC no pacote (J4 pino 2).** O pino TS do BQ24650 recebe um NTC 103AT próprio, com a rede 5,23k/30,1k do datasheet (janela 0–45 °C). Isso corta a carga por temperatura **em hardware**, mesmo com o ESP32 travado. O pacote precisa vir com **dois NTC 10k (103AT, B=3435)** colados nas células: um para o ESP32 (J4 pino 1) e um para o carregador (J4 pino 2). Sem o segundo NTC o TS fica alto e o carregador não carrega (falha segura).
5. **[info] Habilitação da carga (IO4).** Q7 (BSS138) puxa MPPSET abaixo de 75 mV. Gate com pull-up em +3V3, então **IO4 = 0 habilita a carga** e ESP32 em reset = carga desligada. A especificação dizia só "habilita o carregador"; a polaridade foi escolhida para falhar desligando a carga.
6. **[info] Corte da saída (IO3) com bomba de carga.** A especificação pedia pull-down em IO3 com saída ligada por padrão. Um nível fixo não cobre o caso "ESP32 travou depois de mandar desligar". Adotado: Q3 (DMP3013SFV) é ligado por Q4 (NPN com pull-up de base em +3V3); Q5 só desliga Q4 enquanto IO3 recebe PWM de ~10 kHz (C 100 nF + D7/D8 1N4148W + 1 µF/100k). **PWM parado (em 0, em 1 ou pino solto) = saída ligada.** Consequência: depois do corte a 11,6 V o ESP32 precisa ficar acordado gerando o PWM (consumo de ~20–30 mA do pacote, que ainda tem ~10%). Se ele travar nesse estado, a saída volta e quem protege é o BMS.
7. **[bancada] Dependência do +3V3 para manter a saída.** Com o regulador U7 morto, Q4 perde a base e a saída desliga. É a única falha de hardware que corta a saída sem o ESP32 mandar. Alternativa (rev. B): pull-up da base de Q4 em VSYS com divisor.
8. **[info] Teste de autonomia: IO10 desliga U2.** O projeto pedia "desligar U2 pelo pino EN" sem dizer o GPIO. Q6 (BSS138) puxa EN do TPS54202 para GND com IO10 = 1; pull-down de 100k no gate, então ESP32 em reset = U2 ligado. O LED verde, que a tabela colocava em IO10, foi para **IO20** (RXD da UART0, livre porque a gravação é pelo USB nativo). Motivo de não usar IO20 para o EN: ele tem pull-up interno no boot e poderia desligar U2 durante o reset.
9. **[info] Diodo ideal da bateria (U6) bloqueado com o buck presente.** CTL de U6 vem de V_BUCK por divisor 100k/47k. Sem isso, com a bateria recém-carregada (14,4 V) acima dos 13,7 V do buck, a bateria alimentaria a carga e o BQ24650 ficaria em CV segurando a carga pela bateria, sem nunca terminar. Na queda, até CTL baixar, o diodo de corpo de Q2 conduz: a saída não é interrompida (cai ~0,7 V por alguns milissegundos).
10. **[info] Buck U2 a 13,71 V** (220k/10k, FB 0,596 V). O TPS54202 opera em 100% de ciclo (datasheet SLVSD26C, seção 6.3.10), então os 15 V de entrada bastam.
11. **[bancada] Margem de 15 V para carregar a 14,4 V.** Entre a fonte e a bateria há o diodo D2 (SS34, ~0,4 V), o sensor de 40 mΩ e o MOSFET de lado alto. Com 15 V na entrada sobra ~0,5 V. O BQ24650 chega perto de 100% de ciclo, mas é preciso conferir em bancada se a carga chega a 14,4 V com a fonte real (e com queda no cabo). Se não chegar: fonte de 16–19 V (TPS54202 e BQ24650 aceitam; o TVS SMAJ18A teria de subir para SMAJ20A ou SMAJ22A).
12. **[info] VSYS por diodos Schottky** (D9 de VIN, D10 de VBAT, SS34). O 3,3 V sai de VSYS por U7 (AP63203WU, 4,7 µH, 2×22 µF, como no exemplo do datasheet Diodes). O consumo do ESP32 passa pelo shunt quando está na bateria, então entra na conta da autonomia.
13. **[info] Shunt Kelvin de 4 terminais** (Vishay WSK2512, 10 mΩ, footprint `R_Shunt_Vishay_WSK2512_6332Metric_T1.19mm`). A ligação Kelvin fica garantida pela netlist (pinos 2 e 3 só vão ao INA226). Corrente positiva = carregando; negativa = descarregando (mesmo sinal do JSON dos requisitos).
14. **[usuário] Peça do shunt na JLCPCB.** Shunt 2512 de 4 terminais é menos comum no estoque básico da LCSC. Se não houver, trocar por um 2512 de 2 terminais (10 mΩ, 1 W) e puxar as trilhas de sensor da borda interna dos pads (ajuste manual no PCB).
15. **[info] Proteção de entrada:** polyfuse 3 A (1812) + TVS unidirecional SMAJ18A logo depois. Com a fonte invertida o TVS conduz e o polyfuse abre. Capacitor eletrolítico de 47 µF/35 V na entrada para amortecer o pico na conexão a quente (recomendação do datasheet do BQ24650, seção 9.2.2.5).
16. **[info] Conectores.** J1 jack P4 (entrada) e J5 borne em paralelo; J3 borne de saída (o "P4 macho" da especificação fica no cabo); J2 borne para o pacote; J4 JST-XH 3 vias para os dois NTC; J6 USB-C só para gravação e monitor serial (VBUS não alimenta a placa: a placa precisa estar ligada na fonte ou na bateria para gravar).
17. **[info] STAT do LTC4412 sem uso** (U4 e U6, pino 4 em no-connect). STAT1/STAT2 do BQ24650 acendem LEDs (laranja carregando, verde completa) e não vão ao ESP32: o fim de carga é detectado pelo INA226 (tensão ≥ 14,3 V e corrente < 100 mA com carregador habilitado), o que libera GPIO. Os straps IO2 e IO8 ficam só com pull-up, como na especificação.
18. **[usuário] Fusível de 5 A do pacote e BMS** ficam fora da placa, no próprio pacote, como na especificação.

## Esquemático e ERC (etapa 2)

19. **[info] Esquemático só com rótulos.** O `nobreak.kicad_sch` foi gerado pelo SKiDL + schematizer no modo `labels`: cada pino tem um rótulo com o nome da rede, sem fios. A conectividade é a mesma da netlist; serve para ler e rodar o ERC, mas não é um desenho arrumado. O modo com posicionamento e fios rodou 40 min sem gravar arquivo nenhum e foi abandonado. **[usuário]** Se quiser um esquemático para imprimir, ele precisa ser redesenhado à mão a partir deste.
20. **[info] ERC do KiCad (`kicad-cli sch erc`): 0 erros, 131 avisos.** 124 são `lib_symbol_mismatch` (a cópia do símbolo gravada pelo schematizer difere em formatação da biblioteca; os pinos são os mesmos) e 7 são `footprint_link_issues` dos PWR_FLAG, que não têm footprint. Os PWR_FLAG só existem no esquemático; a netlist usada no PCB é gerada antes deles.
21. **[info] Tabelas de biblioteca do projeto.** Esta máquina não tem as tabelas globais do KiCad configuradas, então `hardware/` tem `sym-lib-table` e `fp-lib-table` próprias (geradas por `tabelas_lib.py`, apontando para as variáveis `KICAD10_SYMBOL_DIR` e `KICAD10_FOOTPRINT_DIR`).

## PCB (etapa 3)

22. **[usuário] A placa não está roteada: 155 ligações pendentes.** O coordenador liberou o Freerouting no meio da execução, mas o sistema de permissões desta sessão **bloqueou a execução do Java/Freerouting** (duas tentativas, negadas como ação não autorizada). Não houve contorno. Ficou pronto para você rodar:
    ```
    "C:/Users/OEM/AppData/Local/Programs/KiCad/10.0/bin/python.exe" rotear.py exportar
    "C:\Program Files\Eclipse Adoptium\jre-25.0.5.10002-hotspot\bin\java.exe" -jar C:\Users\OEM\tools\freerouting\freerouting-2.6.0.jar -de nobreak.dsn -do nobreak.ses -mp 20
    "C:/Users/OEM/AppData/Local/Programs/KiCad/10.0/bin/python.exe" rotear.py importar
    kicad-cli pcb drc -o drc.rpt nobreak.kicad_pcb
    ```
    O `exportar` tira as zonas do DSN (o Freerouting trataria cada zona como cobre cheio e bloquearia os pads de outras redes dentro dela); o `importar` traz as trilhas e preenche as zonas de novo. Todas as redes usam a classe Default (trilha 0,3 mm, via 0,6/0,3 mm).
23. **[info] Caminho de potência em zonas de cobre, não em trilhas.** 16 ligações pad a pad (entrada → polyfuse → buck → diodos ideais → Q3 → J3; pacote → shunt → Q2; carregador) viraram faixas de cobre em F.Cu de 2,5 mm (1,5 mm no carregador), cada rede com prioridade própria acima do GND. `checar_potencia.py` confere que as 16 ficaram contínuas depois do preenchimento (resultado: 16 de 16). Motivo de não usar classe de rede larga: VBAT e CHG_PH chegam a pinos de passo 0,5 mm (BQ24650 e INA226), onde uma trilha acima de 0,35 mm não respeita a folga de 0,2 mm. O Freerouting, quando rodar, ainda vai ligar esses pads com trilha fina por cima da zona, o que é inofensivo.
24. **[usuário] Cobre de 2 oz.** Faixa de 2,5 mm em 1 oz aguenta 2 A contínuos com folga e 5 A em pico curto. Se a carga real ficar perto de 2 A o tempo todo, pedir 2 oz na JLCPCB (custo maior).
25. **[bancada] Ligação SW do buck (U2 pino 2 → L2) fica com trilha fina.** O pino SW do TPS54202 fica entre GND e VIN no SOT-23-6, então não cabe faixa larga saindo pelo lado. São ~5 mm: depois do roteamento, alargar à mão para 0,6 mm (o máximo que a folga entre pinos permite).
26. **[info] Posicionamento por script** (`gerar_pcb.py`): peças principais em posições fixas, passivas perto da peça a que se ligam, sem cair nas faixas de potência. ESP32 no canto superior direito com a antena na borda (a área de exclusão do footprint fica parcialmente fora da placa, como recomenda a Espressif); NTC (J4) no canto inferior direito, longe do buck (canto superior esquerdo) e do carregador (lado esquerdo).
27. **[usuário] Revisão visual obrigatória** antes de rotear: lado de entrada do fio dos bornes J2, J3 e J5 (o script só garante que o corpo encosta na borda), boca do USB-C na borda de baixo, polaridade de D1, D2, D9 e D10, e se os botões BOOT/RESET (embaixo, no meio) ficam acessíveis na caixa.
28. **[info] Furos de 0,2 mm.** O footprint do ESP32-C3-WROOM-02 tem vias térmicas de 0,2 mm no pad de GND; a regra mínima de furo do projeto foi baixada para 0,2 mm para o DRC aceitar. Na JLCPCB, furo de 0,2 mm entra na faixa de custo extra (o padrão é 0,3 mm); alternativa: trocar pelo footprint sem vias térmicas.
29. **[info] DRC atual (sem roteamento): 155 erros, todos `unconnected_items`; 150 avisos de serigrafia** (texto sobre pad, texto sobreposto, texto perto da borda). Nenhum erro de folga, courtyard, furo ou borda.

## Fabricação (etapa 4)

30. **[usuário] Sem Gerber nem furação.** A regra da execução era gerar Gerber só com DRC sem erro; com 155 ligações pendentes não há Gerber. Depois de rotear e o DRC zerar: `kicad-cli pcb export gerbers -o fabricacao/rev-a/ nobreak.kicad_pcb` e `kicad-cli pcb export drill -o fabricacao/rev-a/ nobreak.kicad_pcb`.
31. **[usuário] BOM e CPL gerados (`fabricacao/rev-a/nobreak-bom-jlcpcb.csv` e `nobreak-cpl-jlcpcb.csv`, por `gerar_fabricacao.py`) sem códigos LCSC.** Não houve consulta ao estoque. Preencher a coluna "LCSC Part #" e conferir a rotação de cada peça na pré-visualização da JLCPCB (a convenção de rotação deles difere da do KiCad em vários footprints, em especial SOT-23, PowerDI3333 e o USB-C). Os pontos de teste ficaram fora; os bornes J1–J5 estão marcados "soldar a mão".
32. **[usuário] Tensão dos capacitores.** Vários capacitores estão só com o valor ("100nF", "1uF"). Os que ficam em redes acima de 5 V precisam ser de 25 V ou mais: os de CHG_SRP/CHG_SRN (100 nF 0805 do sensor do carregador) e os 22 pF do VFB. Os de +3V3, REGN (6 V) e VREF podem ser de 10 V.
33. **[info] Polyfuse 1812 de 3 A de manutenção**: confirmar que o modelo escolhido aguenta 16 V ou mais (há polyfuse 1812 de 6 V e de 16 V com o mesmo tamanho).

## Firmware (etapa 5)

34. **[usuário] `pio test -e native` não roda nesta máquina: falta gcc/g++ no PATH.** Os mesmos testes foram compilados com o MSVC (`/W4 /WX`, Visual Studio Build Tools 2022) por `firmware/scripts/testes_msvc.cmd`: 27 testes, 0 falhas. Para o comando padrão funcionar, instalar um MinGW-w64 (por exemplo pelo MSYS2) e pôr o `gcc` no PATH.
35. **[info] Autonomia com a rede presente.** O INA226 mede só a corrente da bateria. Com a rede presente a carga está no buck e não passa pelo shunt, então a autonomia mostrada é a da **última descarga** (média dos últimos 5 min dela, guardada na NVS como `potencia_ref_w`) ou do último teste de autonomia. Antes da primeira queda ou teste, `autonomia_min` vem `null`. Medir a carga com a rede presente exigiria um segundo INA226 na saída (rev. B).
36. **[info] Capacidade real do pacote.** O contador recalibra em 100 % no fim de carga (≥ 14,3 V e < 100 mA por 60 s com o carregador habilitado) e em 10 % no corte a 11,6 V. Quando uma descarga vai de 100 % até o corte, o firmware calcula a capacidade real; abaixo de 70 % da nominal (38,4 Wh) acende o alerta `trocar_celulas`. Até a primeira carga completa a porcentagem vem da tensão em repouso (`calibrado: false`), que numa LiFePO4 é pouco precisa.
37. **[info] Corte confirmado em 5 s** abaixo de 11,6 V, só sem rede. O teste de autonomia para antes (12,4 V ou 50 %), para não chegar perto do corte.
38. **[info] Estado sobrevive a travamento.** Energia do contador e estado do corte ficam em memória RTC (sobrevive a reset por watchdog), e a energia vai para a NVS a cada 10 min e em cada evento. Watchdog de 10 s na tarefa de controle, que roda separada do Wi-Fi/MQTT (a reconexão da MoronaIoT bloqueia até 15 s).
39. **[info] `credenciais.h`.** Um script de pré-build copia `_comum/credenciais.exemplo.h` para `firmware/include/credenciais.h` se ele não existir (o arquivo está no `.gitignore`). **[usuário]** Preencher com a rede IoT e o usuário/senha MQTT da placa antes de gravar. A flag `-I include` no `platformio.ini` faz a biblioteca MoronaIoT enxergar o arquivo; sem ela, o `#warning` da biblioteca aparecia mesmo com o arquivo presente.
40. **[info] Página local sem senha e só de leitura** (`/`, `/api/estado`, `/api/historico` com 2 h de histórico, um ponto por minuto). Os comandos (teste de autonomia etc.) só chegam pelo MQTT. Se quiser senha, como nas placas de medição, é uma mudança pequena.
