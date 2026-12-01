# Backlog: medidor de consumo de energia (rev. A)

Base: [PRD.md](PRD.md) e [pendencias.md](pendencias.md) (a numeração entre parênteses é a de lá; "A" é a seção do disjuntor). Status: `todo`, `doing`, `done`, `blocked`. Nas stories concluídas, o commit está em `SHA`. A placa própria ficou como alternativa; as stories dela (marcadas) só valem se o Alpha-705 não servir.

## S-1 Projeto e circuito

### US-01 Circuito da placa alternativa em SKiDL
- Descrição: concentrador ESP32-C3 + RS485 + PZEM-016, com fonte HLK-PM01, gerando a netlist.
- Aceite: ERC do SKiDL com 0 erros e 0 avisos.
- Dependências: nenhuma.
- Status: done. `26c842d`

### US-02 Esquemático KiCad e ERC
- Descrição: esquemático gerado só com rótulos (o modo com fios não terminou em 30 min).
- Aceite: `kicad-cli sch erc` com 0 erros.
- Dependências: US-01.
- Status: done. `6068e72`

### US-03 Requisitos para o Alpha-705
- Descrição: requisitos e README para o disjuntor Aitek: fase + neutro, 127 V, um por circuito, corte remoto proibido para suspender residente.
- Aceite: `requisitos.md` com critérios de bancada.
- Dependências: nenhuma.
- Status: done. `2e08549`

### US-04 Placa própria guardada como alternativa
- Descrição: mover a placa e o firmware para `alternativa-placa-propria/`, sem alterar.
- Aceite: caminhos atualizados na documentação.
- Dependências: US-03.
- Status: done. `d5e465a`

## S-2 PCB e fabricação (placa alternativa)

### US-05 PCB posicionada com regras de isolação
- Descrição: 60 x 45 mm, faixa de 6 mm sem cobre entre rede e lógica, recorte sob o HLK-PM01, regras no `.kicad_dru`.
- Aceite: DRC aplica a regra (teste com 25 mm no lugar de 6 mm).
- Dependências: US-01.
- Status: done. `0faf67a`

### US-06 BOM, CPL e Gerber sem roteamento
- Descrição: arquivos JLCPCB de pré-visualização, marcados como não fabricar.
- Aceite: BOM e CPL gerados; nada enviado a fabricante.
- Dependências: US-05.
- Status: done. `628c835`

### US-07 Roteamento e Gerber final
- Descrição: Freerouting 2.6.0 (neutro desenhado por script), DRC e Gerber e furação regenerados.
- Aceite: DRC com 0 erros e nada sem rotear.
- Dependências: US-05, US-06.
- Status: done. `c9db44a`

### US-08 Revisão visual do roteamento e códigos LCSC
- Descrição: conferir largura das trilhas de 5 V e 3,3 V, par USB e RS485; preencher LCSC (só 5 confirmados) (itens 11 e 12).
- Aceite: BOM com código em todas as linhas; revisão registrada.
- Dependências: US-07.
- Status: blocked (placa alternativa só vale se o Alpha-705 falhar; precisa de consulta ao LCSC e Freerouting).

### US-09 Isolação do HLK-PM01 e caixa DIN
- Descrição: conferir folgas com a norma para 220 V e as dimensões da caixa de 4 módulos (itens 3 e 4).
- Aceite: folgas e contorno conferidos.
- Dependências: US-07.
- Status: blocked (placa alternativa e conferência de norma com profissional).

## S-3 Firmware e serviço

### US-10 Firmware da placa alternativa
- Descrição: lógica pura (Modbus, acumulado, fila de 7 dias, hora, mapa canal-endereço), página local, modo instalação, AP de configuração e MQTT.
- Aceite: `pio run` sem avisos; 21 testes Unity escritos.
- Dependências: US-01.
- Status: done. `18278fa`

### US-11 Serviço de leitura Tuya
- Descrição: `integracao-tuya/` lê os Alpha-705 por `tinytuya`, soma o total por canal, guarda fila em disco e publica no MQTT. Só lê.
- Aceite: 22 testes `pytest` passam; o serviço não inicia sem os DPs configurados.
- Dependências: US-03.
- Status: done. `23ee082`

