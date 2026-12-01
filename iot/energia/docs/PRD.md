# PRD: medidor de consumo de energia por circuito (rev. A)

Status: caminho principal definido (disjuntor Aitek Alpha-705, serviço de leitura pronto, nada testado em bancada); placa própria com PZEM-016 pronta e guardada como alternativa (01/12/2026). Este documento reúne o que já está em [requisitos.md](requisitos.md), [projeto-placa.md](projeto-placa.md), [relatorio-rev-a.md](relatorio-rev-a.md), [integracao.md](integracao.md), [rede-tuya.md](rede-tuya.md) e [pendencias.md](pendencias.md). Quando houver divergência, vale o documento de origem.

## 1. Contexto

A casa cobra do residente principal o consumo de energia da unidade (12 quartos mais a unidade "Áreas compartilhadas"). Hoje não há medição por unidade. As regras de cobrança, o rateio das áreas compartilhadas e o que o residente vê no aplicativo estão em `iot/_comum/medicao-por-unidade.md` (na `main`) e não são repetidas aqui. A posição do projeto na rede e no sistema está em `iot/CONSOLIDACAO-REDE-SISTEMA.md` (na `main`).

Em 30/11/2026 o usuário trocou a solução: em vez de placa própria com PZEM-016, a medição passa a ser feita por disjuntores inteligentes prontos, o Aitek Alpha-705, um por circuito. A placa ficou guardada em `alternativa-placa-propria/`.

## 2. Objetivo

Medir o consumo em kWh de cada circuito do quadro elétrico, somar os circuitos de cada unidade e enviar os totais ao sistema para a cobrança por unidade e para alertas de consumo.

## 3. Escopo e não-escopo

Dentro do escopo:
- um Alpha-705 por circuito (de 13 a 27 aparelhos, conforme o levantamento do quadro), ligado em fase + neutro, 127 V;
- serviço `integracao-tuya/` no servidor local, que lê cada disjuntor pela rede local (`tinytuya`) e publica no MQTT;
- migration comum de medição, que também serve à água, com fechamento do mês e rateio;
- placa própria ESP32-C3 + PZEM-016 e seu firmware, como alternativa.

Fora do escopo:
- corte remoto pelo disjuntor para suspender residente (o aparelho é medidor e proteção; o serviço só lê);
- chuveiro em 220 V bifásico (o Alpha-705 não aceita fase + fase; precisaria da placa própria);
- telas React do residente e do administrador, geração dos `invoice_items` (fase 2 do PRD do sistema);
- instalação elétrica: é feita por eletricista.

## 4. Decisões

- Disjuntor pronto Aitek Alpha-705 no lugar da placa própria (30/11/2026). A placa foi movida sem alteração.
- Leitura local por `tinytuya`, sem depender da nuvem Tuya para cobrar. Os DPs do aparelho ainda não são conhecidos e ficaram em branco no `config.exemplo.toml`; o serviço não inicia sem eles.
- Rede: proposta de parear com internet liberada só para os disjuntores por algumas horas, extrair as chaves com `tinytuya wizard` e bloquear de novo (opção A de `rede-tuya.md`). A decisão é do usuário e depende do teste de bancada.
- Proteções de tensão ajustadas no app para 127 V antes de ligar a carga (o ajuste de fábrica é 220 V e o aparelho desarma).
- Total que diminui (troca de aparelho) vira novo ponto de partida; nunca há consumo negativo. Mesma regra no serviço, no firmware da placa e na migration.
- Banco comum de medição (`iot_devices`, `iot_meter_points`, `iot_readings`, tarifas, fechamentos e rateio), com RLS.

## 5. Modelo

### 5.1 Hardware
Caminho principal: nenhuma placa própria; Alpha-705 (63 A, trilho DIN, Wi-Fi 2,4 GHz) no quadro. Alternativa: placa de 60 x 45 mm, 2 camadas, com ESP32-C3-WROOM-02U, fonte HLK-PM01, RS485 (SP3485EN) para 1 a 8 PZEM-016, isolação de 6 mm entre rede e lógica. Arquivos em `alternativa-placa-propria/hardware/` (SKiDL, netlist, esquemático só com rótulos, PCB roteada, BOM, CPL, Gerber e furação). Pinagem em `projeto-placa.md`.

