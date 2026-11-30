# Consolidação: dispositivos IoT × projeto da rede × PRD do sistema

Data: 30/11/2026 (noite). Para revisar com o usuário.

Este arquivo junta os projetos de `iot/` com o que já tinha sido decidido em outra conversa (sessão "MikroTik hAP lite load balance e hotspot", de 25/11/2026) e registrado em dois documentos:
- **Projeto da Rede: Fibra + Starlink**: https://claude.ai/artifact/1WmzFEMQBDGRLVt3JcvVsg
- **PRD: Sistema MoronaVila integrado à rede**: https://claude.ai/artifact/9Pp2seDR39VHpSkzbnvsEU

O que foi lido: do documento da rede, a aba principal, "Recursos e requisitos" e "Regulamento (proposta)" inteiras, e a aba "Integração com o sistema" só nos trechos sobre dispositivos, energia e VLAN. A aba "Instalação passo a passo" não foi lida. O PRD foi lido inteiro.

## 1. O que já estava decidido e muda os projetos de `iot/`

| Tema | Decisão anterior (rede / PRD) | Efeito nos projetos |
|---|---|---|
| Rede | VLANs 10 administração, 20 moradores, **40 IoT/Segurança**, 50 visitantes. Roteador OpenWrt num laptop, balanceando fibra e Starlink | Todos os dispositivos de `iot/` entram na VLAN 40 |
| VLAN 40 sem internet | A VLAN 40 vira "Segurança": câmeras, terminal e servidor local. Sai a liberação para a internet; **só o servidor local sai**, e só para o domínio do sistema | Os ESP32 **não falam direto com a VPS**. O broker MQTT passa a rodar no servidor local, que repassa ao sistema (ver seção 2) |
| Servidor local de segurança | Mini PC (Intel, 16 GB, SSD + HD 4 TB) no inversor do banco de baterias. Roda gravador (Frigate), reconhecimento e o **agente local**, que só faz conexões de saída | Lugar natural para o broker MQTT, o serviço de ingestão e o `servico-reconhecimento` |
| Switch PoE+ gerenciável | Obrigatório a partir das câmeras: VLAN por porta, 120 W ou mais de PoE, no banco de baterias | Alimenta as câmeras do corredor (acesso facial) e das áreas comuns |
| SSID de IoT | SSID `CAMERAS` (VLAN 40, só 2,4 GHz) **existe só no AP Positivo 2 (área externa)** | Medidores no 3º andar, quadro elétrico e corredor dependem do AP 1. **Pendência:** ligar o SSID de IoT também no AP 1, ou conferir cobertura do AP 2 |
| Controle por MAC | Modo `lista_branca`: antes de ligar, cadastrar todos os equipamentos fixos. O bloqueio e a lista branca **só afetam a internet**. A aba de recursos prevê `devices` do tipo "Infraestrutura" com `resident_id` opcional; o PRD, ao contrário, exige exatamente um dono (morador ou visitante) | Como a VLAN 40 não sai para a internet, os ESP32 provavelmente nem precisam entrar na lista branca. As placas ficam em `iot_devices` (metadados: firmware, último contato). Se for preciso registrá-las em `devices`, o PRD precisa aceitar "no máximo um dono, nenhum para Infraestrutura" |
| Energia da rede | Banco 12 V LiFePO4 de 100 Ah sempre ligado (ONU, APs Positivo, RB750GL, laptop); quedas de até 1 h hoje | Placas no rack podem sair direto do banco 12 V |
| Mini no-breaks | Hoje previstos modelos prontos **QNB02P** (9 V/12 V, cerca de 7 Wh), apontados no documento como o ponto mais fraco: perdem capacidade e não avisam quando enfraquecem | O projeto `nobreak-ap` resolve exatamente isso: LiFePO4, monitorado, autonomia de cerca de 3 h. Substitui os QNB02P |
| Unidades | O PRD modela uma tabela `units` (`preco_1`, `preco_2`) e `residents.unit_id`/`papel`. A migração de fase 1 já escrita (`20261125_fase1_01_...sql`) seguiu outro caminho: `rooms` é a unidade, com `price_one`/`price_two`, e `residents.unit_role` = `principal` ou `segundo`. **PRD e migração divergem**; aqui se segue a migração, que é o código real | O "titular do quarto" de `medicao-por-unidade.md` **é o residente principal** (`unit_role`). Não criar `room_titulares` nem `rooms.titular_resident_id`. `invoices` deve usar `room_id` (não `unit_id`) enquanto a divergência existir. Schema: o que o diagnóstico da fase 1 definir (`public` ou `custom_moronavila`) |
| Fatura | Uma fatura por unidade por mês no Asaas, em nome do principal, gerada no dia 1, vencimento no 5º dia útil, com itens (`invoices` e `invoice_items`: aluguel, ajuste, multa, dano, caução) | Energia, água e rateio das áreas compartilhadas viram **itens da mesma fatura** (`invoice_items` com tipos novos), em vez de uma fatura de consumo separada |
| Sensores previstos pelas regras | Sensores de ruído (regra 6, limite em dB), fumaça e vapor (regra 2), tomada inteligente na máquina de lavar (regra 3) | Candidatos a novos projetos em `iot/` (seção 4) |
| Câmeras internas | Câmeras IP PoE 4 MP nas áreas comuns, gravadas e reconhecidas no servidor local (Frigate) | O acesso facial usa o mesmo tipo de câmera e o mesmo gravador (seção 3.1) |

