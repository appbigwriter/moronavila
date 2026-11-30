# Roteiro para execução autônoma (Claude)

Este arquivo diz o que o Claude pode fazer sozinho em cada projeto de `iot/` sem o usuário presente, em que ordem e onde parar. Cada projeto só entra aqui depois que `docs/requisitos.md` e `docs/projeto-placa.md` estiverem escritos e revisados com o usuário.

## Regras gerais

- **Antes de qualquer etapa, ler `CONSOLIDACAO-REDE-SISTEMA.md`.** Ele junta estes projetos com o projeto da rede e o PRD do sistema, e lista as decisões pendentes que bloqueiam etapas.
- Dispositivos na VLAN 40, falando com o broker MQTT do servidor local de segurança; nunca direto com a VPS.

- Trabalhar numa branch `iot/<projeto>-rev-a`, um commit por etapa concluída. Não fazer push, não juntar na main.
- Não aplicar migrations no Supabase. Só escrever o arquivo em `supabase/migrations/` para revisão.
- Não comprar, não pedir orçamento, não enviar arquivos para fabricantes.
- Toda escolha que não estiver em `projeto-placa.md` vira item em `docs/pendencias.md`, com a opção adotada e o motivo. Não travar por causa disso, exceto nos pontos de parada abaixo.
- Ferramentas: SKiDL (circuito em Python), `kicad-cli` (ERC, DRC, Gerber, BOM), kinet2pcb (netlist → PCB), Freerouting (autorroteamento), PlatformIO (firmware).
- Verificação obrigatória ao fim de cada etapa: ERC/DRC sem erros, firmware compilando, e um revisor separado (agente `verifier` ou `code-reviewer`) conferindo o resultado contra a especificação.

## Etapas por projeto

| # | Etapa | Resultado | Para se |
|---|---|---|---|
| 1 | Circuito em SKiDL a partir de `projeto-placa.md` | `hardware/<projeto>.py`, netlist `.net` | um símbolo/footprint não existir e não houver substituto equivalente |
| 2 | Esquemático KiCad | `.kicad_sch` gerado + `kicad-cli sch erc` sem erros | ERC com erro que muda o circuito |
| 3 | PCB: contorno, posicionamento por script, zonas, autorroteamento | `.kicad_pcb` + `kicad-cli pcb drc` sem erros | DRC com erro em área de alta tensão/isolação |
| 4 | Arquivos de fabricação | `hardware/fabricacao/rev-a/` com Gerber, furação, BOM e posicionamento no formato JLCPCB | — |
| 5 | Firmware | drivers dos periféricos, lógica do dispositivo, testes `native` da lógica pura, `pio run` sem avisos | biblioteca necessária não compilar para o alvo |
| 6 | Integração | migration SQL (não aplicada), contrato MQTT documentado, esboço do serviço de ingestão | mudança em tabela que já existe no sistema |
| 7 | Relatório | `docs/relatorio-rev-a.md`: o que foi feito, pendências, o que precisa de bancada | — |

O que fica sempre para o usuário: revisão visual da PCB, pedido de fabricação, montagem, medições com multímetro/osciloscópio e teste no local.

## Fila de projetos

| Projeto | Requisitos | Projeto da placa | Liberado para execução |
|---|---|---|---|
| acesso-facial | refeito: câmeras IP PoE no corredor | não há placa | sim, só integração (agente e configuração do gravador); depende do servidor local |
| energia | pronto (30/11/2026) | pronto (30/11/2026) | sim, após revisão do usuário |
| agua-consumo | pronto (30/11/2026) | pronto (30/11/2026) | sim, após revisão do usuário |
| caixas-nivel | pronto (30/11/2026) | pronto, 2 placas (30/11/2026) | sim, após revisão do usuário |
| irrigacao | adiado: jardim em reforma, retomar depois do novo plano do jardim | — | não |
| nobreak-ap | pronto (30/11/2026) | pronto, saída 12 V (30/11/2026) | sim, após revisão do usuário |

### acesso-facial: tarefas específicas

