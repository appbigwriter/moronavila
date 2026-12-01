# Pendências do medidor de energia (rev. A)

Cada item diz o que foi adotado agora e o que falta. Os marcados com (usuário) precisam de decisão ou de bancada.

Desde 30/11/2026 o caminho principal é o disjuntor Aitek Alpha-705 (seção A). As seções seguintes valem para a placa própria, guardada em `../alternativa-placa-propria/`, e para o banco, que serve às duas.

## A. Disjuntor Aitek Alpha-705

A1. (usuário) **Teste de bancada com 1 aparelho antes de comprar os demais.** Conferir:
  - precisão do kWh contra uma referência (medidor da concessionária ou alicate wattímetro), com carga resistiva e com o chuveiro;
  - leitura local com `tinytuya` (`python -m tinytuya scan` e `wizard`);
  - comportamento sem internet por alguns dias: continua medindo, protegendo e respondendo na rede local? o total acumulado sobrevive à falta de energia?
  - ajuste das proteções de tensão para 127 V no app, sem desarme indevido;
  - sinal Wi-Fi dentro do quadro metálico.

A2. (usuário) **DPs do aparelho.** Número e escala dos DPs de energia, potência, corrente e tensão do Alpha-705: **a confirmar com o aparelho**. Estão em branco em `../integracao-tuya/config.exemplo.toml` e o serviço não inicia sem eles. Confirmar também se o DP de energia é o total acumulado (`tipo_energia = "total"`) ou só o incremento desde o último envio; se for incremento, o serviço precisa mudar (ler por conexão persistente e somar cada envio do aparelho).

A3. (usuário) **Rede e chaves locais.** Os aparelhos precisam da nuvem Tuya para parear e gerar a `local_key`, e a VLAN 40 não tem internet. Proposta em `rede-tuya.md` (parear com internet liberada só para eles por algumas horas, extrair as chaves, bloquear de novo). Decidir entre essa opção e um SSID separado com internet.

A4. **Relé interno.** O disjuntor pode cortar o circuito pelo app. Não usar o corte remoto para suspender residente. O serviço `integracao-tuya` só lê.

A5. **220 V bifásico não suportado.** O Alpha-705 só aceita fase + neutro. Chuveiro em 220 V bifásico precisa de outro medidor (a placa própria com PZEM-016 aceita).

A6. (usuário) **Quantidade.** Levantar no quadro quantos circuitos cada quarto tem (1 ou 2) e quantos as áreas compartilhadas têm (1 a 3): de 13 a 27 aparelhos. Instalação por eletricista, conferindo a coordenação com os disjuntores existentes.

A7. **Compatibilidade.** Um revendedor diz que o aparelho não é compatível com Home Assistant. Isso pode indicar protocolo local diferente do usual ou só falta de integração pronta; o teste A1 responde.

A8. **Agrupamento no MQTT.** O serviço publica por "medidor" (um id por quadro com até 8 canais, ou um por disjuntor com canal 1). Definir na instalação; o banco aceita os dois (`iot_devices.codigo` + `iot_meter_points.canal`).

## B. Placa própria (alternativa)

### Hardware

1. (usuário) **Mapa de registros do PZEM-016.** O firmware usa o mapa do PZEM-004T v3 (registros 0 a 9 pela função 0x04, endereço no registro 0x0002, endereço geral 0xF8), que o PZEM-016 declara seguir. Conferir no manual da Peacefair e com um PZEM na bancada. Arquivo: `../alternativa-placa-propria/firmware/lib/medidor_logica/src/modbus_pzem.h`.
2. (usuário) **Troca de endereço com outros PZEM no barramento.** O firmware grava o endereço pelo endereço geral 0xF8, que exige um PZEM ligado por vez (a página `/pzem` avisa). Confirmar na bancada.
3. (usuário) **Isolação do HLK-PM01 e norma para 220 V.** A placa tem 6 mm sem cobre entre rede e lógica, recorte de 1,5 mm sob o HLK-PM01, 2 mm entre os condutores da rede e 2 mm da rede até a borda. Conferir com a norma e com a folga interna do próprio HLK-PM01.
4. (usuário) **Caixa DIN de 4 módulos.** O contorno é 60 × 45 mm, sem furos de fixação (não cabiam M3 nos cantos). Conferir as dimensões internas e se a caixa tem guia para a placa; se precisar de furo, abrir espaço tirando peças dos cantos.
5. **Fusível.** Adotado fusível de PCB rádio (TR5, footprint `Fuse_Littelfuse_372_D8.50mm`), 500 mA lento, em vez do porta-fusível 5×20, por espaço. Trocar exige fusível soldado: avaliar se prefere porta-fusível.
6. **TVS do RS485.** Adotados dois SMAJ6.5CA (D3 em A, D4 em B, cada um para o GND). O `projeto-placa.md` previa um só (D3) ou um SM712, que não existe na biblioteca do KiCad 10.
7. **Lado de entrada do fio nos bornes.** J1 (rede) foi girado para a entrada do fio ficar na borda de cima e J3 (RS485) na borda de baixo, pela forma do footprint. Conferir com a peça comprada.
8. **Pinos do borne J1 trocados.** O pino 1 é o neutro e o pino 2 a fase, para as duas não se cruzarem na placa. A serigrafia diz "L N" da esquerda para a direita, que é a posição real dos pinos.
9. **Detecção de rede (GPIO10).** Divisor 22k/33k do 5 V do HLK-PM01 (cerca de 3,0 V). A página e o `/api/leituras` mostram "alimentação: rede/USB".
10. **USB-C.** Footprint HCTL HC-TYPE-C-16P-01A; ele tem 0,185 mm entre o furo de guia e dois pads (regra de 0,18 mm só para o J2 no `.kicad_dru`). Não há proteção ESD no USB (é só de bancada).
11. (usuário) **Códigos LCSC.** Confirmados pela própria LCSC: AP2112K-3.3 (C51118), SP3485EN (C8963), SS14 (C2480), JST SM04B-SRSS-TB (C160404), B3U-1000P (C231329). Os demais ficaram em branco na BOM; a consulta automática foi bloqueada (HTTP 403) depois de algumas peças.
12. (usuário) **Revisão visual do roteamento.** O roteamento veio do Freerouting (o neutro foi desenhado por script). O DRC passou, mas convém revisar a largura das trilhas de 5 V e 3,3 V, o par USB e o RS485 antes de pedir.
13. **Esquemático.** O gerador desenha só os rótulos das redes, sem fios (o modo com fios não terminou em 30 min). Serve para conferência e ERC; não é um esquemático para leitura confortável. Se quiser um desenhado à mão, partir deste.