## 2. Arquitetura de rede dos dispositivos, revisada

```
ESP32 (VLAN 40, Wi-Fi IoT ou cabo) ──MQTT──► broker no servidor local de segurança (VLAN 40)
                                                │  ├─ lógica local que não pode depender da internet (bombas)
                                                │  └─ agente local ──HTTPS──► sistema na VPS ──► Supabase ──► app
                                                │                     ◄── GET /api/iot/comandos (a cada ~30 s) ──
                                                └─ comandos publicados no tópico `cmd` de cada placa
```

- O broker vai para o servidor local (Docker), não para a VPS. Os dispositivos continuam só fazendo conexões de saída, agora dentro da casa.
- O agente local, que o PRD já prevê, ganha mais uma função: repassar leituras de energia, água, nível e nobreak ao sistema. Rota sugerida no mesmo padrão do PRD: `POST /api/iot/leituras` com `IOT_AGENT_TOKEN`.
- **Comandos do sistema para os dispositivos** (bomba manual, OTA, teste de autonomia do nobreak): como nada na casa recebe conexão da nuvem, o agente **consulta** `GET /api/iot/comandos` a cada ~30 s e publica no tópico `cmd` da placa. Latência de até ~1 min; as proteções das bombas continuam locais e não dependem disso.
- Persistência: o Mosquitto só guarda mensagens para assinante com sessão persistente e QoS 1. O agente assina com sessão persistente e QoS 1 e mantém fila própria em disco enquanto a VPS estiver fora.
- MQTT dentro da VLAN 40: porta 1883 com usuário e senha por placa, sem TLS (a rede é fechada e o TLS pesa no ESP32). TLS só no trecho agente → VPS (HTTPS).
- Com a internet fora, as leituras ficam no agente; a lógica das bombas continua funcionando (é local, entre as placas, por ESP-NOW). **Cuidado:** em modo estação o ESP-NOW segue o canal do AP; se as duas placas de bombas ficarem em APs diferentes (AP 1 no canal 1, AP 2 no canal 11), o elo cai. As duas devem ficar no mesmo AP/canal, o que entra no teste de alcance.
- Página de cada placa: mDNS (`.local`) não atravessa VLAN. Usar reserva de DHCP e nome no dnsmasq do roteador (por exemplo `medidor-energia-1.casa`), abrir no firewall a VLAN 10 → 40 na porta 80 e reservar um IP fixo para o servidor local/broker no plano da VLAN 40.

**Ordem e solução provisória.** Essa arquitetura só existe depois da etapa 5 da rede e da fase 5 do PRD (switch PoE, servidor local, agente). Hoje a VLAN 40 ainda tem saída para a internet. Até lá:
- os dispositivos usam um broker provisório (o mesmo Mosquitto em Docker, num PC fixo da casa ou no próprio servidor quando chegar) e um agente simples que repassa à VPS;
- a migration de `invoice_items` com os tipos de consumo só entra depois da fase 2 do PRD (cobrança), que cria `invoices`;
- antes disso, as leituras já podem ser gravadas e mostradas no app, sem gerar cobrança.

## 3. Decisões tomadas depois da consolidação

As quatro divergências foram decididas pelo usuário na manhã seguinte à consolidação.

**3.1 Acesso facial: câmeras IP PoE ao longo do corredor.**
- Nada de terminal na porta nem de placa própria. A fechadura continua com a tag dos residentes.
- O corredor de acesso é longo (passa pelo jardim e pela lateral da casa), então as câmeras ficam em vários pontos: proposta de **4 câmeras, 2 por sentido**. Duas câmeras do mesmo sentido reconhecendo a mesma pessoa em até 60 s confirmam a passagem; a ordem em que elas veem a pessoa confirma o sentido.
- Reconhecimento no gravador (Frigate) do servidor local; o agente envia `access_events` ao sistema. Residentes e visitantes cadastrados são reconhecidos a partir da foto tirada no app (PRD, RF-50/51).
- Consequência: visitante fora do dia agendado não é barrado na porta (quem abre é a tag); o sistema registra e alerta o administrador e o residente principal. O RF-44 do PRD passa a ser cumprido por alerta e multa.
- A versão com placas ESP32-S3 foi para `acesso-facial/docs/descartado/`. Detalhes em `acesso-facial/docs/requisitos.md`.

