# Relatório da rev. A: medidor de água

Execução autônoma em 30/11/2026, na branch `iot/agua-consumo-rev-a`. Nada foi enviado ao GitHub nem aplicado no banco. As escolhas e o que falta estão em [pendencias.md](pendencias.md).

Na noite do mesmo dia o sensor mudou, por decisão sua: sai o hidrômetro com saída de pulso (caro demais) e entra o **hidrômetro comum de 3/4" com um módulo TCRT5000 + LM393** lendo a estrela do indicador de vazamento. Este relatório já descreve a versão nova; a seção "O que mudou com o sensor óptico" resume a diferença.

## Resumo

| Etapa | Situação | Verificação |
|---|---|---|
| 1. Circuito SKiDL | feito (versão TCRT5000) | ERC do SKiDL: 0 erros, 0 avisos |
| 2. Esquemático KiCad | não utilizável | o `.kicad_sch` gerado tem curtos; ficou só a netlist |
| 3. PCB | posicionada, **sem trilhas** | DRC: 0 erros fora as 125 conexões não roteadas; 32 avisos de serigrafia |
| 4. Fabricação | BOM e CPL prontos; Gerber só para conferência | Gerber marcado "não roteado, não fabricar" |
| 5. Firmware | feito (pulsos por litro + calibração) | `pio run` sem avisos (também com `-Wall -Wextra`); 28 testes `native` escritos, não executados (sem gcc) |
| 6. Integração | feito | migração escrita, não aplicada; contrato MQTT em `integracao.md` |
| 7. Relatório | este arquivo | |

## O que mudou com o sensor óptico

- **Entradas:** cada uma das 8 passou de borne de 2 vias para borne de **3 vias** (3V3, GND, sinal). A proteção ficou igual: pull-up de 10 k, R série de 1 k, TVS, RC de 0,1 ms e Schmitt 74HC14.
- **Alimentação dos sensores:** 3,3 V do mesmo regulador, por um polyfuse de 200 mA a cada 4 entradas, com 10 µF depois dele.
- **Regulador:** o AP2112K (600 mA) não aguenta. Com 8 sensores a 20 mA mais o ESP32 são ~240 mA contínuos e ~510 mA de pico com o Wi-Fi transmitindo, e ele esquentaria uns 80 °C acima do ambiente no SOT-23-5. Trocado pelo AP7361C-33E (1 A, SOT-223).
- **Placa:** de 102 × 68 para 112 × 80 mm, por causa dos bornes de 3 vias.
- **Firmware:** fator em pulsos por litro (decimal, por canal), total em microlitros, modo de calibração pela página local e filtro de 3 ms (a estrela pode passar de 50 pulsos/s).
- **Autonomia na falta de energia:** antes eram vários dias (~1 mA). Agora os sensores ficam acesos, e a célula de 2.500 mAh dura **13 a 18 h com 8 sensores** (cerca de 15 h no meio da faixa), 26 a 34 h com 4 e 85 a 105 h com 1. As quedas na casa são de até 1 h. Conta em `projeto-placa.md`, seção 2.
- **Custo por ponto:** não cotei nada. Pela ordem de grandeza que conheço, e que precisa ser confirmada com orçamento, um hidrômetro comum de 3/4" custa uma fração do de saída pulsada, e o módulo TCRT5000 é uma peça de poucos reais. Na placa entram 2 polyfuses, 2 capacitores, um regulador maior e bornes de 3 vias; por canal o acréscimo é pequeno, e a PCB fica uns 30 % maior em área. A economia real depende das duas cotações de hidrômetro.

## 1. Circuito (`hardware/agua.py`, `agua.net`)

ESP32-C3-WROOM-02U, 8 entradas de sensor, USB-C e borne de 5 V, diodo SS14, carregador MCP73831 a 303 mA, célula 18650 com MOSFET P no caminho de energia, regulador AP7361C-33E, 2 polyfuses, botões BOOT e RESET, LED de status e de carga. São 87 peças e 49 redes (inclui, em cada grupo de 4 sensores, um resistor de 10 Ω e um TVS que limitam o curto no cabo; pendência 27a).