### Firmware

14. (usuário) **Testes `native` não rodaram.** Não há g++ para Windows instalado. Os testes e a lógica compilam sem aviso com `-Wall -Wextra` no g++ do RISC-V (só verificação de sintaxe). Instalar MinGW (ou rodar num Linux) e executar `pio test -e native`.
15. **Biblioteca comum.** O firmware não usa a `MoronaIoT`: ela tem Wi-Fi fixo no código (`credenciais.h`), conexão bloqueante e um `#warning` sem `credenciais.h`. Candidatos a ir para a biblioteca comum, quando o projeto de água precisar: `lib/medidor_esp/config` (NVS), `persistencia` (fila em LittleFS), `pagina` (página local e AP de configuração) e `lib/medidor_logica/fila`, `hora`.
16. (usuário) **Senha do AP de configuração.** Fixa na compilação: `moronavila` (`MEDIDOR_AP_SENHA` no `main.cpp`). Trocar antes de instalar, ou decidir por uma senha por placa impressa na etiqueta.
17. (usuário) **Servidor de hora.** A VLAN 40 não tem internet. Padrão `pool.ntp.org`, que não vai responder lá; configurar na página o IP do roteador ou do servidor local, se ele servir NTP. Sem hora, as mensagens saem com `"ts": null` e o agente usa a hora de chegada.
18. **Tempo desconhecido depois de religar.** Se a placa religa sem hora certa, a primeira diferença de cada canal é aceita até o limite de 7 dias a 26 kW. Com a hora certa, o limite é o tempo real desde a última gravação.
19. **OTA.** Não implementado. O tópico `cmd` aceita só `reiniciar` e `publicar`.
20. **Partição.** Usa a tabela padrão de 4 MB do `esp32-c3-devkitm-1`; o firmware ocupa 83 % da partição de aplicativo. Se faltar espaço com OTA, mudar a tabela de partições.

## C. Integração e banco

21. (usuário) **Data de saída do residente.** O cadastro não tem data de saída. O rateio das áreas compartilhadas conta os moradores que ocupam vaga no momento do fechamento, a partir da `entry_date`; quem saiu no meio do mês não entra. A data de saída está prevista no PRD e precisa ser criada (mudança em tabela que já existe: não foi feita aqui).
22. (usuário) **Troca de principal no meio do mês.** A regra diz para dividir o consumo pelas leituras na data da troca. Não há histórico de trocas (`audit_logs` não existe ainda); o fechamento grava o principal do momento.
23. (usuário) **Taxa de limpeza.** A prévia usa `residents.cleaning_fee` e, se for zero, `rooms.cleaning_fee`, vezes o número de residentes ativos. Confirmar qual dos dois valores vale.
24. **Prévia da limpeza.** A linha de limpeza da `utility_invoice_preview` usa o mês corrente; a geração dos `invoice_items` (fase 2) é que vai fixar a competência.
25. **`iot_consumo_diario`.** Citada em `medicao-por-unidade.md`, não foi criada (não estava na lista desta etapa). O gráfico diário pode sair direto de `iot_readings`.
26. **Agendamento.** `mv_fechar_mes()` não foi agendada; o comando do pg_cron está comentado na migração (dia 1, 03:15 UTC).
27. **Telas React** do residente e do administrador (roteiro, energia e água): não foram feitas nesta rodada.
28. **Revisão independente.** O roteiro pede um revisor separado ao fim de cada etapa; não houve nesta execução.
29. **Agente de ingestão: formato dos corpos e da rota.** `iot/infra/agente-ingestao/` envia três corpos em `/api/iot/leituras` (com `leituras`, `estado` ou `alerta`) e um em `/api/iot/sem-contato`. A rota na VPS precisa ser escrita de acordo, e o nome das rotas e o uso de `Authorization: Bearer` no lugar do cabeçalho citado em `integracao.md` precisam ser confirmados. O tópico `cmd` (comandos) ainda não é tratado pelo agente.
30. **Códigos LCSC** da BOM da placa própria (itens 11 e 12): continuam por preencher; exigem consulta na rede, que esta rodada não fez.