**3.2 Cobrança do consumo efetivo, fechada no último dia do mês.**
- O consumo não segue mais a data de leitura da concessionária. O mês vai do dia 1 ao último dia; à meia-noite do último dia o sistema registra o total de cada ponto.
- Valor = consumo do mês × tarifa vigente (R$/kWh e R$/m³ da conta mais recente da concessionária, cadastrados pelo administrador como parâmetro).
- O consumo entra como item na fatura mensal da unidade gerada no dia 1 (vencimento no 5º dia útil), como o PRD já define. Uma fatura e um PIX por unidade.
- A conta da concessionária só atualiza a tarifa. A diferença entre o que a casa paga e o que é cobrado das unidades fica com a administração.
- Banco: `utility_tariffs` e `utility_closings` no lugar de `utility_cycles`. Detalhes em `_comum/medicao-por-unidade.md`.

**3.3 Unidades individuais, tudo cobrado do principal, taxa de limpeza por pessoa.**
- Toda unidade é individual, com um residente principal que recebe todas as cobranças: aluguel, multas, energia, água e taxa de limpeza. Continua valendo até 2 pessoas por unidade.
- **Mudança na taxa de limpeza:** como ela cobre as áreas compartilhadas, passa a ser cobrada **por pessoa cadastrada na unidade**. Unidade com 2 residentes paga 2 taxas, ambas na fatura do principal. No banco, item `limpeza` em `invoice_items`, um por pessoa. O valor já existe nos cadastros (`rooms.cleaning_fee` e `residents.cleaning_fee`); a regra passa a ser valor × número de residentes ativos.
- Isso muda o PRD (fase 2, cobrança) e o regulamento (valores e condições de entrada), que ainda não citam a taxa de limpeza por pessoa.
- Quem entra no meio do mês paga a taxa de limpeza do **mês inteiro**, sem proporcional (decidido pelo usuário).

**3.4 Câmeras PoE com energia concentrada.**
- Todas as câmeras (corredor e áreas comuns) são PoE, alimentadas pelo switch PoE+ do rack, que fica no banco de baterias da rede ou num no-break próprio do rack. Nenhuma câmera precisa de fonte ou no-break no local.
- Cabo de até 100 m do switch à câmera; ponto mais longe do corredor precisa de extensor PoE ou switch PoE intermediário.
- O orçamento PoE do switch (120 W ou mais, no projeto da rede) cobre as 4 câmeras do corredor (~30 W) mais as das áreas comuns; recalcular quando a quantidade de câmeras internas for definida.

## 4. Possíveis projetos novos (vindos das regras)

| Projeto | Regra | O que mede | Observação |
|---|---|---|---|
| Sensor de ruído | 6 (silêncio) | nível sonoro em dB nas áreas comuns | o regulamento ainda tem o limite em dB como [definir] |
| Sensor de fumaça e vapor | 2 (fumo) | fumaça e vapor de cigarro eletrônico onde a câmera não alcança | |
| Tomada da lavanderia | 3 (lavanderia) | cada ciclo da máquina, comparado com a agenda do app | pode ser uma tomada comercial com API local, ou a placa de energia com 1 canal |

Nenhum deles foi criado; ficam para quando você quiser.

## 5. O que foi alterado nos documentos de `iot/` nesta consolidação

- `_comum/medicao-por-unidade.md`: "titular" passa a ser o residente principal (`residents.unit_role`); cobrança vira itens da fatura mensal da unidade (`invoice_items`); rede passa pelo broker no servidor local.
- `nobreak-ap/docs/requisitos.md`: contexto da rede (substitui os QNB02P; APs Positivo ficam no banco de baterias; cargas reais do documento da rede).
- `caixas-nivel/docs/requisitos.md`: dispositivos na VLAN 40, broker local.
- `acesso-facial`: refeito com câmeras IP PoE ao longo do corredor (3.1); placa ESP32-S3 descartada.
- `ROTEIRO-AUTONOMO.md`: acesso facial suspenso; migrações alinhadas com o PRD; leitura obrigatória deste arquivo antes de executar.
- `README.md` e `infra/mosquitto/README.md`: broker no servidor local; placas corrigidas na tabela.
- `acesso-facial/docs/requisitos.md`, `README.md` e `diagrama-blocos.svg`: fluxo pelo servidor local e agente, nomes de tabela do PRD.
- `energia/README.md`, `energia/docs/projeto-placa.md`, `agua-consumo/README.md`, `caixas-nivel/README.md`, `_comum/kicad-lib/README.md`: nomes de placa, PZEM-016, MQTT sem TLS dentro da VLAN 40.

Revisão independente feita na mesma noite; os achados foram aplicados. Fica sem checagem a aba "Instalação passo a passo" do documento da rede, que não foi lida.