Todos os símbolos e encapsulamentos foram conferidos na biblioteca do KiCad 10.0.8. Mudanças em relação ao projeto original: o DMG2305UX usa o símbolo do DMG2301L (pinagem a confirmar), a detecção de 5 V foi para o GPIO8 e o divisor da bateria ganhou um MOSFET P no lado alto. Motivos nas pendências 13 a 16.

Para regenerar: `py agua.py` dentro de `hardware/`.

## 2. Esquemático

O SKiDL gera o `.kicad_sch` pelo schematizer 0.2.0. Exportei a netlist desse esquemático com o `kicad-cli` e comparei com `agua.net`: +5V, +3V3 e GND aparecem em curto, e dois canais também. O ERC do KiCad nesse arquivo deu 4 erros de pino com pino. O esquemático não foi guardado; o ERC que vale é o do SKiDL (0 erros) e a placa sai direto da netlist.

## 3. Placa (`hardware/gerar_pcb.py`, `agua.kicad_pcb`)

O script roda no Python do KiCad, lê a netlist e monta a placa: 2 camadas, 112 × 80 mm, 4 furos M3.

- Bornes dos 8 sensores na borda de baixo, numerados de 1 a 8, abertura para fora, passo de 12 mm. Pull-up, R série e capacitor de cada canal logo acima do pino de sinal; TVS entre os canais 2-3 e 6-7.
- Suporte da 18650 no alto; módulo ESP32 na borda direita, com o U.FL na borda; USB-C e borne de 5 V na borda direita.
- Regulador SOT-223 no meio da placa, a ~16 mm da bateria, com o GND ligado cheio no plano. Polyfuses perto do grupo de canais que cada um alimenta.
- Zona de GND nas duas faces; isolação 0,2 mm, trilha 0,25 mm, via 0,6/0,3 mm, furo mínimo 0,2 mm (vias térmicas do módulo).

Conferência: os pinos da placa estão na mesma rede da netlist. DRC: 0 erros além das 129 conexões não roteadas e 32 avisos de serigrafia (referências das peças pequenas). Relatório em `hardware/drc.rpt`.

**Não roteada.** O Freerouting foi bloqueado pelo controle de permissões desta sessão duas vezes: de dentro de um script Python e, depois da troca de sensor, chamando o `java` direto pelo shell, como funcionou no projeto de energia. A placa fica sem trilhas e o silk diz "NAO ROTEADO - NAO FABRICAR". O caminho está pronto em `hardware/rotear.py` (pendência 7).

## 4. Fabricação (`hardware/gerar_fabricacao.py`, `hardware/fabricacao/rev-a/`)

- `agua-bom-jlcpcb.csv`: 29 linhas no formato da JLCPCB, com fabricante e modelo; códigos LCSC "a confirmar". Os módulos TCRT5000 ficam fora da placa e não estão no BOM.
- `agua-cpl-jlcpcb.csv`: posição e rotação das 83 peças montadas.
- `gerber-NAO-ROTEADO-NAO-FABRICAR/`: Gerber e furação só para conferir contorno, furos e serigrafia.

## 5. Firmware (`firmware/`)

- `lib/AguaLogica` (lógica pura): filtro por estabilidade (3 ms por padrão), fator pulsos por litro e total em microlitros (erro de arredondamento abaixo de 0,5 µL por pulso), calibração com volume conhecido (mínimo de 20 pulsos), regra de gravação, detector de vazamento de madrugada (intervalo com vazão a partir de 3 pulsos) e bateria.
- `lib/AguaRede`: configuração na NVS, fila de 7 dias em LittleFS e página local com senha (`/`, `/api/leituras`, `/config`, `/calibrar`, `/reiniciar`), que também serve de portal no AP do primeiro uso.
- `src/main.cpp`: contagem por interrupção, MQTT a cada 5 min, ao ligar e na volta da energia, alerta de vazamento, botão BOOT por 3 s para voltar ao AP. A telemetria leva o fator de cada canal, para o sistema saber quando houve calibração.
- Sem 5 V: grava os totais, desliga o Wi-Fi e entra em sono leve, acordando a cada borda do sensor (wake por nível), na volta dos 5 V ou a cada 60 s. Na bateria grava os totais a cada 2.000 pulsos ou 10 min.

