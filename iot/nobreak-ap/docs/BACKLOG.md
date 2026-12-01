# Backlog: mini nobreak 12 V (rev. A)

Base: [PRD.md](PRD.md) e [pendencias.md](pendencias.md) (a numeração entre parênteses é a de lá). Status: `todo`, `doing`, `done`, `blocked`. Nas stories concluídas, o commit está em `SHA`.

## Sprint 1: rev. A (etapas 1 a 7)

### US-01 Circuito em SKiDL
- Descrição: circuito completo da rev. A (buck, diodos ideais, chave de saída, carregador, INA226, regulador de 3,3 V, ESP32-C3) gerando a netlist.
- Aceite: `nobreak.py` gera `nobreak.net` (117 peças) e o ERC do SKiDL fecha com 0 erros.
- Dependências: nenhuma.
- Status: done. `57a98c6`

### US-02 Esquemático KiCad e ERC
- Descrição: esquemático gerado a partir do SKiDL, só com rótulos (sem fios).
- Aceite: `kicad-cli sch erc` sem erros (só avisos de formatação).
- Dependências: US-01.
- Status: done. `5ae9597`

### US-03 PCB posicionada
- Descrição: 80 x 60 mm, 2 camadas, peças posicionadas, caminho de potência em zonas, GND nas duas faces.
- Aceite: DRC sem erro de folga, courtyard, furo ou borda; só ligações não roteadas pendentes.
- Dependências: US-01.
- Status: done. `eea57f8`

### US-04 BOM e posicionamento JLCPCB
- Descrição: BOM e CPL em `hardware/fabricacao/rev-a/`.
- Aceite: arquivos gerados do PCB (sem códigos LCSC, ver US-14).
- Dependências: US-03.
- Status: done. `7465ce6`

### US-05 Firmware com lógica pura testada
- Descrição: firmware do ESP32-C3 com a lógica em `lib/NobreakLogica`, testes unitários e página local.
- Aceite: `pio run` sem avisos; testes sem falhas.
- Dependências: US-01 (pinagem).
- Status: done. `d3c61d3`

### US-06 Migration e contrato MQTT
- Descrição: migration de leituras, quedas, alertas e testes; `docs/contrato-mqtt.md`.
- Aceite: SQL escrito e revisado; contrato descreve tópicos, telemetria e comandos.
- Dependências: US-05.
- Status: done (não aplicada em banco). `83774d7`

### US-07 Correções da revisão independente
- Descrição: PMOS dos diodos ideais invertidos, religamento sem INA226, gravação na NVS, medição de capacidade, NTC de 20k, ajustes da migration (itens 47 a 49).
- Aceite: hardware regenerado, 15 de 15 faixas contínuas, 30 testes sem falhas.
- Dependências: US-01 a US-06.
- Status: done. `5c53ec5`

### US-08 Relatório da rev. A
- Descrição: `relatorio-rev-a.md` e `pendencias.md`.
- Aceite: situação por etapa e lista do que precisa do usuário.
- Dependências: US-07.
- Status: done. `59ad0ae`

## Sprint 2: revisão de segurança

### US-09 Teste de autonomia termina se o INA226 falhar
- Descrição: sem medidor o teste termina (`medidor_falhou`) e o buck volta; pedido de teste sem medidor é recusado.
- Aceite: teste unitário; o buck nunca fica desligado sem medição.
- Dependências: US-05.
- Status: done. `0df1f5a`

### US-10 Corte a 11,6 V também com VIN presente
- Descrição: corta por `vbat <= 11,6 V` com `ibat < 0`, sem depender de VIN (buck queimado ou teste de autonomia).
- Aceite: testes: descarga com rede corta; corrente positiva com rede não corta.
- Dependências: US-05.
- Status: done. `96b91f1`

