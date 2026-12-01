# PRD: controlador de bombas e nível das caixas d'água (rev. A)

Status: rev. A projetada, com placa roteada, firmware e migration prontos; nada fabricado, aplicado no banco ou testado em bancada (01/12/2026). Este documento reúne o que já está em [requisitos.md](requisitos.md), [projeto-placa.md](projeto-placa.md), [relatorio-rev-a.md](relatorio-rev-a.md), [contrato-mqtt.md](contrato-mqtt.md) e [pendencias.md](pendencias.md). Quando houver divergência, vale o documento de origem (o relatório e as pendências registram os desvios do `projeto-placa.md`, como o tamanho de 170 x 120 mm). A posição do projeto na rede e no sistema está em `iot/CONSOLIDACAO-REDE-SISTEMA.md` (na `main`), que não é repetida aqui.

## 1. Contexto

A casa tem duas cisternas (A, 30.000 L, e B, 10.000 L) e nove caixas de 1.000 L no 3º andar: oito caixas de serviço e a caixa R, reserva estratégica que recebe água só das cisternas. Quatro bombas: B1 (recalque, 1 CV, cisterna B para a caixa R), B2 (transferência, 1 CV, cisterna A para a B), B3 (reserva, 1 CV) e B4 (distribuição, 1/2 CV, caixa R para as caixas de serviço, nova).

Hoje só existe uma boia elétrica na caixa mais alta, ligada direto ao contator da B1 por um fio longo exposto ao sol que resseca. As outras caixas não são observadas.

## 2. Objetivo

Mostrar a faixa de cada caixa (baixa, normal, cheia) e o nível das cisternas, comandar as quatro bombas com proteção, avisar o administrador de caixas baixas, falta d'água e falha de bomba, e eliminar o fio longo entre o 3º andar e as bombas de baixo.

## 3. Escopo e não-escopo

Dentro do escopo da rev. A:
- uma placa só (170 x 120 mm, 2 camadas, ESP32-S3-MINI-1U), fabricada duas vezes e montada como "cima" (B4, 19 sensores) e "baixo" (B1, B2, B3 e 2 cisternas);
- 24 entradas digitais protegidas (XKC-Y25, boias, pressostato), 2 laços 4-20 mA, 6 relés para as bobinas dos contatores, RS485 para os PZEM-016;
- lógica das bombas nas próprias placas, com ESP-NOW entre elas (só a faixa da caixa R desce), Wi-Fi + MQTT para o sistema, página local;
- migration de reservatórios, níveis, bombas e eventos, e contrato MQTT.

Fora do escopo:
- nível contínuo nas caixas de serviço (o consumo por unidade vem dos hidrômetros de `agua-consumo/`);
- proteção do motor (disjuntor motor ou relé térmico): fica no quadro;
- watchdog de hardware para os relés (avaliar na rev. B);
- agente local, rota de ingestão, telas React e fila de eventos em flash;
- decisões de hidráulica (como a B3 se liga às linhas).

## 4. Decisões

- Sensor sem contato XKC-Y25 colado por fora (2 por caixa de serviço, a 30 % e 90 %; 3 na caixa R, a 15 %, 60 % e 95 %), 19 no total. Transdutor 4-20 mA nas cisternas.
- Duas placas iguais, com o papel (`cima` ou `baixo`) e o mapa de entradas na NVS.
- Relés soltos no boot, com pull-down de 10 k nas entradas do ULN2003A; reinício do chip solta os relés.
- Intertravamento por hardware (boia mínima do reservatório de origem em série com a bobina do contator), independente do firmware.
- Rede: VLAN 40, sem internet; a lógica das bombas não depende do MQTT.
- B1 só liga sozinha com notícia recente da placa de cima (até 10 min); o relé de bloqueio não é acionado por falta de notícia, para a boia antiga continuar valendo na transição.
- B1 e B2 nunca ligadas juntas (`exclusivas = sim`), com intervalo mínimo de 5 min entre partidas da mesma bomba, inclusive depois de reiniciar.
- Troca para a B3 desligada por padrão (`reserva = nenhuma`); só avisa.
- Faixas de corrente "seco" e "sobrecorrente" desligadas até medir cada motor; só "não partiu" (0,3 A) vem ligada.
- Bornes de 2,54 mm e placa de 170 x 120 mm (a de 120 x 80 não comportava as 24 entradas).
- Isolação da rede: faixa separada por recortes e regra de 6 mm no DRC; 3 mm dentro do pátio de cada relé.
- Laço 4-20 mA com 300 Ω em série e grampo BAT54S, para curto no transdutor.
- Correções de segurança no firmware: B3 parada herda a proteção de B1 e B2; bomba travada em falha depois de duas paradas seguidas por tempo máximo; ESP-NOW com HMAC-SHA256, contador de boot e anti-repetição.

## 5. Modelo

### 5.1 Hardware
Rede 127/220 V -> fusível -> varistor -> IRM-10-24 (24 V) -> buck AP63203 (3,3 V) -> ESP32-S3. Dois MCP23017 (24 entradas, GPA0-6 e GPB0-6), ADS1115 (2 laços 4-20 mA, shunt de 150 Ω), ULN2003A e seis relés G5LE-1 (K1/K3/K5 liga, K2/K4/K6 bloqueia), SP3485 para PZEM-016, USB-C só para gravar. Pinagem e distribuição das entradas em `projeto-placa.md`. Arquivos em `hardware/`: `controlador_bombas.py` (SKiDL; 174 componentes, 112 redes), `.net`, `.kicad_sch` (por rótulos), `.kicad_pcb` roteada, `controlador_bombas.kicad_dru`, `fabricacao/rev-a/` (Gerber, furação, BOM de 56 linhas, CPL de 170 peças).

