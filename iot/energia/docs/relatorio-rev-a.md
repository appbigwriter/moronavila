# Relatório da revisão A: medidor de energia

Execução autônoma em 30/11/2026, branch `iot/energia-rev-a` (sem push). Pendências em [pendencias.md](pendencias.md): seção A para o disjuntor Aitek, itens numerados 1 a 28 para a placa própria e o banco.

## Mudança de rumo: disjuntor Aitek Alpha-705

No fim do dia o usuário decidiu medir com disjuntores inteligentes prontos, o Aitek Alpha-705 (63 A, trilho DIN, Wi-Fi, app Tuya), um por circuito. O que mudou:

- A placa própria (etapas 1 a 5 abaixo) foi movida, sem alteração, para `../alternativa-placa-propria/`. Ela volta a valer se o Alpha-705 não servir: precisão ruim, leitura local impossível ou chuveiro em 220 V bifásico (o Alpha-705 só aceita fase + neutro). Os caminhos `hardware/` e `firmware/` citados abaixo ficam dentro dessa pasta.
- `requisitos.md` e `../README.md` foram reescritos para o Alpha-705: um por circuito (de 13 a 27 aparelhos), ligação fase + neutro, proteções ajustadas no app para 127 V antes de ligar a carga, Wi-Fi dentro do quadro, corte remoto proibido para suspender residente.
- Novo serviço `../integracao-tuya/` (Python, para o servidor local): lê cada disjuntor pela rede local com `tinytuya`, soma o total por canal com as mesmas regras de reset da placa e da migração, guarda a fila em disco (7 dias por medidor) e publica no mesmo contrato MQTT. Só lê. Os DPs do Alpha-705 não são conhecidos: ficaram em branco no `config.exemplo.toml`, marcados "a confirmar com o aparelho", e o serviço não inicia sem eles.
- `rede-tuya.md`: os aparelhos precisam da nuvem Tuya para parear e gerar a chave local, e a VLAN 40 não tem internet. Proposta: liberar a internet só para os disjuntores por algumas horas, parear, extrair as chaves com o `tinytuya wizard` e bloquear de novo. Decisão do usuário.
- A migração comum de medição (etapa 6) continua valendo como está.

Antes de comprar os demais aparelhos, testar 1 na bancada (pendência A1).

## Resumo das verificações

| Verificação | Resultado |
|---|---|
| ERC do SKiDL | 0 erros, 0 avisos |
| ERC do KiCad (`kicad-cli sch erc`) | 0 erros; 46 avisos `lib_symbol_mismatch` (cópias dos símbolos gravadas pelo gerador diferem na forma das da biblioteca) |
| DRC do KiCad (`kicad-cli pcb drc`) | 0 erros, 0 ligações não roteadas; 66 avisos de serigrafia |
| Isolação de 6 mm | cobre da rede termina em x = 17,7 mm; trilhas da lógica começam em x = 24,9 mm; GND a partir de x = 24 mm |
| `pio run` (esp32-c3) | compila, sem nenhum aviso; RAM 12 %, flash 83 % |
| `pio test -e native` | **não rodou**: não há g++ no Windows. Lógica e testes compilam sem aviso (`-Wall -Wextra`) no g++ do RISC-V, só sintaxe |
| `pytest` do serviço Tuya | 22 testes passaram (respostas do aparelho simuladas, com DPs fictícios); venv em `../integracao-tuya/.venv` |
| Migração SQL | não aplicada no Supabase. Testada num Postgres 16 descartável em Docker local: roda duas vezes sem erro e o cenário de fechamento deu os valores esperados |

## Etapa 1: circuito em SKiDL

`hardware/energia.py` gera `energia.net`. Os 18 símbolos e os 16 footprints usados foram conferidos um a um na biblioteca do KiCad 10.0.8. O SM712 citado no projeto não existe lá; ficaram dois SMAJ6.5CA (pendência 6). Fusível de PCB em vez de porta-fusível 5×20, por espaço (pendência 5). Os furos de fixação saíram (pendência 4).

## Etapa 2: esquemático e ERC

O modo normal do gerador (schematizer), que desenha fios, travou na primeira tentativa e não terminou em 30 min na segunda. O esquemático em `hardware/sch/` foi gerado no modo de rótulos: cada pino tem o rótulo da rede, sem fios desenhados. A conectividade é a mesma da netlist e o ERC do KiCad roda sobre ele. Para o ERC, o script acrescenta os PWR_FLAG só no esquemático.

## Etapa 3: placa

`hardware/gerar_pcb.py` cria a placa de 60 × 45 mm com cada peça numa posição fixa: área da rede à esquerda (borne, fusível, varistor, entrada do HLK-PM01), faixa de 6 mm sem cobre com recorte de 1,5 mm sob o HLK-PM01, área proibida sob o corpo do HLK-PM01 do lado da lógica, módulo ESP32 com o U.FL na borda de cima, USB-C na borda de cima, borne RS485 com os TVS na borda de baixo, GND nas duas faces só do lado da lógica. As regras de isolação estão em `energia.kicad_dru` (6 mm rede-lógica, 2 mm entre condutores da rede, 2 mm da rede à borda); um teste com 25 mm no lugar de 6 mm confirmou que o DRC aplica a regra.

