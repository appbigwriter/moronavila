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
