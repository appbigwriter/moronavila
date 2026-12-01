# PRD: mini nobreak 12 V para APs e câmeras externas (rev. A)

Status: rev. A projetada e com firmware pronto, sem placa roteada nem montada (01/12/2026). Este documento reúne o que já está em [requisitos.md](requisitos.md), [projeto-placa.md](projeto-placa.md), [relatorio-rev-a.md](relatorio-rev-a.md), [contrato-mqtt.md](contrato-mqtt.md) e [pendencias.md](pendencias.md). Quando houver divergência, vale o documento de origem.

## 1. Contexto

O projeto da rede (fibra + Starlink) prevê mini no-breaks prontos (QNB02P, cerca de 7 Wh) para as cargas externas que não ficam ligadas ao banco de baterias do rack. O próprio projeto da rede aponta que eles perdem capacidade em 1 a 2 anos, mais rápido no calor, e não avisam quando enfraquecem.

Este projeto substitui o QNB02P por uma placa própria, com pacote de células 18650 LiFePO4 e monitoramento. Os APs Positivo ligados ao banco de 12 V do rack e todas as câmeras PoE (alimentadas pelo switch PoE+ do rack) não usam mini nobreak.

## 2. Objetivo

Manter funcionando durante quedas de energia os equipamentos externos de segurança (APs externos e câmeras do nível estratégico de segurança), com autonomia de 2 a 3 horas, e informar ao sistema o estado da bateria de cada nobreak.

## 3. Escopo e não-escopo

Dentro do escopo da rev. A:
- placa de 80 x 60 mm, 2 camadas, entrada de 15 V, saída de 12 V (12 a 14,4 V conforme a bateria), pacote 4S2P LiFePO4 com BMS (cerca de 38 Wh);
- carregamento, troca rede/bateria sem reinício do equipamento, corte da saída antes do BMS, medição, alertas, teste de autonomia;
- Wi-Fi + MQTT e página local de leitura;
- migration do banco e contrato MQTT.

Fora do escopo:
- câmeras PoE (corredor e áreas comuns) e os APs ligados ao banco do rack;
- AP com PoE 802.3af (48 V): o nobreak vai no switch PoE;
- saída PoE passiva 24 V: fica para a rev. B, depois de saber os modelos dos APs;
- saída de 9 V (opção de montagem se algum equipamento for de 9 V);
- medir a carga com a rede presente (exigiria um segundo INA226 na saída, rev. B);
- fila de leituras em flash na placa, comando para cortar ou religar a saída pelo sistema, agente local e rota de ingestão (o contrato traz só o esboço).

## 4. Decisões

Princípios: placa pequena, um nobreak por equipamento (ou par próximo), sem relé (a troca é instantânea), monitorado.

Principais decisões já tomadas (numeração de `pendencias.md`):
- Pacote 4S2P de 18650 LiFePO4, com BMS 4S no pacote. Corte por software a 11,6 V (cerca de 10 % restante); carga só entre 0 e 45 °C.
- Carregador BQ24650 (item 2), com alvo de 14,22 V e resistores de 0,1 % (revisão de segurança), 1 A, e segundo NTC no pacote que corta a carga por temperatura em hardware (item 4).
- Diodos ideais com LTC4412 + PMOS (buck e bateria). O diodo da bateria fica bloqueado enquanto o buck está presente, pelo CTL (item 9).
- Corte da saída por Q3 com bomba de carga: só corta enquanto o IO3 gera PWM de 10 kHz. Reset ou ESP32 desligado = saída ligada; o BMS protege nesse caso (itens 6 e 7). Por isso não há deep sleep depois do corte; o firmware desliga o Wi-Fi nesse estado (item 55).
- Teste de autonomia: IO10 desliga o buck (item 8).
- Shunt Kelvin de 10 mΩ com INA226; corrente positiva = carregando (item 13).
- Fusível SMD de 7,5 A no pacote e polyfuse de 3 A na saída, além do polyfuse de 3 A e do TVS na entrada (itens 15 e 18).
- Esquemático gerado só com rótulos (item 19); layout posicionado por script, caminho de potência em zonas de cobre (itens 23 e 26).

## 5. Modelo

### 5.1 Hardware
Fonte 15 V / 2 A -> J1/J5 -> F1 + TVS -> buck TPS54202 (13,7 V) -> diodo ideal U4 -> Q3 -> F3 -> J3. A entrada também alimenta o carregador U3 (14,22 V / 1 A) -> BMS -> pacote. Pacote -> J2 -> F2 -> shunt 10 mΩ (U5 INA226) -> diodo ideal U6 -> Q3. VSYS (maior entre VIN e VBAT, por dois Schottky) alimenta o regulador de 3,3 V (U7) e o ESP32-C3-WROOM-02. Pinagem em `projeto-placa.md`, seção 2. Arquivos em `hardware/`: `nobreak.py` (SKiDL), `nobreak.net`, `nobreak.kicad_sch`, `nobreak.kicad_pcb`, `fabricacao/rev-a/` (BOM e CPL).