Roteamento: `hardware/rotear.py` exporta o DSN, o Freerouting 2.6.0 roteia e o script importa o SES. O neutro não cabia entre o fusível e o varistor com 2 mm de folga; os pinos do borne foram trocados (pendência 8) e o neutro foi desenhado pelo script. Resultado: 0 erros, nada sem rotear.

## Etapa 4: fabricação

Em `hardware/fabricacao/rev-a/`: BOM e CPL no formato da JLCPCB, Gerbers e furação em `gerber/`. Só 5 códigos LCSC foram confirmados (pendência 11). Peças THT (bornes, fusível, varistor, HLK-PM01) ficam fora do CPL, para solda à mão. Nada foi enviado a fabricante.

## Etapa 5: firmware

Em `firmware/`. Lógica pura em `lib/medidor_logica` (quadros Modbus e conversão dos registros, total acumulado com tratamento de reset e de salto impossível, fila circular de 7 dias, hora de Brasília, mapa canal → endereço), com 21 testes Unity. Partes do ESP32 em `lib/medidor_esp`: configuração na NVS, estado e fila no LittleFS, barramento RS485, página local com senha, `/api/leituras`, modo instalação para gravar o endereço de um PZEM, AP com portal cativo no primeiro uso (ou segurando BOOT 5 s). Leitura a cada 10 s, registro e envio MQTT a cada 5 min, mais um envio ao ligar e outro ao reconectar. A `MoronaIoT` não foi usada nem alterada (pendência 15).

## Etapa 6: integração

`supabase/migrations/20261201_iot_energia.sql`, a migração comum de medição (a de água vai depender dela): tabelas `iot_devices`, `iot_meter_points`, `iot_readings`, `utility_tariffs`, `utility_closings` e `utility_shared_allocations`; funções de leitura num instante (interpolada, marcada como estimada se a placa ficou mais de 15 min sem enviar em volta da meia-noite), consumo do período sem consumo negativo quando o total recomeça, e `mv_fechar_mes()`, que fecha o mês e faz o rateio das áreas compartilhadas por quarto ocupado, com peso pelos dias ocupados; a view `utility_invoice_preview` para o administrador revisar; RLS. Os tipos `energia`, `agua`, `rateio_areas` e `limpeza` em `invoice_items` só entram se a tabela existir. O contrato MQTT e o esboço do agente de ingestão estão em [integracao.md](integracao.md).

Teste no Postgres descartável (novembro/2026): quarto com 150,030 kWh (leitura interpolada nas duas pontas, não estimado); quarto com troca de placa no meio do mês, 60 kWh; áreas compartilhadas sem leitura depois da meia-noite, 300 kWh estimado, rateado em 200 e 100 kWh entre um quarto ocupado o mês todo e outro ocupado a partir do dia 16.

## O que precisa de bancada (placa própria)

- Gravar o firmware numa placa ESP32-C3 e conferir AP, página, `/api/leituras` e MQTT com o broker da casa.
- Ligar um PZEM-016 e conferir o mapa de registros e a troca de endereço (pendências 1 e 2).
- Medir um circuito conhecido (chuveiro, por exemplo) e comparar o kWh com outra referência.
- Desligar a placa com o PZEM ligado e ver se o consumo do intervalo é somado ao religar.

## O que precisa de decisão do usuário

Disjuntor Aitek: pendências A1 (teste de bancada), A2 (DPs), A3 (rede e chaves locais) e A6 (levantamento dos circuitos). Banco: 21, 22 e 23. Placa própria, se voltar a ser usada: 3, 4, 11, 12, 14, 16 e 17.

## Rodada de 01/12/2026 (autônoma, sem bancada)

- `../../infra/agente-ingestao/` (US-26, `014e9eb`): núcleo do agente local de ingestão, compartilhado com a água. Converte telemetria, estado e alerta no formato da rota `POST /api/iot/leituras`, guarda em disco quando a VPS está fora, avisa placa sem contato por mais de 1 hora. 15 testes `pytest` passam. Não foi rodado contra broker nem VPS, e a rota e o banco ainda não existem: a US-19 continua `todo`.
- `guia-instalacao.md` (US-27, `d86c31c`): roteiro por aparelho e tabela de sintomas, só com o que já estava documentado. Itens de bancada marcados "a confirmar".
- Não feito, por depender de decisão, bancada ou aplicação em banco: US-17, US-18, US-20 a US-25. As stories da placa própria (US-08, US-09, US-12, US-13) só valem se o Alpha-705 não servir.
