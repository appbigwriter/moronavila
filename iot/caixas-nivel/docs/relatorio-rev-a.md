# Relatório da rev. A: controlador de bombas (caixas-nivel)

Execução autônoma em 30/11/2026, branch `iot/caixas-nivel-rev-a`. Nada foi enviado ao repositório remoto, nada foi aplicado no banco e nada foi pedido a fabricante.

## Resumo

| Etapa | Resultado | Verificação |
|---|---|---|
| 1. Circuito (SKiDL) | `hardware/controlador_bombas.py` gera `controlador_bombas.net` (174 componentes, 112 redes) | ERC do SKiDL sem erro nem aviso; todos os footprints conferidos na biblioteca do KiCad 10 pelo próprio script |
| 2. Esquemático | `controlador_bombas.kicad_sch` gerado por `gerar_esquematico.py` | `kicad-cli sch erc`: **0 violações**. A netlist exportada do esquemático é igual à do SKiDL (112 redes) |
| 3. PCB | `controlador_bombas.kicad_pcb`, 170 × 120 mm, 2 camadas, roteada (script + Freerouting) | DRC: **0 erros, 0 conexões não roteadas**, 195 avisos de serigrafia. Isolação: nenhuma trilha atravessa |
| 4. Fabricação | `hardware/fabricacao/rev-a/`: Gerber, furação, BOM e CPL JLCPCB | gerados depois do DRC sem erro; códigos LCSC em branco |
| 5. Firmware | `firmware/` (um firmware, papel na NVS) | `pio run`: **sucesso, 0 avisos**. Testes: 44 de 44 passam (compilados com MSVC; `pio test -e native` não roda aqui por falta de gcc) |
| 6. Integração | `supabase/migrations/20261201_iot_caixas-nivel.sql` (não aplicada) e `docs/contrato-mqtt.md` | migração não altera tabela existente |
| 7. Relatório | este arquivo e `docs/pendencias.md` | — |

## 1. Circuito

O script segue `projeto-placa.md`: fonte IRM-10-24 com fusível e varistor na entrada, buck AP63203 para 3,3 V, ESP32-S3-MINI-1U, dois MCP23017 com 24 entradas protegidas (1 kΩ em série, pull-up de 10 kΩ, 100 nF e TVS PESD3V3L4UW), ADS1115 com dois laços 4–20 mA, SP3485 para os PZEM-016, ULN2003A e seis relés G5LE-1.

**Regra de segurança no esquemático:** cada entrada do ULN2003A tem pull-down de 10 kΩ, e os relés só energizam com nível alto vindo do ESP32. Com a placa desligada, reiniciando ou com o chip resetado pelo watchdog, todos os relés ficam soltos.

O que foi acrescentado ou mudado em relação ao `projeto-placa.md` (todos com motivo em `pendencias.md`):
- USB-C com proteção ESD, para gravar e ver o console (os GPIO 19/20 já estavam reservados para USB). A USB alimenta só a lógica.
- Resistor de 300 Ω em série em cada laço 4–20 mA e grampo BAT54S na entrada do ADC, para um transdutor em curto não queimar o shunt nem o ADS1115.
- RS485 com polarização de linha e terminação de 120 Ω por jumper de solda.
- MCP23017 usa GPA0–6 e GPB0–6: GPA7/GPB7 são só saída nas revisões atuais do CI.
- Bornes das entradas em blocos de 12 polos com passo de 2,54 mm (em 3,5 mm não cabiam; ver pendência 1).

## 2. Esquemático

O gerador de esquemático do SKiDL 3.0 falha neste circuito (erro interno do `schematizer`). Por isso `gerar_esquematico.py` monta o `.kicad_sch` direto da netlist: cada símbolo da biblioteca do KiCad numa grade, com um rótulo de rede em cada pino, marcadores de "não conectado" e PWR_FLAG nas redes de alimentação. O desenho não é bonito, mas abre no KiCad, passa no ERC e serve para navegar no circuito. Para alterar o circuito, mexer em `controlador_bombas.py` e gerar de novo (`py controlador_bombas.py`, depois `py gerar_esquematico.py`).

## 3. PCB

`gerar_pcb.py` (Python do KiCad) posiciona tudo, desenha o contorno, os recortes e a zona de GND, faz à mão as trilhas da região dos relés e da rede elétrica e grava as regras. `rotear_pcb.py` exporta o DSN, o Freerouting roteia o resto e o script importa o resultado e confere a isolação.