### US-12 Ambiente para os testes nativos do firmware
- Descrição: instalar g++ (MinGW ou Linux) e rodar `pio test -e native` (item 14).
- Aceite: testes nativos rodam e passam.
- Dependências: US-10.
- Status: blocked (sem g++ no PC; instalar exige baixar o MinGW-w64, que não foi autorizado).

### US-13 Ajustes do firmware antes de instalar a placa
- Descrição: senha do AP de configuração (16), servidor de hora na VLAN 40 (17), OTA (19), uso da biblioteca comum (15).
- Aceite: decisões registradas e aplicadas.
- Dependências: US-10.
- Status: blocked (senha do AP, servidor de hora e OTA são decisões; placa alternativa).

## S-4 Integração e migração

### US-14 Migration comum de medição e contrato MQTT
- Descrição: tabelas, leitura interpolada, consumo do período, `mv_fechar_mes()` com rateio, view de prévia, RLS e `integracao.md`.
- Aceite: roda duas vezes sem erro no Postgres 16 descartável; cenário de novembro/2026 com os valores esperados.
- Dependências: nenhuma.
- Status: done (não aplicada no Supabase). `515d87a`

### US-15 Documento de rede dos aparelhos Tuya
- Descrição: pareamento sem internet permanente, chaves locais, opções A, B e C.
- Aceite: proposta para decisão do usuário.
- Dependências: US-03.
- Status: done. `9960e22`

### US-16 Relatório da rev. A
- Descrição: situação por etapa e lista do que precisa do usuário; atualizado depois da troca para o Alpha-705.
- Aceite: relatório e `pendencias.md` coerentes.
- Dependências: US-14.
- Status: done. `f90d891`, `0d45f28`

### US-17 Decidir a rede dos disjuntores (A3)
- Descrição: escolher entre parear com internet temporária (A) e SSID separado (B); IP fixo por disjuntor; Wi-Fi no quadro.
- Aceite: decisão registrada em `rede-tuya.md`; DHCP e lista de MAC configurados.
- Dependências: US-21.
- Status: blocked (decisão de rede do usuário).

### US-18 Aplicar a migration e criar dados de apoio
- Descrição: aplicar em banco de teste e depois no Supabase; criar data de saída do residente (21), definir troca de principal (22), taxa de limpeza (23), agendar `mv_fechar_mes()` (26).
- Aceite: migration aplicada sem conflito; fechamento rodando no agendamento.
- Dependências: fase 1 do banco (`mv_is_admin()`).
- Status: blocked (aplicar migration é proibido nesta rodada; depende da fase 1 do banco).

### US-19 Agente local e rota de ingestão
- Descrição: agente que assina `moronavila/energia/+/telemetria` e rota `POST /api/iot/leituras` (esboço em `integracao.md`); alerta de placa sem contato por mais de 1 hora.
- Aceite: leitura publicada pelo serviço aparece em `iot_readings`; reenvio não duplica.
- Dependências: US-11, US-18.
- Status: todo (a parte local ampliada está na US-28; falta a rota na VPS e o banco, que dependem da US-18).

### US-20 Telas do residente e do administrador
- Descrição: telas React de energia e água e revisão da prévia de fatura (item 27); `iot_consumo_diario` ou gráfico direto de `iot_readings` (25).
- Aceite: residente vê o consumo da unidade; administrador revisa a prévia.
- Dependências: US-18, US-19.
- Status: todo (views SQL de apoio na US-29; as telas React dependem da US-18 e da US-19).

### US-26 Núcleo do agente de ingestão (lógica e fila)
- Descrição: `iot/infra/agente-ingestao/`, compartilhado com o projeto de água: converte telemetria, estado e alerta para o formato da rota, fila em disco, alerta de placa sem contato por mais de 1 hora, envio HTTP. Parte local da US-19.
- Aceite: 15 testes `pytest` passam. Rota na VPS e gravação em banco continuam na US-19.
- Dependências: nenhuma.
- Status: done. `014e9eb`