### 5.2 Firmware e serviço
- `integracao-tuya/` (Python): lê cada disjuntor, soma o total por canal com as regras de reset, guarda fila em disco (7 dias por medidor) e publica no contrato MQTT. 22 testes `pytest` com respostas simuladas.
- `alternativa-placa-propria/firmware/` (PlatformIO, ESP32-C3): lógica em `lib/medidor_logica` (Modbus, acumulado, fila de 7 dias, hora, mapa canal-endereço; 21 testes Unity) e partes de ESP32 em `lib/medidor_esp`.

### 5.3 MQTT
Tópicos `moronavila/energia/<id>/telemetria` (a cada 5 min, ao ligar e ao reconectar), `/estado` (online/offline com retain) e `/cmd` (`reiniciar`, `publicar`). Telemetria com `canais[].acumulado` em kWh, no formato de `medicao-por-unidade.md`. Detalhes em `integracao.md`.

### 5.4 Migração (banco)
`supabase/migrations/20261201_iot_energia.sql`: tabelas de medição, leitura interpolada na meia-noite (estimada se faltarem mais de 15 min), consumo do período sem valor negativo, `mv_fechar_mes()` com rateio das áreas por quarto ocupado, view `utility_invoice_preview`, RLS. Escrita e testada num Postgres 16 descartável; não aplicada no Supabase.

### 5.5 Integrações
Agente local de ingestão (esboço em `integracao.md`) e rota `POST /api/iot/leituras` na VPS; broker Mosquitto da VLAN 40; migration compartilhada com o projeto de água.

## 6. Critérios de aceite

Bancada com 1 aparelho, antes de comprar os demais (`requisitos.md`):
1. Erro do kWh dentro do aceitável contra uma referência (medidor da concessionária ou alicate wattímetro), com carga resistiva e com o chuveiro.
2. Leitura local com `tinytuya`: DPs de energia, potência, corrente e tensão identificados, com a escala de cada um.
3. Sem internet, o aparelho continua medindo, protegendo e respondendo na rede local; o acumulado não se perde.
4. Proteções ajustadas para 127 V sem desarme indevido.
5. Sinal Wi-Fi suficiente dentro do quadro metálico.
6. Leitura publicada no MQTT aparece no banco; o fechamento do mês gera o consumo por unidade e o rateio esperados.
7. `pytest` do serviço sem falhas (hoje: 22 passam).

## 7. Dependências

- Do projeto: compra de 1 Alpha-705 para a bancada; decisão sobre a rede dos aparelhos (A3); DPs do aparelho (A2).
- Do sistema: fase 1 do banco (`mv_is_admin()` e tabelas de residentes, quartos e `invoice_items`); data de saída do residente (21); rota de ingestão e agente local; telas React.
- Da rede: VLAN 40 (sem internet), broker Mosquitto, IP fixo por disjuntor, cobertura Wi-Fi 2,4 GHz no quadro (o SSID de IoT hoje só existe no AP Positivo 2), servidor local alcançando a porta TCP 6668.
- Levantamento de circuitos por quarto e nas áreas compartilhadas, e eletricista.
- Medição por unidade: `iot/_comum/medicao-por-unidade.md`.

## 8. Pendências abertas

Resumo; o texto completo e a numeração estão em `pendencias.md`.
- Seção A (disjuntor): teste de bancada (A1), DPs e tipo do DP de energia (A2), rede e chaves locais (A3), levantamento de circuitos (A6), compatibilidade (A7), agrupamento no MQTT (A8).
- Seção B (placa própria, se voltar a valer): mapa de registros e troca de endereço do PZEM (1, 2), isolação e caixa DIN (3, 4), LCSC (11), revisão do roteamento (12), `pio test -e native` sem g++ (14), senha do AP e servidor de hora (16, 17), OTA (19).
- Seção C (banco): data de saída do residente (21), troca de principal no meio do mês (22), taxa de limpeza (23), agendamento do fechamento (26), telas React (27), revisão independente (28).
