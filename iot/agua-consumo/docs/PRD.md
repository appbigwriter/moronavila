# PRD: medidor de consumo de água por unidade (rev. A)

Status: rev. A projetada, com firmware e migration prontos, placa posicionada mas sem trilhas e sem bancada (01/12/2026). Este documento reúne o que já está em [requisitos.md](requisitos.md), [projeto-placa.md](projeto-placa.md), [relatorio-rev-a.md](relatorio-rev-a.md), [integracao.md](integracao.md) e [pendencias.md](pendencias.md). Quando houver divergência, vale o documento de origem. Alguns números de `requisitos.md` e `README.md` (como a autonomia) foram atualizados depois da troca de sensor; vale o `projeto-placa.md`.

## 1. Contexto

A casa cobra do residente principal o consumo de água da unidade (12 quartos mais a unidade "Áreas compartilhadas"). As regras de cobrança, o rateio das áreas compartilhadas, a correção pelo mostrador e o que o residente vê estão em `iot/_comum/medicao-por-unidade.md` (na `main`); a posição do projeto na rede e no sistema está em `iot/CONSOLIDACAO-REDE-SISTEMA.md` (na `main`). Nada disso é repetido aqui.

Sem energia elétrica a água continua saindo da caixa por gravidade. Por isso a placa tem bateria de reserva e continua contando durante a queda.

## 2. Objetivo

Contar os litros de cada ponto de água (quartos e áreas compartilhadas), enviar o acumulado ao sistema para a fatura mensal e avisar quando a água corre sem parar de madrugada (possível vazamento).

## 3. Escopo e não-escopo

Dentro do escopo da rev. A:
- placa de 112 x 80 mm, 2 camadas, ESP32-C3-WROOM-02U, com 1 a 8 entradas de sensor óptico, bateria 18650 de reserva, carregador e regulador de 1 A;
- hidrômetro comum de 3/4" com módulo TCRT5000 + LM393 lendo a estrela do indicador de vazamento (fora da placa);
- contagem por interrupção, fator de pulsos por litro por canal e calibração pela página local;
- Wi-Fi + MQTT, fila de 7 dias, página local com senha, alerta de vazamento;
- migration específica da água e contrato MQTT.

Fora do escopo:
- hidrômetro com saída de pulso (descartado por custo) e sensor Hall YF-B10 (erro de 5 a 10 %);
- válvula solenoide de corte em caso de vazamento (citada como opcional em `requisitos.md`, sem projeto);
- esquemático KiCad utilizável (o gerador produz curtos; vale a netlist);
- agente local, rota de ingestão e telas React;
- OTA.

## 4. Decisões

- Hidrômetro comum de 3/4" com TCRT5000 sobre a estrela, no lugar do hidrômetro com saída de pulso (30/11/2026). O mostrador mecânico fica como referência mensal.
- Fator em pulsos por litro, decimal, por canal, medido na instalação (total em microlitros, erro abaixo de 0,5 µL por pulso). Padrão 10 pulsos por litro até calibrar.
- Regulador AP7361C-33E (1 A, SOT-223) no lugar do AP2112K, por causa dos sensores sempre acesos (item 13).
- Um polyfuse de 200 mA por grupo de 4 sensores, mais um resistor de 10 Ω / 1 W e um TVS de 3,3 V em cada grupo, para um curto no cabo não derrubar o ESP32 (item 27a, correção de segurança).
- Entradas de 3 vias (3V3, GND, sinal) com pull-up, R série, RC, TVS e Schmitt 74HC14; filtro de 3 ms no firmware.
- Na falta de energia: Wi-Fi desligado, sono leve, sensores acesos; 13 a 18 h de autonomia com 8 sensores.
- Detecção de 5 V no GPIO8; divisor da bateria chaveado no lado alto (itens 14 e 15).
- Detector de vazamento: seis intervalos seguidos de 10 min com pelo menos 3 pulsos, terminando entre 00:00 e 05:00.
- Mesma regra de reset das outras medições: total que diminui vira novo ponto de partida.

## 5. Modelo

### 5.1 Hardware
5 V (USB-C ou borne) -> SS14 -> VSYS -> AP7361C-33E -> 3V3 para o ESP32 e, por polyfuse e resistor, para os sensores. MCP73831 carrega a 18650 a 303 mA; um PMOS liga a bateria ao VSYS sem os 5 V. Oito entradas com proteção e dois 74HC14. Pinagem em `projeto-placa.md`, seção 3. Arquivos em `hardware/`: `agua.py` (SKiDL, 87 peças e 49 redes), `agua.net`, `agua.kicad_pcb` (posicionada, sem trilhas), `gerar_pcb.py`, `rotear.py`, `fabricacao/rev-a/` (BOM de 29 linhas, CPL de 83 peças, Gerber só para conferência).

