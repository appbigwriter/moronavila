# Pendências da rev. A (controlador de bombas)

Escolhas que não estavam em `projeto-placa.md`, com a opção adotada e o motivo, e o que depende do usuário, de bancada ou do local. Data: 30/11/2026.

## Precisa de decisão do usuário

1. **Tamanho da placa: 170 × 120 mm em vez de ~120 × 80 mm.** As 24 entradas com borne de 3 vias ocupam 72 posições. Em passo de 3,5 mm (o que o projeto pedia) são 252 mm de borda, que não cabem em 120 × 80 junto com os relés, a rede, RS485, 4–20 mA e USB. Adotado: bornes de **passo 2,54 mm** (Phoenix MPT 0,5, blocos de 12 polos, 4 entradas por bloco, fio de 0,14 a 0,5 mm²) e placa de 170 × 120 mm. Alternativa: manter 3,5 mm e ir para uns 180 × 130 mm. Escolher antes de fabricar; a caixa IP65 precisa comportar a placa.
2. **B1 e B2 nunca ligadas juntas.** Os requisitos deixam "não liga junto se o circuito não aguentar (confirmar)". Adotado: `exclusivas = sim` (uma bomba de baixo por vez, B1 com prioridade) e no mínimo 10 s entre duas partidas quaisquer. Se o circuito aguentar, desligar na página (`exclusivas=0`).
3. **Troca para a B3.** Depende da hidráulica (pergunta 4 dos requisitos). Adotado: `reserva = nenhuma` (a placa só avisa `reserva_indisponivel`). Se a B3 estiver ligada às duas linhas com retenção, configurar `reserva=b1`, `b2` ou `ambas`.
4. **Comando manual da B1 sem notícia da placa de cima.** Adotado: o automático não liga, mas o comando manual do aplicativo liga pelo tempo pedido (limitado aos 20 min), com as proteções da cisterna B. Se preferir bloquear até o manual nesse caso, é uma linha em `condB1`.
5. **Relé de bloqueio (NF).** Adotado: o NF é acionado (abre) quando há proteção ativa (origem baixa, sensor 4–20 mA em falha, boia mínima), quando a bomba está em falha travada ou em "desliga manual". **Não** é acionado por falta de notícia da placa de cima, para a boia antiga continuar enchendo a R na fase de transição. Com a placa desligada o NF fica fechado (não bloqueia) e o NA aberto (não liga): a bomba só anda pela boia antiga, como hoje.
6. **Tempo máximo da B2: 180 min**, sem base. Ajustar com a vazão real (`b2_tempo_max_min`).
7. **Faixas de corrente das bombas.** Só `i_parada` (0,3 A, "não partiu") vem ligado. "Rodando a seco" e "sobrecorrente" ficam desligados (`i_seca = 0`, `i_max = 0`) até medir cada motor no local: rodar normal, anotar a corrente e configurar, por exemplo, `b1_i_seca` = 70% e `b1_i_max` = 130% da corrente normal.

## Hardware: conferir na revisão visual / bancada

8. **Placa não fabricada nem revisada por pessoa.** A rev. A foi posicionada por script e roteada por script (região dos relés e rede) e pelo Freerouting (resto). DRC sem erro, mas o roteamento automático precisa de revisão visual: trilhas longas de entrada, retorno de GND do buck e caminho da corrente das bobinas. Ajustar o que for preciso antes de pedir.
9. **Orientação da entrada de fio dos bornes.** O script supõe a abertura do borne voltada para a borda da placa; conferir no visualizador 3D e girar 180° se estiver ao contrário.
10. **Isolação junto do COM dos relés.** O pino COM do G5LE-1 fica entre os dois pinos da bobina (3,5 mm de borda a borda no footprint). A regra de 6 mm vale para todo o resto; dentro do pátio do relé vale 3 mm, e dois recortes de 1 mm de cada lado do COM alongam a distância de escoamento. Conferir com a norma (isolação básica 250 V) e com o datasheet da Omron.
11. **Footprint do ESP32-S3-MINI-1U.** O símbolo do KiCad 10 aponta para `RF_Module:ESP32-S2-MINI-1U` (mesmo desenho de pads). Conferir com o datasheet do S3-MINI-1U antes de fabricar.
12. **PESD3V3L4UW** está em `Power_Protection`, não em `Diode` como dizia o projeto-placa. Mesmo componente.
13. **MCP23017: GPA7 e GPB7 só saída** nas revisões atuais do CI (errata da Microchip). Cada MCP usa 14 entradas (GPA0–6, GPB0–6); as 24 entradas cabem (U6: 1–14, U7: 15–24). GPA7/GPB7 ficam sem ligação e o firmware as configura como saída em nível baixo.
14. **Indutor do buck AP63203: 6,8 µH** (Bourns SRN6045TA). Valor escolhido por cálculo de ondulação com 24 V de entrada; conferir a tabela do datasheet da Diodes.
15. **Laço 4–20 mA:** 300 Ω (2512, 1 W) em série no +24 V de cada laço limita o curto a ~53 mA; shunt de 150 Ω (2512, 1 W). O transdutor fica com ~15 V a 20 mA; conferir a tensão mínima do modelo comprado. O shunt é de 1%: calibrar no firmware se precisar de mais precisão.
16. **RS485:** polarização de 680 Ω e terminação de 120 Ω por jumper de solda (JP1, aberto). Fechar o JP1 só na placa que fica na ponta do barramento. Conferir se o PZEM-016 precisa de alimentação no lado RS485 (o borne só leva A, B e GND).
17. **USB-C só alimenta a lógica** (diodo para o buck); os relés e sensores ficam sem 24 V quando a placa está só na USB. Serve para gravar e configurar na bancada.
18. **Sinal de 24 V ligado por engano numa entrada:** o resistor de 1 kΩ (0603) dissipa ~0,36 W enquanto durar. Se quiser robustez a esse erro, trocar por 0805/1206 ou 4,7 kΩ.
19. **Watchdog por hardware para os relés** (bomba de carga no pino de "vida" alimentando as bobinas) não foi incluído: a regra "travada = relés soltos" está coberta pelo watchdog de tarefa do ESP32, que reinicia o chip (e os pull-downs soltam os relés), e pelo intertravamento por boia no quadro. Avaliar para a rev. B.
20. **Códigos LCSC** da BOM em branco: não foram conferidos no catálogo. Preencher e checar estoque antes do pedido; conferir também a rotação de cada peça no CPL (o padrão do KiCad e o da JLCPCB diferem em alguns encapsulamentos).
21. **Registradores do PZEM-016** (tensão, corrente 32 bits com a palavra baixa primeiro, potência, energia, frequência, FP, alarme) implementados conforme o manual do PZEM-004T v3/016; conferir com um PZEM real. O endereço Modbus de cada um precisa ser gravado antes (padrão do firmware: B1 = 1, B2 = 2, B3 = 3; B4 = 1 na placa de cima).

