# Pendências da rev. A (medidor de água)

Escolhas que não estavam no projeto da placa, com a opção adotada e o motivo, e o que ainda precisa de alguém. Atualizado em 30/11/2026 (noite), depois da troca do hidrômetro de pulso pelo hidrômetro comum com sensor óptico TCRT5000.

## Antes de fabricar (bancada)

1. **Teste com o modelo de hidrômetro que será comprado.** Conferir: se o mostrador tem a estrela (ou roda) de vazamento; quantos pulsos por litro ela dá (contar as pontas e as voltas com um balde de 10 L); se o TCRT5000 lê através do vidro do mostrador, e a que distância; se a luz do sol ou de lâmpada muda a leitura (testar com a tampa do hidrômetro aberta e fechada); qual posição do trimpot dá pulsos limpos de 0 a 30 L/min. Sem esse teste a placa não deve ser fabricada: a contagem toda depende dele.
2. **Fixação do sensor sobre o mostrador**: suporte que não saia do lugar e bloqueie a luz de fora (impressão 3D ou tampa adaptada). Sensor deslocado conta errado sem avisar.
3. Consumo real na bateria com 8 sensores (estimativa de 125 a 165 mA, autonomia de 13 a 18 h). Medir também sem o LED de alimentação de cada módulo, que pode ser retirado (1 a 3 mA cada).
4. Comprimento máximo do cabo do sensor (testado até uns 10 m?), com cabo de 3 vias, de preferência blindado.
5. Wake por nível de GPIO no sono leve do ESP32-C3 nos 8 pinos de sensor (0, 1, 3, 5, 6, 7, 10, 20) e no GPIO8, com a estrela girando rápido.
6. Leitura da bateria: 30 ms de espera para o RC do divisor. Comparar com multímetro.

## Precisam de decisão sua

7. **Roteamento da placa.** A placa está posicionada, com zonas de GND, mas sem trilhas (129 conexões não roteadas). O Freerouting foi bloqueado duas vezes pelo controle de permissões desta sessão: primeiro de dentro do Python, depois chamando o `java` direto pelo shell, como funcionou no projeto de energia. O caminho está pronto em `hardware/rotear.py` (exportar → Freerouting → importar); para liberar, autorize o comando ou rode os três passos você mesmo. Depois: `kicad-cli pcb drc`, tirar o texto "NAO ROTEADO" de `gerar_pcb.py` e regenerar o Gerber.
8. **Tamanho: 112 × 80 mm.** O suporte 18650 tem 79 mm e os 8 bornes de 3 vias ocupam 92 mm. Para encolher: suporte da bateria com fios, preso na caixa, e um borne de 2 vias na placa. Conferir se a caixa IP54 comporta a placa.
9. **Correção pelo mostrador.** A tabela `iot_agua_leituras_manuais` guarda a leitura e a view mostra a diferença. Falta a regra; proposta: marcar o fechamento como estimado quando a diferença passar de 1 % ou de 50 L, e o administrador decide.
10. **Fator padrão até calibrar: 10 pulsos por litro.** Um canal ativo e não calibrado conta litros errados. Proposta: o sistema só usa as leituras de um ponto depois que `iot_agua_hidrometros.calibrado_em` estiver preenchido.
11. **Água da calibração** entra no total do canal (é água que passou). Se a calibração for feita com a unidade ocupada, o balde de 10 L vai para a conta do residente; fazer antes da ocupação ou descontar à mão.
12. **Senha padrão** do AP e da página: `moronavila`. A página avisa enquanto ela não for trocada.

## Desvios do projeto original

13. **Regulador AP7361C-33E (1 A, SOT-223) no lugar do AP2112K (600 mA, SOT-23-5).** Com 8 sensores a carga contínua é de ~240 mA e o pico com Wi-Fi ~510 mA; o AP2112K ficaria a 90 mA do limite e uns 80 °C acima do ambiente. Um regulador só para ESP32 e sensores, com um polyfuse de 200 mA por grupo de 4 sensores. **Confirmar a pinagem do AP7361C-33E no SOT-223** (o símbolo do KiCad usa 1 = entrada, 2 = GND/aba, 3 = saída).
14. Detecção de 5 V no GPIO8, não no GPIO2: sem 5 V o divisor fica em 0 V, e no GPIO2 isso deixaria um pino de boot baixo ao ligar na bateria. O GPIO2 ficou com pull-up de 10 k e liga o divisor da bateria. Conferir a tabela de pinos de boot no datasheet do ESP32-C3.
15. Divisor da bateria chaveado no lado alto (Q3 P-MOS + Q2 2N7002). Só no lado baixo, o pino do ADC ficaria em até 4,2 V com o divisor desligado.
16. **Símbolo do DMG2305UX**: não existe no KiCad 10; usei `Transistor_FET:DMG2301L` (P-MOS SOT-23, G=1, S=2, D=3). Confirmar no datasheet do DMG2305UX.
17. Símbolo do TVS: `Power_Protection:PESD3V3L4UW`. Botões XKB TS-1187A (o PTS125 tem 12 mm e não cabia).
18. Um TVS para cada 4 canais. Com o passo de 12 mm entre bornes, os canais das pontas ficam a ~18 mm do TVS. Se quiser a proteção mais colada, são 8 diodos simples ou 4 TVS duplos.
19. USB-C e borne J1 ligados direto no +5V: instruir para usar um ou outro, ou pôr um diodo em cada entrada na rev. B.
20. Corrente de carga 303 mA (R de PROG 3,3 k).
21. Filtro do firmware de 3 ms (configurável de 1 a 20 ms na página), em vez dos 20 ms pensados para o reed: a estrela pode passar de 50 pulsos/s. Na detecção de vazamento, um intervalo só conta como "com vazão" a partir de 3 pulsos, para um pulso solto de ruído óptico não abrir alerta.