- **Contorno 170 × 120 mm** (pedido: ~120 × 80; ver pendência 1). Quatro furos M3 nos cantos.
- **Bordas:** entradas 1–16 em cima, 17–20 e o 4–20 mA à esquerda, 21–24, RS485 e USB-C à direita; rede e os seis bornes dos relés embaixo. O módulo ESP32 fica no canto de cima, com o conector U.FL do próprio módulo junto da borda.
- **Isolação da rede elétrica:** a faixa de baixo (fonte, fusível, varistor, contatos dos relés e bornes) fica separada da lógica por recortes de 1 mm na placa e pela regra de 6 mm entre a classe de rede HV e qualquer outra (`controlador_bombas.kicad_dru`). Exceção: dentro do pátio de cada relé vale 3 mm entre o COM e a bobina, que é a distância do próprio G5LE-1; dois recortes de cada lado do COM aumentam a distância de escoamento (pendência 10). Para o Freerouting, a classe HV foi exportada com 6 mm, e a região dos relés foi roteada antes, por script, com trilhas travadas.
- **Zona de GND** nas duas faces, só na área da lógica.
- **Conferência da isolação** (`isolacao.rpt`): 1.724 trilhas e 285 vias; **nenhuma** trilha de rede elétrica entra na área da lógica e nenhuma trilha da lógica entra na faixa da rede.
- **DRC** (`drc.rpt`): **0 erros e 0 conexões não roteadas.** Ficam 195 avisos, todos de serigrafia (texto sobre cobre, textos sobrepostos, contorno de serigrafia cortado pelos recortes). Com `--schematic-parity` aparecem 49 avisos e nenhum erro: pinos sem uso da USB-C, os quatro furos de fixação e o atributo de BOM do JP1. O mínimo de trilha e de folga da placa foi ajustado para 0,127 mm (capacidade da JLCPCB em 2 camadas), porque o Freerouting estreita a trilha ao entrar em pads finos (USB-C, TSSOP); a folga entre redes continua 0,2 mm pela classe padrão.
- **Como chegou aí:** na primeira tentativa o Freerouting roteou tudo de uma vez e deixou 29 ligações sem rota, todas na região dos relés (bobinas, +24 V, contatos e rede), porque a folga de 6 mm da classe HV fechava os caminhos. A solução foi girar o ULN2003A, liberar uma faixa embaixo dele e traçar por script, travadas, as trilhas das bobinas (uma altura por relé), o barramento de +24 V, os contatos e a entrada da rede; o Freerouting (30 passes, 4 min) completou o resto.

## 4. Fabricação

Em `hardware/fabricacao/rev-a/` (gerado por `gerar_fabricacao.py` e `kicad-cli`, só depois do DRC sem erro):
- `gerber/` e `controlador_bombas_gerber_rev-a.zip`: cobre, máscara, pasta, serigrafia das duas faces, contorno (com os recortes) e furação (PTH e NPTH separados);
- `controlador_bombas_BOM_JLCPCB.csv`: 56 linhas, com a coluna LCSC **em branco** (os códigos não foram conferidos no catálogo) e a indicação SMT/THT;
- `controlador_bombas_CPL_JLCPCB.csv`: posição e rotação de 170 peças.

A serigrafia diz "REV A - REVISAR ANTES DE FABRICAR". Não fazer pedido antes da revisão visual (pendências 1, 8 a 11 e 20).

## 5. Firmware

Um firmware para as duas montagens. O papel (`cima` ou `baixo`), o mapa das 24 entradas, Wi-Fi, MQTT, canal do ESP-NOW e os parâmetros das bombas ficam na NVS, editáveis pela página local da placa ou pelo comando `config`.

- **Lógica pura** em `firmware/lib/logica` (sem Arduino): filtro de 5 s por entrada, faixa das caixas e coerência dos sensores, regras de B4 (cima) e de B1, B2, B3 (baixo), tempo máximo, intervalo mínimo de 5 min entre partidas (também depois de reiniciar), conferência pela corrente (não partiu, rodando a seco, sobrecorrente), troca para a B3, perda de notícia da placa de cima, Modbus do PZEM-016 e mensagem ESP-NOW assinada.
- **Hardware e rede** em `firmware/src`: controle numa tarefa própria a cada 100 ms com watchdog de 8 s; relés soltos antes de qualquer outra coisa no boot; Wi-Fi e MQTT (1883, usuário e senha) numa tarefa separada, sem travar o controle; página local com senha; AP próprio no primeiro uso.
- **B1 só liga sozinha com notícia recente da placa de cima** (até 10 min). Sem notícia, ela para e não religa no automático, e o relé de bloqueio não é acionado, para a boia antiga continuar funcionando na transição.
- **Testes:** 44 casos cobrindo cada condição de liga e desliga de B4, B1 e B2, a troca para a B3, a coerência dos pares e trios de sensores, o filtro, a perda de comunicação, comando manual, corrente, Modbus, mapa de entradas e assinatura do ESP-NOW. `pio test -e native` não compila nesta máquina (não há g++); os mesmos testes foram compilados com o MSVC em nível de aviso 4 por `firmware/testes_msvc.bat`: 44 de 44 passam, sem avisos.
- **`pio run`:** sucesso, sem avisos (ESP32-S3, Arduino 3.3.12). RAM 15,2%, flash 30,1%.
- A biblioteca comum `MoronaIoT` não foi usada (bloqueia o laço até 15 s e lê credenciais só na compilação); ver pendência 23.