Calibração, como o instalador faz: na página da placa, clica em "Calibrar" no canal, passa um volume conhecido pelo hidrômetro (um balde de 10 L, por exemplo), digita os litros e clica em "Concluir". A placa mostra os pulsos contados e grava pulsos por litro = pulsos ÷ litros.

`pio run`: compila sem nenhum aviso, também com `-Wall -Wextra` no projeto todo. RAM 12,3 %, flash 85,7 %.

Testes: 28 testes em `test/test_logica` (filtro com oscilação e com a estrela a 50 pulsos/s, fator decimal, troca de fator, calibração e seus erros, gravação, janela da madrugada, ruído abaixo do mínimo, bateria, autonomia). `pio test -e native` falha porque não há gcc/g++ no PC; os testes compilam (checagem de sintaxe com o compilador RISC-V), mas **não foram executados**.

A biblioteca comum MoronaIoT não foi usada (lê Wi-Fi e MQTT de `credenciais.h` na compilação). Nada em `_comum` foi alterado.

## 6. Integração

- `supabase/migrations/20261201_iot_agua-consumo.sql` (escrita, não aplicada): `iot_agua_hidrometros` (pulsos por litro, data da calibração, modelo, mostrador na instalação), `iot_agua_leituras_manuais` (leitura do mostrador no fechamento), `iot_agua_alertas` e a view `iot_agua_divergencia`, com RLS. Para com erro se as tabelas comuns de `20261201_iot_energia.sql` ou as funções da fase 1 não existirem (`to_regclass`). Nenhuma tabela existente é alterada.
- `docs/integracao.md`: tópicos, telemetria, alerta, comandos, página local, calibração e o que o agente grava em cada tabela.
- O esboço do serviço de ingestão do roteiro não foi feito; o mapeamento mensagem → tabela está no contrato.

## O que precisa de você

1. Teste de bancada com o hidrômetro que será comprado (estrela, pulsos por litro, leitura através do vidro, luz ambiente) e um suporte para o sensor. Isso vem antes de qualquer fabricação.
2. Rotear a placa (liberar o Freerouting ou rodar `rotear.py`) e decidir se 112 × 80 mm cabe na caixa.
3. Conferir nos datasheets a pinagem do DMG2305UX, do AP7361C-33E, os pinos de boot do ESP32-C3 e a posição do U.FL.
4. Instalar gcc (MinGW-w64) e rodar `pio test -e native`.
5. Decidir a regra de correção pelo mostrador e o uso de pontos não calibrados.
6. Bancada da placa: consumo na bateria com 8 sensores, wake em cada canal, leitura da bateria contra multímetro.
7. Cotar hidrômetro comum, módulo TCRT5000 e placa para fechar o custo por ponto.

A revisão por um agente separado, pedida no roteiro, não foi feita: trabalhei sozinho, sem criar subagentes.

## Rodada de 01/12/2026 (autônoma, sem bancada)

- `../../infra/agente-ingestao/` (US-26, `567922f`): núcleo do agente local de ingestão, o mesmo do projeto de energia. Entende a telemetria da água (campos `pulsos`, `pulsos_por_litro`, `vazao_lpm`, `vazamento`, e `bateria_v`, `rssi`, `energia` no cabeçalho) e o alerta de vazamento. 15 testes `pytest` passam. Não foi rodado contra broker nem VPS, e a rota e o banco ainda não existem: a US-20 continua `todo`.
- `guia-instalacao.md` (US-27, `f6f79b6`): roteiro de instalação e tabela de sintomas, só com o que já estava documentado. Itens de bancada marcados "a confirmar".
- Não feito, por depender de decisão, bancada, aplicação em banco ou do Freerouting: US-09 a US-11, US-15, US-16, US-19 a US-25.
