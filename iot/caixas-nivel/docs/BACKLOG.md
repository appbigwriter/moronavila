# Backlog: controlador de bombas e nível das caixas (rev. A)

Base: [PRD.md](PRD.md) e [pendencias.md](pendencias.md) (a numeração entre parênteses é a de lá). Status: `todo`, `doing`, `done`, `blocked`. Nas stories concluídas, o commit está em `SHA`.

## S-1 Projeto e circuito

### US-01 Circuito em SKiDL
- Descrição: fonte, buck, ESP32-S3, 24 entradas protegidas (2 MCP23017), ADS1115 com 2 laços 4-20 mA, SP3485, ULN2003A e 6 relés, com relés soltos no boot.
- Aceite: ERC do SKiDL sem erro nem aviso; footprints conferidos na biblioteca do KiCad 10 (174 componentes, 112 redes).
- Dependências: nenhuma.
- Status: done. `ac0ba71`

### US-02 Esquemático KiCad e ERC
- Descrição: esquemático gerado por `gerar_esquematico.py` a partir da netlist (o gerador do SKiDL falha), com rótulos, NC e PWR_FLAG.
- Aceite: `kicad-cli sch erc` com 0 violações; netlist exportada igual à do SKiDL.
- Dependências: US-01.
- Status: done. `588d95e`

## S-2 PCB e fabricação

### US-03 PCB posicionada e roteada com isolação da rede
- Descrição: 170 x 120 mm, faixa da rede separada por recortes e regra de 6 mm, trilhas dos relés por script e o resto pelo Freerouting.
- Aceite: DRC com 0 erros e 0 não roteadas; nenhuma trilha da rede entra na lógica.
- Dependências: US-01.
- Status: done. `7377625`

### US-04 Gerber, furação, BOM e CPL
- Descrição: pacote em `fabricacao/rev-a/` (BOM de 56 linhas, CPL de 170 peças), serigrafia "REV A - REVISAR ANTES DE FABRICAR".
- Aceite: gerado depois do DRC sem erro; LCSC em branco.
- Dependências: US-03.
- Status: done. `940636c`

### US-05 Pendências de isolação do relé, DRC e footprint do S2
- Descrição: registrar isolação bobina-contato do G5LE-1, o que o `isolacao.rpt` não prova e a conferência do footprint do ESP32-S2/S3 (itens 32 a 34).
- Aceite: itens em `pendencias.md`.
- Dependências: US-03.
- Status: done. `ce3e5e0`

### US-06 Decidir o tamanho da placa e a caixa (1)
- Descrição: aceitar 170 x 120 mm com bornes de 2,54 mm ou ir para uns 180 x 130 mm com 3,5 mm; conferir a caixa IP65.
- Aceite: decisão registrada; contorno final.
- Dependências: nenhuma.
- Status: todo.

### US-07 Revisão visual da PCB e do roteamento
- Descrição: trilhas longas de entrada, retorno de GND do buck, corrente das bobinas, orientação dos bornes, isolação junto ao COM dos relés, footprint do ESP32-S3 (itens 8 a 11, 34).
- Aceite: lista conferida pelo usuário; ajustes feitos e DRC arquivado (item 33).
- Dependências: US-06.
- Status: todo.

### US-08 Isolação bobina-contato do relé
- Descrição: conferir no datasheet se o G5LE-1 tem isolação reforçada; se não, trocar por relé tipo G2RL e refazer footprint e distâncias (item 32).
- Aceite: relé aprovado para rede de 127/220 V.
- Dependências: nenhuma.
- Status: todo.

### US-09 Componentes, LCSC e fabricação
- Descrição: códigos LCSC e rotações no CPL, indutor do buck, laço 4-20 mA, tensão mínima do transdutor, mínimo de trilha de 0,127 mm, resistor de 1 kΩ (itens 14 a 18, 20, 31).
- Aceite: BOM com código em todas as linhas; pedido aceito na pré-visualização do fabricante.
- Dependências: US-07, US-08.
- Status: todo.

## S-3 Firmware

### US-10 Firmware com lógica pura testada
- Descrição: um firmware para as duas montagens, com lógica das bombas em `lib/logica`, controle a cada 100 ms com watchdog, rede não bloqueante, página local, ESP-NOW e Modbus do PZEM-016.
- Aceite: `pio run` sem avisos; 44 de 44 testes (MSVC).
- Dependências: US-01.
- Status: done. `65887c6`

### US-11 B3 parada herda a proteção de B1 e B2 (segurança)
- Descrição: a B3, quando assume a função de B1 ou B2, usa as proteções da bomba substituída (origem baixa, boia mínima, sensor inválido).
- Aceite: teste unitário da troca para a B3 com origem baixa.
- Dependências: US-10.
- Status: done. `6af1ed6`

### US-12 Travar a bomba depois de duas paradas seguidas por tempo máximo (segurança)
- Descrição: duas paradas seguidas por tempo máximo indicam sensor de cheia travado; a bomba fica em falha (`tempo_maximo_repetido`) até `reset_falha`.
- Aceite: teste unitário; alerta `falha_bomba`.
- Dependências: US-10.
- Status: done. `cadd510`