## 6. Integração

- `supabase/migrations/20261201_iot_caixas-nivel.sql`: `iot_reservatorios` (8 caixas, R, cisternas A e B, já cadastradas), `iot_reservatorio_unidades` (unidades atendidas por caixa, com chave para `rooms` se existir), `iot_nivel_leituras` (faixa nas caixas, % e litros nas cisternas), `iot_bombas` (B1–B4 cadastradas) e `iot_bomba_eventos`. RLS: administrador tudo, morador lê níveis e bombas, só o servidor grava. Não altera nenhuma tabela existente. **Não aplicada.**
- `docs/contrato-mqtt.md`: tópicos, telemetria das duas placas, alertas, eventos, comandos `cmd` que o agente local pode publicar e o mapeamento para as tabelas.

## O que não funcionou ou ficou incompleto

- A primeira rodada do Freerouting deixou 29 ligações sem rota na região dos relés; resolvido com as rotas fixas por script (seção 3).
- `pio test -e native` não roda aqui (sem gcc); a verificação foi com MSVC.
- O gerador de esquemático do SKiDL falhou; o esquemático é o "por rótulos".
- Não houve revisão independente (agente verificador) das etapas: a execução foi feita por um agente só, como pedido. Recomenda-se uma revisão humana do esquemático e da placa antes de qualquer pedido.

## O que precisa do usuário, de bancada ou do local

Lista completa em `docs/pendencias.md`. Os principais:
1. Aceitar a placa de 170 × 120 mm com bornes de 2,54 mm, ou pedir a versão maior com bornes de 3,5 mm.
2. Revisão visual da PCB (orientação dos bornes, isolação junto do COM dos relés, footprint do ESP32-S3-MINI-1U).
3. Confirmar se B1 e B2 podem partir juntas e como a B3 se liga às linhas.
4. Teste de alcance do ESP-NOW entre o 3º andar e as bombas, e o canal fixo do AP.
5. Medir a corrente normal de cada bomba e configurar as faixas de "rodando a seco" e "sobrecorrente".
6. Preencher os códigos LCSC da BOM e revisar o posicionamento antes do pedido.
7. Aplicar a migração depois de revisada e levantar quais caixas abastecem quais unidades.

## Atualização: trabalho sem bancada (01/12/2026)

- Testes da lógica: de 53 para 64 casos (virada do `millis`, limiares de B2, notícia no limite, 4-20 mA nos extremos, reset de falha, escalonamento). Passam no MSVC, sem avisos. Um deles documenta o item 35 das pendências.
- Simulador em `firmware/simulador/` (cinco cenários, `simulador_msvc.bat`) para exercitar a lógica sem a placa.
- `scripts/validar_backlog.py` valida o BACKLOG.
- `guia-instalacao.md` e `troubleshooting-faq.md`, em rascunho.
- Continua parado, por depender do usuário, da bancada ou do local: tamanho da placa, revisão visual, relé G5LE-1, LCSC, gcc para `pio test`, ajustes de firmware, migração, agente local, painel, levantamento no local, testes de campo, revisão independente.

- Testes da lógica: de 64 para 72 casos, com as bordas do HMAC e do anti-repetição do ESP-NOW (US-31). Passam no MSVC.

- Relatório HTML da simulação (`scripts/relatorio_simulacao.py`, US-32): roda os cinco cenários do simulador e gera a página; testado com o simulador compilado no MSVC.
- `guia-bornes.md` (US-33) e `procedimento-troca-placa.md` (US-34), em rascunho. Ao escrever a troca de placa notei que a outra placa guarda o contador de boot em RAM: depois de trocar uma placa, a outra precisa reiniciar, senão descarta as mensagens da nova.

- Testes da lógica: de 72 para 85 casos (US-36). Os cenários extremos acharam dois defeitos, já corrigidos: a B3 ficava ligada em automático depois que a B1 voltava de uma falha (até o tempo máximo, prendendo a B1), e o 4-20 mA aceitava NaN. Ficam registrados porque mexem na lógica das bombas, que a revisão independente (US-26) ainda precisa olhar.
- `scripts/validar_config.py` (US-35) e cinco cenários novos do simulador com expectativas conferidas no relatório HTML (US-37): 10 de 10 cenários.