### US-11 Fusível no pacote e polyfuse na saída
- Descrição: F2 (7,5 A, 1812) entre J2 e shunt; F3 (polyfuse 3 A, 1812) entre Q3 e J3.
- Aceite: netlist, esquemático, PCB (17 de 17 faixas contínuas), BOM e CPL regenerados.
- Dependências: US-03.
- Status: done. `bbb3cb0`

### US-12 Divisor do carregador em 0,1 % e alvo de 14,22 V
- Descrição: 866k/150k a 0,1 %; pior caso ~14,31 V. Limite de fim de carga do firmware em 14,0 V.
- Aceite: tensão de carga abaixo de 3,65 V por célula no pior caso; teste de fim de carga a 14,1 V.
- Dependências: US-03, US-05.
- Status: done. `8812a34`

### US-13 Economia de energia depois do corte
- Descrição: com a saída cortada e sem rede, desligar Wi-Fi e MQTT; voltar quando a rede volta. Deep sleep descartado (o PWM do IO3 mantém o corte; item 55). Pendências 51 e 52 registradas.
- Aceite: teste de `modoEconomia`; `pio run` sem avisos.
- Dependências: US-05.
- Status: done. `4ac9350`

## Sprint 3: roteamento e fabricação

### US-14 Rotear a placa
- Descrição: rodar o Freerouting (comandos no item 22), importar, rodar o DRC.
- Aceite: DRC sem erros; serigrafia revisada.
- Dependências: revisão visual (US-15); liberação de permissão para rodar o Java.
- Status: blocked (execução do Java negada na sessão).

### US-15 Revisão visual da PCB
- Descrição: lado de entrada dos bornes J2, J3 e J5, boca do USB-C, polaridade de D1, D2, D9 e D10, acesso aos botões (item 27); conferir o encaixe de F2 e F3 ao lado de RS1 e J2.
- Aceite: lista conferida pelo usuário.
- Dependências: US-03, US-11.
- Status: todo.

### US-16 Gerber e furação
- Descrição: `kicad-cli pcb export gerbers` e `drill` depois do DRC zerado; decidir 1 oz ou 2 oz (item 24) e os furos de 0,2 mm (item 28).
- Aceite: pacote de fabricação gerado e aceito na pré-visualização da JLCPCB.
- Dependências: US-14.
- Status: todo.

### US-17 Códigos LCSC e conferência da BOM
- Descrição: preencher "LCSC Part #", conferir rotações, tensão dos capacitores (itens 31 e 32), shunt de 4 terminais (14), polyfuse 1812 de 16 V (33), modelo do fusível F2 (18).
- Aceite: BOM com código em todas as linhas e rotações conferidas.
- Dependências: US-16.
- Status: todo.

## Sprint 4: bancada

### US-18 Primeira placa e medições de potência
- Descrição: montar a placa e conferir: carga chega a 14,2 V com fonte de 15 V (item 11); calibração do INA226 e do divisor de VIN; NTC de -10 a 60 °C; aquecimento das faixas e de Q1, Q2 e Q3 a 2 A e picos de 5 A.
- Aceite: medidas registradas em `pendencias.md`.
- Dependências: US-16, US-17.
- Status: todo.

### US-19 Troca rede/bateria, CTL da U6 e diodo de corpo da Q2
- Descrição: medir a troca no osciloscópio (câmera e AP não reiniciam) e a corrente pelo diodo de corpo da Q2 (~1,4 W a 2 A); se confirmar, gerar o CTL por comparador de VIN com histerese (item 51).
- Aceite: sem reinício da carga; dissipação da Q2 dentro do limite.
- Dependências: US-18.
- Status: todo.

### US-20 Teste de autonomia real e dimensionamento do pacote
- Descrição: medir com a carga de cada local (e câmera com infravermelho) e decidir 4S2P ou 4S3P; conferir o alerta "trocar células".
- Aceite: autonomia de 2 a 3 h com a carga real.
- Dependências: US-18.
- Status: todo.