## Firmware

22. **Testes `native`:** não há gcc nesta máquina, então `pio test -e native` não compila. Os mesmos testes foram compilados com o MSVC (Build Tools 2022) por `firmware/testes_msvc.bat`: 44 de 44 passam. Instalar gcc (MSYS2) para rodar pelo PlatformIO.
23. **Biblioteca comum.** O firmware não usa `_comum/firmware-lib/MoronaIoT`: ela trava o laço até 15 s reconectando o Wi-Fi, lê credenciais só em tempo de compilação e emite `#warning` sem `credenciais.h` (o `pio run` sairia com aviso). A parte de rede ficou em `src/rede.cpp` (não bloqueante, credenciais na NVS). Candidatos a ir para a biblioteca comum: conexão MQTT não bloqueante, página local com senha, configuração por AP no primeiro uso.
24. **Fila de eventos só na memória** (16 eventos). Com o MQTT fora por muito tempo, eventos antigos se perdem. Fila em LittleFS fica para a próxima revisão (candidato à biblioteca comum).
25. **ESP-NOW:** canal fixo (`canal`, padrão 1). Com Wi-Fi, o rádio segue o canal do AP: as duas placas precisam estar no mesmo AP/canal, e o AP com canal fixo. A telemetria mostra `canal` e `canal_configurado` para conferir. As mensagens levam HMAC-SHA256 (truncado em 8 bytes) com a chave do par (`chave_par`), contador de boot (NVS) e sequência: autentica o remetente e descarta repetição, mas não cifra o conteúdo. O SHA-256 é código próprio em `protocolos.cpp` (testado com os vetores do FIPS e da RFC 4231), não o mbedtls, para a mesma rotina rodar nos testes no PC. Limite conhecido: o receptor não grava o último (boot, seq); logo após reiniciar, uma mensagem gravada antes pode ser aceita uma vez, até chegar a próxima genuína. `chave_par` precisa ser longa e aleatória (16+ caracteres). Configurar `par_mac` (MAC da outra placa) para sair do broadcast.
26. **Primeiro uso:** sem SSID configurado, a placa abre o AP `caixas-nivel-<id>` com a senha `moronavila`. Trocar e definir `pagina_senha` na primeira configuração. Sem `pagina_senha`, a página em modo estação é só leitura.
27. **Teste de alcance do ESP-NOW** entre o 3º andar e as bombas (projeto-placa, item 7.6) continua pendente, com dois ESP32 quaisquer.

## Integração

28. A migração `supabase/migrations/20261201_iot_caixas-nivel.sql` não foi aplicada. Ela não altera tabelas existentes; o vínculo com `rooms` só é criado se a tabela existir no schema escolhido.
29. Quais caixas abastecem quais unidades (pergunta 7 dos requisitos): preencher `iot_reservatorio_unidades` depois de levantar no local.
30. O agente local (assinar MQTT, gravar no sistema, consultar `GET /api/iot/comandos`) não foi escrito nesta etapa; o contrato está em `docs/contrato-mqtt.md`.
31. **Regra mínima de trilha e folga em 0,127 mm** (era 0,2 mm): o Freerouting estreita a trilha ao entrar em pads finos. 0,127 mm é o mínimo da JLCPCB para 2 camadas; se for usar outro fabricante, conferir.
32. **Relé G5LE-1: isolação bobina-contato.** Conferir no datasheet se o G5LE-1 tem isolação reforçada entre bobina e contato (rede de 127/220 V no contato, bobina e lógica em baixa tensão). Se não tiver, avaliar a troca por relé com isolação reforçada, tipo G2RL, e refazer o footprint e a distância na placa.
33. **`isolacao.rpt` não é prova de isolação.** O relatório só confere a posição das trilhas em relação à zona de rede. Quem garante folga e distância de escoamento é o DRC do KiCad com as regras de isolação; rodar o DRC e arquivar o resultado antes de fabricar.
34. **Footprint do ESP32-S2-MINI-1U.** Confirmar que os pads do footprint são iguais aos do ESP32-S3-MINI-1U (o projeto usa o S3). Se for possível montar o S2 no mesmo desenho, conferir pelo datasheet pino a pino, incluindo os pinos de strapping.