### 5.2 Firmware
`firmware/` (PlatformIO, ESP32-S3, Arduino). Lógica pura em `lib/logica`: filtro de 5 s por entrada, faixa e coerência dos sensores, regras de B4 (cima) e B1, B2, B3 (baixo), tempo máximo, intervalo mínimo, conferência pela corrente, troca para a B3, perda de notícia da placa de cima, Modbus do PZEM-016, mensagem ESP-NOW assinada. Controle em tarefa própria a cada 100 ms com watchdog de 8 s; rede em tarefa separada e não bloqueante; página local com senha; AP próprio no primeiro uso. 44 testes, compilados com MSVC (`firmware/testes_msvc.bat`).

### 5.3 MQTT
Tópicos `moronavila/caixas-nivel/<id>/estado` (retain), `/telemetria` (60 s e a cada mudança), `/evento`, `/cmd` e `/cmd/resposta`. Comandos: `bomba` (liga, desliga, auto), `reset_falha`, `publicar`, `reiniciar`, `config`. Alertas e eventos em `contrato-mqtt.md`.

### 5.4 Migração (banco)
`supabase/migrations/20261201_iot_caixas-nivel.sql`: `iot_reservatorios` (8 caixas, R, cisternas A e B já cadastradas), `iot_reservatorio_unidades`, `iot_nivel_leituras`, `iot_bombas` (B1 a B4) e `iot_bomba_eventos`. RLS: administrador tudo, morador lê níveis e bombas, só o servidor grava. Não altera tabelas existentes. Escrita, não aplicada.

### 5.5 Integrações
Agente local assina o MQTT, grava no sistema e consulta `GET /api/iot/comandos` a cada cerca de 30 s (contrato; agente não escrito). Hidrômetros de `agua-consumo/` e vazamento pela frequência da B4.

## 6. Critérios de aceite

1. Nenhuma bomba roda com o reservatório de origem vazio, contra linha fechada ou por tempo demais, mesmo com o firmware travado (boia em série, pull-down, watchdog).
2. Com a placa desligada ou reiniciando, todos os relés ficam soltos; a bomba só anda pela boia antiga, como hoje.
3. B4 liga e desliga conforme as faixas das caixas de serviço e da R; B1 e B2 conforme a caixa R e as cisternas; a ordem de proteção é a de `requisitos.md`.
4. Bomba que não partiu, rodando a seco ou em sobrecorrente é desligada e marcada como falha (depois de configurar as faixas por motor).
5. Sensor incoerente (cheia ligada com precisa-de-água desligada) marca o par como defeituoso e avisa.
6. Elo ESP-NOW entre o 3º andar e as bombas funciona no local; sem notícia por 10 min, a B1 não liga sozinha e o administrador é avisado.
7. DRC sem erro (hoje: 0 erros, 0 não roteadas, 195 avisos de serigrafia); ERC sem violações; `pio run` sem avisos; 44 de 44 testes.
8. Alertas de caixa baixa, R baixa, cisterna baixa, falha de bomba, troca para a reserva e sensor sem comunicação chegam ao sistema.

## 7. Dependências

- Levantamento no local: qual das 9 caixas vira a R, circuito elétrico no 3º andar, tensão das bobinas dos contatores, como B2 e B3 são ligadas hoje, hidráulica da B3, profundidade das cisternas, torneira de boia nas caixas, quais caixas abastecem quais unidades, espessura da parede das caixas.
- Caixa IP65 que comporte 170 x 120 mm.
- Rede IoT (VLAN 40) e broker; Wi-Fi e tomada perto das bombas de baixo; AP com canal fixo para o ESP-NOW.
- Fase 1 do banco (`mv_is_admin()`); `rooms` para o vínculo de unidades.
- Projeto `agua-consumo/` (hidrômetros) e `energia/` (medição das bombas pelo PZEM, nesta placa).
- Eletricista para o quadro das bombas.

## 8. Pendências abertas

Resumo; o texto completo e a numeração estão em `pendencias.md`.
- Decisões: tamanho da placa (1), B1 e B2 juntas (2), troca para a B3 (3), manual da B1 sem notícia (4), relé de bloqueio (5), tempo máximo da B2 (6), faixas de corrente (7).
- Revisão visual da PCB e do roteamento automático (8), orientação dos bornes (9), isolação junto ao COM dos relés (10), footprint do ESP32-S3 (11, 34), isolação bobina-contato do G5LE-1 (32), `isolacao.rpt` não prova isolação (33).
- Componentes: indutor do buck, laço 4-20 mA, RS485, USB-C, resistor de 1 kΩ, LCSC e rotações (14 a 18, 20), registradores do PZEM (21), mínimo de trilha de 0,127 mm (31).
- Firmware: testes nativos sem gcc (22), biblioteca comum (23), fila de eventos em flash (24), canal do ESP-NOW e chave do par (25), senha do primeiro uso (26), teste de alcance do ESP-NOW (27).
- Integração: aplicar a migration (28), unidades por caixa (29), agente local (30).
- Sem revisão independente das etapas.