### US-21 Wi-Fi na caixa IP65
- Descrição: testar o alcance com o módulo no canto da caixa.
- Aceite: telemetria estável no local de instalação.
- Dependências: US-18.
- Status: todo.

### US-22 Decidir o religamento com a rede presente
- Descrição: hoje exige bateria ≥ 12,8 V mesmo com rede (item 50). Decidir se com rede presente religa sempre.
- Aceite: decisão registrada; firmware e testes ajustados se mudar.
- Dependências: nenhuma.
- Status: todo.

### US-23 Decidir o deep sleep depois do corte
- Descrição: o modo atual só desliga o Wi-Fi (item 55). Se for preciso consumo menor, desenhar retenção do corte sem PWM (trava) e trocar o divisor do IO1 ou acordar por timer.
- Aceite: decisão registrada; se houver mudança, consumo medido depois do corte.
- Dependências: US-18 (medir o consumo atual com Wi-Fi desligado).
- Status: todo.

## Sprint 5: integração com o sistema

### US-24 Aplicar e unificar a migration
- Descrição: rodar a migration primeiro num banco de teste e unificar `iot_devices` e `iot_comandos` com as dos outros projetos de `iot/` (itens 41 e 42); definir retenção de `nobreak_leituras` (44).
- Aceite: migration aplicada em teste, sem conflito de colunas.
- Dependências: fase 1 do banco (`mv_is_admin()`).
- Status: todo.

### US-25 Agente local e rota de ingestão
- Descrição: agente que assina o MQTT e a rota `POST /api/iot/leituras` que chama `mv_nobreak_registrar` (esboço em `contrato-mqtt.md`).
- Aceite: leitura publicada pela placa aparece no banco; queda abre e fecha registro.
- Dependências: US-24, US-18.
- Status: todo.

### US-26 Credenciais e gravação da placa
- Descrição: preencher `firmware/include/credenciais.h` (rede IoT, usuário e senha MQTT) e gravar (item 39).
- Aceite: placa online no broker.
- Dependências: US-18.
- Status: todo.

### US-27 Ambiente de testes e levantamento de equipamentos
- Descrição: gcc no PATH para `pio test -e native` (item 34). Levantar quantidade, modelo, alimentação e proximidade dos APs e câmeras externos, e a exposição ao sol (perguntas de `requisitos.md`); decide a rev. B (saída PoE 24 V, saída de 9 V).
- Aceite: `pio test -e native` roda na máquina de desenvolvimento; lista de equipamentos registrada em `requisitos.md`.
- Dependências: nenhuma.
- Status: todo.

## Sprint 6: apoio sem bancada (feito sem o usuário)

### US-28 Testes de borda da lógica
- Descrição: 19 testes novos: percentual por tensão, fronteiras de corte e religamento, histerese de temperatura, NTC, virada do `millis`, início e fim do teste de autonomia, limites de alerta.
- Aceite: 54 de 54 testes (MSVC), sem avisos.
- Dependências: US-05.
- Status: done. `c1c451f`

### US-29 Calibração por arquivo JSON
- Descrição: `include/calibracao.json` vira `include/calibracao.h` por `scripts/gerar_calibracao.py`, que recusa valores fora da faixa segura; `nobreak_calibracao.h` guarda os padrões e `static_assert` repete as regras. Sem o arquivo, nada muda.
- Aceite: 12 testes do gerador; `pio run` compila com e sem o arquivo; valor inseguro não compila.
- Dependências: US-05.
- Status: done. `4dc83ab`

### US-30 Validador de telemetria
- Descrição: `scripts/validar_telemetria.py` confere uma mensagem (ou lista) contra o contrato MQTT, com avisos de coerência entre campos.
- Aceite: exemplo do contrato passa; 15 testes de casos inválidos.
- Dependências: US-06.
- Status: done. `015d387`