### 5.2 Firmware
`firmware/` (PlatformIO, ESP32-C3, Arduino). Lógica pura e testada em `lib/NobreakLogica`: contador de carga (Wh, recalibração em 100 % no fim de carga e no corte, capacidade medida), detector de rede, chave de saída (corte a 11,6 V sem rede ou com descarga), controle de temperatura, teste de autonomia, alertas, política de publicação. Duas tarefas: controle (1 s, independente do Wi-Fi, com watchdog de 10 s) e rede. Estado sobrevive a travamento (RTC) e a reinício (NVS). Wi-Fi desligado com a saída cortada e sem rede.

### 5.3 MQTT
Tópicos `moronavila/nobreak-ap/<id>/telemetria`, `/estado` (online/offline com retain) e `/cmd`. Telemetria a cada 1 min com rede, 10 s na queda e na hora em cada evento. Comandos: teste de autonomia, cancelar teste, publicar, reiniciar. Detalhes em `contrato-mqtt.md`.

### 5.4 Migração (banco)
`supabase/migrations/20261201_iot_nobreak-ap.sql`: tabelas de leituras, quedas, alertas e testes, e a função `mv_nobreak_registrar`. Só a service_role executa; o administrador lê pelo RLS. Escrita e revisada, não aplicada em nenhum banco.

## 6. Critérios de aceite

1. Com a rede presente, a carga está no buck e a bateria carrega com limite de 1 A; na queda, a carga passa para a bateria sem reiniciar câmera ou AP (conferir no osciloscópio).
2. A saída é cortada a 11,6 V (cerca de 10 %) e religa só com rede presente e bateria acima de 12,8 V; o corte vale também com a rede presente se a bateria estiver descarregando.
3. A carga não passa de 3,65 V por célula e para fora de 0 a 45 °C, mesmo com o ESP32 travado.
4. Fusível no pacote e polyfuse na saída presentes.
5. Autonomia estimada e teste de autonomia coerentes com a medição real (2 a 3 h com 10 W).
6. Alertas de queda, bateria abaixo de 30 %, corte, temperatura acima de 50 °C e "trocar células" chegam ao sistema.
7. Falha do INA226 não deixa o buck desligado nem a saída presa.
8. `pio run` sem avisos e testes da lógica sem falhas (hoje: 35 testes, 0 falhas); ERC sem erros; DRC sem erro além das ligações não roteadas, até a placa ser roteada; depois do roteamento, DRC zerado.

## 7. Dependências

- Roteamento da placa (Freerouting, hoje barrado pelas permissões da sessão) antes de Gerber e furação.
- Decisão sobre o religamento com a rede presente (item 50).
- Pacote 4S2P com BMS e dois NTC 10k (103AT).
- Códigos LCSC, conferência de rotação na JLCPCB, tensão dos capacitores.
- Rede IoT e usuário/senha MQTT (`firmware/include/credenciais.h`).
- Fase 1 do banco (`mv_is_admin()`); unificação de `iot_devices` e `iot_comandos` com as migrations dos outros projetos de `iot/`.
- Modelos e alimentação dos APs e switches externos; consumo real das câmeras com infravermelho.

## 8. Pendências abertas

Resumo; o texto completo e a numeração estão em `pendencias.md`.
- Roteamento, revisão visual da PCB e Gerber (22, 27, 30).
- Religamento com rede presente e bateria abaixo de 12,8 V (50).
- Deep sleep após o corte: não implementado por conflito com o corte por PWM; decidir hardware de retenção ou aceitar o modo de economia atual (55).
- CTL da U6 e diodo de corpo da Q2 na troca rede/bateria (51, bancada).
- Margem de 15 V para carregar a 14,2 V; fonte de 16 a 19 V e TVS maior se faltar (11, bancada).
- Cobre de 2 oz, serigrafia, furos de 0,2 mm (24, 28, 29).
- Calibração do INA226 e do divisor de VIN; NTC de -10 a 60 °C; alcance do Wi-Fi na caixa IP65; teste de autonomia real (4S2P ou 4S3P).
- LCSC, shunt de 4 terminais, tensão dos capacitores e polyfuse de 16 V (14, 31, 32, 33).
- gcc no PATH para `pio test -e native` (34); credenciais (39).
- Migration: testar em banco de teste, unificar tabelas, definir retenção de leituras (41, 42, 44).
- Perguntas de `requisitos.md`: quantidade e modelo dos equipamentos, proximidade entre eles, exposição ao sol.