### US-28 Rota de teste, banco em memória e retry com backoff
- Descrição: no agente compartilhado, `rota_local.py` (HTTP em 127.0.0.1), `banco_memoria.py` (formato do Supabase, idempotência, `numeric(14,3)`) e `backoff.py` ligado ao laço de envio; fila ignora linha que é JSON válido mas não é item.
- Aceite: 26 testes `pytest` passam, incluindo envio de ponta a ponta contra a rota local, reenvio sem duplicar, queda no meio da gravação e contador acima do limite.
- Dependências: US-26.
- Status: done. `SHA_US28`

### US-29 Views de consumo diário, mensal e situação das placas
- Descrição: migration incremental `20261202_iot_consumo_diario.sql` (`iot_consumo_diario`, `iot_consumo_mensal`, `iot_dispositivos_status`, todas com `security_invoker`), mais cenário de teste em `testes-sql/`. Não aplicada.
- Aceite: roda duas vezes no Postgres 16 descartável; cenário com reset de total e virada de dia em Brasília dá os valores esperados.
- Dependências: US-14.
- Status: done (não aplicada no Supabase). `SHA_US29`

### US-27 Guia de instalação e solução de problemas
- Descrição: `guia-instalacao.md`, roteiro por aparelho e tabela de sintomas, só com o que já estava documentado.
- Aceite: guia escrito; itens de bancada marcados "a confirmar".
- Dependências: nenhuma.
- Status: done. `d86c31c`

## S-5 Pendências e bancada

### US-21 Teste de bancada com 1 Alpha-705 (A1, A2)
- Descrição: comprar 1 aparelho; conferir precisão do kWh, leitura local e DPs com a escala de cada um, tipo do DP de energia (total ou incremento), comportamento sem internet por alguns dias, acumulado após queda de energia, proteções em 127 V e sinal no quadro.
- Aceite: os 5 critérios de bancada de `requisitos.md` marcados; DPs preenchidos em `config.exemplo.toml`.
- Dependências: nenhuma.
- Status: blocked (bancada com aparelho real; roteiro em `procedimentos.md`).

### US-22 Levantamento de circuitos (A6, A8)
- Descrição: contar circuitos por quarto (1 ou 2) e nas áreas compartilhadas (1 a 3); definir o agrupamento no MQTT; conferir a coordenação com os disjuntores existentes com um eletricista.
- Aceite: lista de circuitos por unidade registrada.
- Dependências: nenhuma.
- Status: blocked (levantamento no local com eletricista).

### US-23 Chuveiro em 220 V bifásico (A5)
- Descrição: se algum circuito for 220 V bifásico, escolher outro medidor ou voltar à placa própria.
- Aceite: decisão por circuito registrada.
- Dependências: US-22.
- Status: blocked (depende da US-22).

### US-24 Instalar e comissionar os disjuntores
- Descrição: comprar os demais, instalar no quadro, ajustar proteções para 127 V, parear, gravar chaves no `config.toml` (fora do git).
- Aceite: todos os circuitos publicam telemetria no MQTT.
- Dependências: US-17, US-21, US-22.
- Status: blocked (compra e instalação).

### US-25 Revisão independente (28)
- Descrição: revisão separada de cada etapa, que o roteiro previa e não houve.
- Aceite: relatório de revisão sem itens críticos abertos.
- Dependências: US-19.
- Status: blocked (revisão independente tem de ser feita por outro agente, e depende da US-19).

### US-30 Procedimentos: conferência do kWh, troca de aparelho e perguntas do instalador
- Descrição: `procedimentos.md`, só com o que já estava documentado.
- Aceite: documento escrito; itens de bancada marcados "a confirmar".
- Dependências: US-27.
- Status: done. `SHA_US30`

### US-31 Revisão do firmware da placa alternativa com `-Wall -Wextra`
- Descrição: `pio run` com `PLATFORMIO_BUILD_FLAGS="-Wall -Wextra"` (alcança as bibliotecas locais) e `build_src_flags` no `platformio.ini` para o `src/`.
- Aceite: zero avisos; uso de memória registrado.
- Dependências: US-10.
- Status: done. 0 avisos; RAM 12,0 %, flash 83,1 % da partição de aplicação (1,25 MB), margem curta para o OTA. `SHA_US31`