- Não há placa nem firmware: as pastas `hardware/` e `firmware/` do projeto não são usadas.
- Agente local: buscar pessoas e fotos (`GET /api/seguranca/pessoas.json`, `/fotos/:id`), manter a biblioteca de rostos do gravador, juntar as detecções das 4 câmeras do corredor (confirmação por 2 câmeras em 60 s, sentido pela ordem) e enviar `POST /api/seguranca/eventos`. Testes `pytest` da regra de confirmação e de sentido com eventos simulados.
- Configuração de exemplo do Frigate para as 4 câmeras, em `acesso-facial/servidor/`.
- Migration: `access_events` do PRD com `confianca`, `camera` e `confirmado`.
- Depende do servidor local de segurança (etapa 5 da rede); até lá, só código e testes.

### energia e agua-consumo: tarefas específicas

- Placas modulares de 1 a 8 canais (`docs/projeto-placa.md` de cada uma). Gerar uma placa só por serviço; a quantidade montada depende do local, que ainda não está decidido.
- Etapa 5 (firmware): configuração Wi-Fi por AP no primeiro uso, página local com senha e `/api/leituras`, envio do total acumulado a cada 5 min por MQTT (1883, usuário e senha por placa, sem TLS dentro da VLAN 40), fila de 7 dias em LittleFS. Energia: leitura Modbus dos PZEM-016. Água: contagem de pulsos com debounce, sono leve na bateria.
- Etapa 6 (integração): migration com `iot_meter_points`, `iot_readings`, `utility_tariffs`, `utility_closings` e os tipos `energia`, `agua`, `rateio_areas` e `limpeza` (por pessoa) em `invoice_items` (tabelas do PRD; se `invoices` ainda não existir, a migration depende da fase 2 do PRD). As placas ficam em `iot_devices` (metadados); registro em `devices` só se a lista branca passar a cobrir a VLAN 40. O principal vem de `residents.unit_role`; rotina de fechamento à meia-noite do último dia do mês (com estimativa quando faltar leitura) e rateio das áreas compartilhadas por quarto ocupado. Regras em `_comum/medicao-por-unidade.md`.
- Tela do residente (consumo do mês, gráfico diário, faturas) e do administrador (cadastro da tarifa vigente, fechamentos do mês, revisão dos itens antes da fatura): só esboço de componentes React, sem ligar a rotas do sistema, para revisão do usuário.

### caixas-nivel: tarefas específicas

- Uma placa só, o controlador de bombas (`docs/projeto-placa.md`): ESP32-S3-MINI-1U, 24 entradas digitais (MCP23017 ×2) para os sensores sem contato XKC-Y25, 2 entradas 4–20 mA, RS485 para PZEM-016, 6 relés. Gerar em `hardware/`. É montada duas vezes: em cima (B4 e 19 sensores das caixas) e embaixo (B1, B2, B3 e cisternas). As duas falam por ESP-NOW; nenhum fio entre os andares.
- Regra de segurança que não pode ser quebrada no esquemático nem no firmware: com a placa desligada ou reiniciando, todos os relés soltos. B1 só liga sozinha com notícia recente da placa de cima.
- Firmware: lógica de B4 (cima) e de B1, B2, B3 (baixo) dos requisitos, com testes `native` de cada condição de liga/desliga, da coerência dos pares de sensores e da perda de comunicação entre as placas.
- Integração: migration com `iot_reservatorios` (com `unidades atendidas`), `iot_nivel_leituras` (faixa nas caixas, nível nas cisternas), `iot_bombas` (B1–B4), `iot_bomba_eventos`.

### nobreak-ap: tarefas específicas

- Placa de saída 12 V com pacote 4S LiFePO4 (`docs/projeto-placa.md`). Saída PoE 24 V fica para a rev. B; não fazer agora.
- Regra que não pode ser quebrada: com o ESP32 travado, a saída continua ligada (o BMS protege a bateria).
- Carregador U3: se não houver símbolo do BQ24650 nem do CN3722, criar o do CN3722 em `_comum/kicad-lib/` a partir do datasheet e registrar em `pendencias.md`.
- Firmware: contador de carga com o INA226, estimativa de autonomia, corte a 11,6 V, teste de autonomia sob demanda.