### US-13 ESP-NOW com HMAC-SHA256 (segurança)
- Descrição: mensagem com HMAC-SHA256 truncado em 8 bytes, contador de boot e sequência, para autenticar o remetente e descartar repetição.
- Aceite: SHA-256 testado com vetores do FIPS e da RFC 4231; mensagem repetida é descartada.
- Dependências: US-10.
- Status: done. `dd6d294`

### US-14 Ambiente para os testes nativos
- Descrição: instalar gcc (MSYS2) e rodar `pio test -e native` (item 22).
- Aceite: 44 testes passam pelo PlatformIO.
- Dependências: US-10.
- Status: todo.

### US-15 Ajustes do firmware antes de instalar
- Descrição: trocar a senha do primeiro uso (26), fila de eventos em flash (24), biblioteca comum (23), tempo máximo da B2 (6).
- Aceite: decisões registradas e aplicadas.
- Dependências: US-10.
- Status: todo.

## S-4 Integração e migração

### US-16 Migration e contrato MQTT
- Descrição: reservatórios (8 caixas, R, A e B), unidades atendidas, leituras, bombas e eventos, com RLS; `contrato-mqtt.md`.
- Aceite: SQL escrito; não altera tabela existente; contrato com tópicos, alertas, eventos e comandos.
- Dependências: US-10.
- Status: done (não aplicada em banco). `aebc04b`

### US-17 Relatório da rev. A
- Descrição: situação por etapa, o que não funcionou e o que precisa do usuário.
- Aceite: relatório e `pendencias.md` coerentes.
- Dependências: US-16.
- Status: done. `3ab8b7b`

### US-18 Aplicar a migration e levantar unidades por caixa
- Descrição: revisar, aplicar em banco de teste e depois no Supabase; preencher `iot_reservatorio_unidades` (itens 28 e 29).
- Aceite: migration aplicada sem conflito; caixas ligadas às unidades.
- Dependências: fase 1 do banco (`mv_is_admin()`).
- Status: todo.

### US-19 Agente local e rota de ingestão
- Descrição: assinar o MQTT, gravar telemetria, eventos e alertas, e consultar `GET /api/iot/comandos` (item 30).
- Aceite: leitura publicada aparece em `iot_nivel_leituras`; comando manual chega à placa.
- Dependências: US-18.
- Status: todo.