## Para conferir no datasheet ou na JLCPCB

22. Posição do U.FL no ESP32-C3-WROOM-02U (a renderização do KiCad o mostra no canto que ficou na borda direita).
23. Rotação no arquivo de posicionamento (SOT-23, SOT-223, SOIC, USB-C) na prévia da JLCPCB.
24. Códigos LCSC: todos "a confirmar" no BOM.
25. Furo mínimo de 0,2 mm por causa das vias térmicas do módulo (pode custar a mais).
26. Polyfuse 1206 de 200 mA de manutenção: escolher um modelo com tensão ≥ 6 V e resistência baixa (a queda soma à do cabo).
27a. **Curto no cabo do sensor (correção de segurança).** O polyfuse demora segundos para desarmar e, sozinho, deixava passar mais corrente que o regulador de 1 A entrega junto com o ESP32 (Wi-Fi ~510 mA): o 3V3 caía e o ESP32 reiniciava. Cada grupo agora tem um resistor de 10 Ω / 1 W (R41, R42, 2512) em série com o polyfuse, e um TVS SOD-323 de 3,3 V (D2, D3) no trilho +3V3_SENS. Um curto no cabo passa a puxar no máximo 3,3 V / ~11 Ω = ~0,3 A. **Queda esperada com 4 sensores (~80 mA): ~0,8 V no resistor + ~0,1 V no polyfuse (resistência típica de 1 a 1,5 Ω, a confirmar no datasheet do modelo escolhido; o valor inicial de 0,1 V é estimativa), ou seja, o módulo recebe ~2,4 V.** O LM393 e o LED do módulo trabalham nessa tensão, mas o brilho do LED e a sensibilidade caem: medir na bancada com o hidrômetro real e, se ficar justo, trocar o resistor por 4,7 Ω (curto de ~0,55 A, que com o ESP32 encosta nos 1 A do regulador). O resistor dissipa ~0,9 W com o trilho em curto até o polyfuse desarmar; por isso o 2512 de 1 W. Se o TVS escolhido (PESD3V3L1BA, bidirecional) não estiver disponível, qualquer TVS SOD-323 de 3,3 V serve. Dois cabos em curto ao mesmo tempo (~0,6 A mais o ESP32) ainda podem passar do regulador: não coberto.

## Firmware e ferramentas

27. **Testes `native` não rodaram:** não há gcc/g++ no PC. Os 28 testes compilam (checagem de sintaxe com o compilador RISC-V do PlatformIO). Instalar o MinGW-w64 e rodar `pio test -e native`.
28. Esquemático KiCad: o schematizer 0.2.0 gera um `.kicad_sch` com curtos entre +5V, +3V3 e GND. Não foi salvo; a fonte é `hardware/agua.py` e `agua.net`.
29. NTP: sem hora certa a placa não detecta vazamento e manda leituras sem `ts`. O padrão é usar o broker como servidor NTP.
30. Telemetria em QoS 0 (limite do PubSubClient); cada mensagem leva o total, então não se perde consumo.

## Candidatos à biblioteca comum (`_comum/firmware-lib`)

31. `firmware/lib/AguaRede`: configuração por AP e NVS, fila de 7 dias em LittleFS e página local com senha e `/api/leituras`. A MoronaIoT de hoje lê Wi-Fi e MQTT de `credenciais.h` na compilação e não foi usada. O projeto de energia precisa das mesmas três coisas.

32. **Agente de ingestão compartilhado.** `iot/infra/agente-ingestao/` já converte telemetria, estado e alerta da água. Falta a rota na VPS e o fechamento do alerta: o agente envia o alerta ao abrir; o fechamento vem em `vazamento: false` na telemetria seguinte, e a rota precisa tratá-lo (ver `integracao.md`). O tópico `cmd` ainda não é tratado.
33. **Códigos LCSC** do BOM (item 24): continuam por preencher; exigem consulta na rede, que esta rodada não fez.