### US-31 Validador do BACKLOG
- Descrição: `scripts/validar_backlog.py` confere campos, status, SHA no git, dependências e ciclos.
- Aceite: este BACKLOG passa sem erro.
- Dependências: nenhuma.
- Status: done. `d1d35b2`

### US-32 Guia de instalação e troubleshooting
- Descrição: `guia-instalacao.md` e `troubleshooting-faq.md`. Rascunho, a validar na bancada.
- Aceite: documentos coerentes com o firmware e o contrato MQTT.
- Dependências: US-05.
- Status: done. `130bc55`

### US-33 Cenários de regressão encadeados da lógica de segurança
- Descrição: 4 testes que juntam detector de rede, chave de saída, contador e modo economia: queda longa corta uma vez e entra em economia; rede volta com bateria baixa não religa; rede ausente sob corte nunca religa; falha do medidor no teste de autonomia devolve a carga ao buck.
- Aceite: 58 de 58 testes (MSVC), sem avisos.
- Dependências: US-28.
- Status: done. `683113a`

### US-34 Histórico de 24 h na página local
- Descrição: anel `HistoricoCircular` em `lib/NobreakLogica` (1 440 pontos de 4 bytes, 1 por minuto, só em RAM), rota `/api/historico` em listas paralelas e página com gráficos de carga e tensão, com faixas cinza nos minutos sem rede.
- Aceite: 61 de 61 testes (MSVC), sem avisos; `pio run` sem avisos (RAM 13,8 %). Gráfico não conferido num navegador com a placa.
- Dependências: US-05.
- Status: done. `a3e36e7`

### US-35 Telemetria completa no MQTT
- Descrição: telemetria ganha `bateria_w`, `capacidade_nominal_wh`, `reserva_wh`, `uptime_s`, `rssi_dbm` e `heap_livre_b`; contrato e validador atualizados (campos opcionais, 3 testes novos); buffer do MQTT da `MoronaIoT` de 1 KB para 2 KB, porque a mensagem de `teste_fim` já chegava perto de 1 KB.
- Aceite: 28 testes dos scripts passam; `pio run` sem avisos.
- Dependências: US-06.
- Status: done. `b2452f9`

### US-36 Procedimento de troca da bateria
- Descrição: `procedimento-troca-bateria.md`, com segurança, troca, zerar a memória do contador (hoje por `pio run -t erase`) e conferências. Rascunho, a validar na bancada.
- Aceite: passos coerentes com `projeto-placa.md` e o firmware.
- Dependências: US-32.
- Status: done. `b969942`

### US-37 FAQ da página, da telemetria e da troca de bateria
- Descrição: seis perguntas novas em `troubleshooting-faq.md`.
- Aceite: coerentes com o contrato MQTT.
- Dependências: US-34, US-35, US-36.
- Status: done. `8ae8e1e`

### US-38 Comando MQTT para zerar o contador de carga
- Descrição: `zerar_contador` apaga energia, `calibrado` e `capacidade_medida` da NVS e do RTC sem regravar o firmware, para usar na troca da bateria. Hoje só `pio run -t erase`.
- Aceite: teste da lógica; comando no contrato; procedimento de troca atualizado.
- Dependências: US-36.
- Status: done. `84695ef`

### US-39 Buffer MQTT da lib comum conferido nas outras placas
- Descrição: `scripts/test_buffer_mqtt.py` lê o `setBufferSize` da `MoronaIoT` e confere que a pior telemetria do nobreak (todos os campos, 7 alertas, 8 eventos, teste ativo com resultado, números mais longos) usa no máximo 75 % do buffer: 1 122 bytes publicados, contra 1 536 de limite em 2 048. Em 1 KB a mesma mensagem já não tinha folga. Também conferido: `pio run` de energia e de agua-consumo compilados contra a lib de 2 KB.
- Aceite: 7 testes passam; `pio run` de energia (duas cópias) e de agua-consumo (duas cópias) com sucesso.
- Dependências: US-35.
- Status: done. `3db8ed5`