### US-20 Painel, alertas e botões manuais
- Descrição: telas do administrador (faixas, cisternas, bombas, histórico, eventos, comando manual) e alertas derivados (falta d'água, B4 ligando demais).
- Aceite: administrador vê o estado e comanda as bombas pelo aplicativo.
- Dependências: US-19.
- Status: todo.

## S-5 Pendências e bancada

### US-21 Decisões de operação das bombas
- Descrição: B1 e B2 juntas (2), hidráulica e troca para a B3 (3), manual da B1 sem notícia (4), relé de bloqueio (5).
- Aceite: decisões registradas e configuração ajustada na página.
- Dependências: levantamento no local.
- Status: todo.

### US-22 Levantamento no local
- Descrição: qual caixa vira a R, circuito do 3º andar, tensão das bobinas, ligação de B2 e B3, profundidade das cisternas, torneira de boia, espessura das caixas.
- Aceite: respostas das 9 perguntas de `requisitos.md` registradas.
- Dependências: nenhuma.
- Status: todo.

### US-23 Teste do XKC-Y25 e do alcance do ESP-NOW
- Descrição: sensor numa caixa real (parede de 5 a 10 mm) e dois ESP32 de desenvolvimento entre o 3º andar e as bombas; canal fixo do AP e `chave_par` (itens 25 e 27).
- Aceite: sensor lê através da parede; elo estável no local.
- Dependências: US-22.
- Status: todo.

### US-24 Medir as correntes das bombas
- Descrição: corrente normal de cada motor e configuração de `i_seca` (cerca de 70 %) e `i_max` (cerca de 130 %); conferir os registradores do PZEM-016 e gravar o endereço de cada um (item 7, 21).
- Aceite: faixas configuradas; falha simulada detectada.
- Dependências: US-09 (placa montada), US-22.
- Status: todo.

### US-25 Bancada da placa montada e transição pela boia
- Descrição: primeira placa, relés soltos no boot, intertravamento por boia, uma semana em paralelo com a boia atual antes de retirar o fio.
- Aceite: sem falha por semanas; fio longo retirado.
- Dependências: US-09, US-21, US-23.
- Status: todo.

### US-26 Revisão independente
- Descrição: revisão separada do esquemático, da placa e da lógica das bombas (o relatório registra que não houve).
- Aceite: relatório de revisão sem itens críticos abertos.
- Dependências: US-07.
- Status: todo.

## S-6 Apoio sem bancada (feito sem o usuário)

### US-27 Testes de borda da lógica
- Descrição: 11 testes novos: virada do `millis`, limiares de B2, notícia no limite de 10 min, 4-20 mA nos extremos, 8 combinações da R, reset de falha, escalonamento sem exclusivas, comando manual de 0 e de 600 min.
- Aceite: 64 de 64 testes (MSVC), sem avisos.
- Dependências: US-10.
- Status: done. `b026105`

### US-28 Simulador da lógica das bombas
- Descrição: `firmware/simulador/` (linha de comando, usa a mesma `lib/logica`), cinco cenários e `simulador_msvc.bat`, para teste manual no PC.
- Aceite: os cinco cenários rodam e mostram as partidas, paradas e alertas esperados.
- Dependências: US-10.
- Status: done. `d1502eb`

### US-29 Validador do BACKLOG
- Descrição: `scripts/validar_backlog.py` confere campos, status, SHA no git, dependências e ciclos; 10 testes em `scripts/test_validar_backlog.py`.
- Aceite: este BACKLOG passa sem erro.
- Dependências: nenhuma.
- Status: done. `16690dc`

### US-30 Guia de instalação e troubleshooting
- Descrição: `guia-instalacao.md` e `troubleshooting-faq.md`, com alertas, falhas e perguntas comuns. Rascunho, a validar na bancada.
- Aceite: documentos coerentes com o firmware e o contrato MQTT.
- Dependências: US-10.
- Status: done. `7f16c7b`

### US-31 Testes de borda do HMAC e do anti-repetição do ESP-NOW
- Descrição: 8 testes novos: qualquer byte alterado invalida a mensagem, mensagem da placa de baixo assinada, chave vazia, longa e quase igual, assinaturas distintas por mensagem, `boot` e `seq` em 0, buracos na sequência, limite do contador de 32 bits e fluxo conferir-depois-aceitar.
- Aceite: 72 de 72 testes (MSVC), sem avisos.
- Dependências: US-13.
- Status: done. `747548a`

### US-32 Relatório HTML da simulação
- Descrição: `scripts/relatorio_simulacao.py` roda os cenários do simulador (US-28) e gera uma página HTML com roteiro, saída colorida, partidas, paradas, falhas e alertas por cenário; 5 testes em `scripts/test_relatorio_simulacao.py`.
- Aceite: com o simulador compilado, os 5 cenários saem no relatório, todos sem erro.
- Dependências: US-28.
- Status: done. `c85388b`

### US-33 Guia dos bornes com desenhos
- Descrição: `guia-bornes.md` com a ordem das vias de J1 a J16, ligação de sensor XKC-Y25, boia, 4-20 mA, RS485 e relés, e o que cada placa usa. A posição física dos bornes só se confirma com a placa fabricada.
- Aceite: numeração e funções batem com `hardware/controlador_bombas.py`.
- Dependências: US-01.
- Status: done. `77eaa83`

### US-34 Procedimento de troca de placa
- Descrição: `procedimento-troca-placa.md`: o que anotar, retirar, configurar na placa nova (inclui reiniciar a outra placa por causa do contador de boot do ESP-NOW) e conferir depois. Rascunho, a validar na bancada.
- Aceite: passos coerentes com o firmware (`protocolos.h`, `rede.cpp`) e o guia de instalação.
- Dependências: US-30.
- Status: done. `1d8f54b`

### US-35 Validador do config.json do controlador
- Descrição: `scripts/validar_config.py` confere o JSON da placa (ou o texto `chave=valor` da página) antes de gravar: canal, porta, `par_mac`, `chave_par`, senhas padrão, correntes em ordem, tempo máximo, endereços Modbus, reserva e mapa contra o papel. 32 testes em `scripts/test_validar_config.py`, com um que cruza as chaves com `config.cpp`.
- Aceite: config completa de cima e de baixo passa; cada regra tem teste de recusa.
- Dependências: US-10.
- Status: done. `a448208`

### US-36 Cenários extremos da lógica e duas correções
- Descrição: 13 testes novos (reserva da B3, fronteiras da B1, entradas inválidas no boot, 4-20 mA com NaN e infinito, B4 com oito caixas baixas e no limite da sobrecorrente). Eles acharam dois defeitos, corrigidos: a B3 em reserva continuava ligada em automático depois que a B1 era consertada, até o tempo máximo, e prendia a B1 pelo intertravamento; e `nivelDeTensao` aceitava NaN como leitura válida.
- Aceite: 85 de 85 testes (MSVC), sem avisos.
- Dependências: US-27.
- Status: done. `42d6f97`

### US-37 Relatório HTML com cenários complexos e expectativas
- Descrição: cinco cenários novos (B2 com a cisterna A no mínimo, B1 e B2 juntas, B1 e B2 em falha com a B3 cobrindo só uma, B1 sem vazão até travar, perda da placa de cima com comando manual). O roteiro aceita `# espera:` e `# nao-espera:`; o relatório confere, mostra tabela-resumo e duração simulada.
- Aceite: 10 de 10 cenários sem erro e com expectativas cumpridas; 8 testes do gerador.
- Dependências: US-32.
- Status: done. `2a05102`