### 5.2 Firmware
`firmware/` (PlatformIO, ESP32-C3, Arduino). `lib/AguaLogica` (lógica pura: filtro de estabilidade, fator e total em microlitros, calibração com mínimo de 20 pulsos, regra de gravação, detector de vazamento, bateria; 28 testes escritos) e `lib/AguaRede` (configuração na NVS, fila em LittleFS, página local com senha e portal de configuração no AP). Sem 5 V grava os totais a cada 2.000 pulsos ou 10 min e entra em sono leve com wake por borda. Não usa a `MoronaIoT`.

### 5.3 MQTT
Tópicos `moronavila/agua-consumo/<id>/telemetria` (5 min, ao ligar e na volta da energia, com `pulsos_por_litro` em cada canal), `/alerta`, `/estado` (online/offline com retain) e `/cmd` (`publicar`, `reiniciar`). Detalhes em `integracao.md`.

### 5.4 Migração (banco)
`supabase/migrations/20261201_iot_agua-consumo.sql`: `iot_agua_hidrometros`, `iot_agua_leituras_manuais`, `iot_agua_alertas` e a view `iot_agua_divergencia`, com RLS. Depende das tabelas comuns de `20261201_iot_energia.sql` e das funções da fase 1 (para com erro se faltarem). Escrita, não aplicada.

### 5.5 Integrações
Agente local de ingestão grava em `iot_readings`, `iot_agua_alertas` e `iot_devices` (mapeamento em `integracao.md`); fechamento do mês pela função comum `mv_fechar_mes()` do projeto de energia.

## 6. Critérios de aceite

1. Teste de bancada com o hidrômetro que será comprado: a estrela existe, os pulsos por litro são conhecidos, o TCRT5000 lê através do vidro e a luz ambiente não atrapalha (condição para fabricar).
2. Calibração com um balde de 10 L grava o fator e a leitura fecha com erro aceitável contra o mostrador.
3. Até 50 pulsos/s sem perda; a contagem continua com a placa na bateria e os totais não se perdem na queda.
4. Autonomia na bateria medida (estimativa: 13 a 18 h com 8 sensores).
5. Curto no cabo de um sensor não reinicia o ESP32; a queda de tensão nos sensores (cerca de 2,4 V com 4 sensores) mantém a leitura estável.
6. Alerta de vazamento chega ao sistema com hora certa; sem hora certa não há alerta.
7. `pio run` sem avisos (hoje: sem avisos, RAM 12,3 %, flash 85,7 %); 28 testes `native` passando (ainda não executados); ERC do SKiDL sem erros; DRC sem erro depois do roteamento (hoje: só as conexões não roteadas e avisos de serigrafia).
8. Leitura publicada pela placa aparece em `iot_readings`.

## 7. Dependências

- Hidrômetro comum de 3/4" do modelo que será comprado e suporte do sensor.
- Roteamento da placa (Freerouting, barrado pelas permissões da sessão) antes de Gerber e furação.
- Tabelas comuns de `20261201_iot_energia.sql` (projeto de energia) e fase 1 do banco.
- Rede IoT (VLAN 40), broker Mosquitto, NTP no servidor local (o broker é o padrão); a VLAN 40 não tem internet.
- Caixa IP54 que comporte 112 x 80 mm; tomada ou fonte 12 V no barrilete.
- Medição por unidade: `iot/_comum/medicao-por-unidade.md`.

## 8. Pendências abertas

Resumo; o texto completo e a numeração estão em `pendencias.md`.
- Antes de fabricar: teste com o hidrômetro, fixação do sensor, consumo na bateria, comprimento do cabo, wake por nível nos 9 pinos, leitura da bateria (1 a 6).
- Roteamento e tamanho da placa (7, 8); pinagens do DMG2305UX e AP7361C-33E, pinos de boot, posição do U.FL, rotação, LCSC, furo de 0,2 mm, polyfuse (13, 16, 22 a 26).
- Queda no resistor de 10 Ω: o sensor recebe cerca de 2,4 V; medir e, se ficar justo, trocar por 4,7 Ω (27a).
- Decisões: regra de correção pelo mostrador (9), fator padrão até calibrar (10), água da calibração (11), senha padrão do AP (12), entradas USB-C e borne em paralelo (19).
- Ferramentas: gcc para `pio test -e native` (27), esquemático KiCad (28), NTP (29), biblioteca comum (31).
- Custo por ponto sem cotação (relatório, item 7 de "O que precisa de você").
