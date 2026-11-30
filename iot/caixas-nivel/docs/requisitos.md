# Requisitos: Gestor de nível das caixas d'água

Status: rascunho (relato em 30/11/2026, revisado com a caixa de reserva no 3º andar)

## Como a água vai funcionar

```
Concessionária ──┬──► Cisterna A (30.000 L) ──[B2 transferência]──► Cisterna B (10.000 L)
                 │                                                        │
                 │                                                  [B1 recalque, 1 CV]
                 │                                                        ▼  (sobe 10 m)
                 │                          3º andar: caixa R, reserva estratégica (1.000 L)
                 │                                                        │
                 │                                                  [B4 distribuição, ½ CV]
                 │                                                        ▼
                 └──────────────────────────────────────────► 8 caixas de serviço (1.000 L cada)
                                                                          │
                                         saídas por unidade (hidrômetros) ┘ 12 quartos + áreas compartilhadas
B3 (1 CV): reserva de B1 ou B2.
```

- A concessionária abastece as duas cisternas e as 8 caixas de serviço do 3º andar. Quando a pressão da rua é boa, as caixas de serviço enchem sozinhas.
- Uma das 9 caixas de 1.000 L vira a **caixa R, reserva estratégica do 3º andar**. Ela recebe água só das cisternas, pela B1, e não abastece nenhuma unidade diretamente.
- Uma **bomba nova de ½ CV (B4)**, no 3º andar, leva água da caixa R para as 8 caixas de serviço sempre que alguma precisar. Como é só um lance curto no mesmo andar, ½ CV basta.
- As bombas de baixo continuam:
  - **B1 (recalque, 1 CV):** cisterna B → caixa R. Liga quando a R precisa de água.
  - **B2 (transferência, 1 CV):** cisterna A → cisterna B.
  - **B3 (reserva, 1 CV):** entra no lugar de B1 ou B2 quando uma delas falha.
- As caixas ficam a cerca de 10 m acima do térreo. B1 precisa vencer uns 12 a 15 m de altura manométrica, somando a profundidade da cisterna e as perdas no cano.
- Das caixas de serviço saem os ramais de cada unidade, com os hidrômetros do medidor de consumo (`agua-consumo/`).

Vantagem dessa organização: toda decisão rápida (qual caixa está baixa, ligar ou desligar a B4) acontece no próprio 3º andar, perto dos sensores. O único elo de longa distância é "a caixa R precisa de água", que pode esperar alguns minutos sem problema.

## Automação atual e o que muda
Hoje existe uma boia elétrica só na caixa mais alta, ligada direto no contator da B1 por um fio longo, que fica exposto ao sol e resseca. As outras caixas não são observadas.

O que se quer agora:
- ver o nível de todas as caixas;
- saber quais caixas estão baixas e com que frequência a bomba precisa repor;
- ligar as bombas quando for necessário, automaticamente ou pelo aplicativo;
- **nenhum fio entre o 3º andar e as bombas de baixo.**

Sugestão: escolher como caixa R justamente a caixa mais alta, que já tem a boia ligada à B1. Assim, na fase de testes, a boia atual continua enchendo a R como hoje, em paralelo com o sistema novo. Depois de algumas semanas sem falha, o fio da boia é retirado.

## Objetivo
1. Mostrar no aplicativo a faixa de cada uma das 9 caixas (baixa, normal, cheia) e o nível das 2 cisternas (porcentagem e litros).
2. Comandar a B4 no 3º andar para manter as caixas de serviço cheias a partir da R.
3. Comandar B1, B2 e B3 embaixo para manter a R e a cisterna B abastecidas.
4. Proteger a instalação: nenhuma bomba roda com o reservatório de origem vazio, contra linha fechada ou por tempo demais.
5. Confirmar que cada bomba realmente funcionou (corrente do motor), para detectar bomba queimada, travada ou rodando a seco.
6. Avisar o administrador: caixas baixas, R baixa, cisternas baixas, falta d'água da concessionária, falha de bomba, troca para a reserva, sensor sem comunicação.

## Pontos de medição
| Reservatório | Quantidade | Volume | Sensor |
|---|---|---|---|
| Caixas de serviço | 8 | 1.000 L cada | 2 sensores sem contato XKC-Y25 colados por fora (30% e 90%), cabo curto até a placa de cima |
| Caixa R (reserva, 3º andar) | 1 | 1.000 L | 3 sensores XKC-Y25 colados por fora (15%, 60% e 95%) + boia de nível mínimo no contator da B4 |
| Cisterna A | 1 | 30.000 L | transdutor de pressão submersível 4–20 mA, fio curto até a placa de baixo |
| Cisterna B | 1 | 10.000 L | idem |

**Sensor escolhido (30/11/2026): opção A.** Sensor capacitivo sem contato XKC-Y25, colado do lado de fora da caixa. Ele percebe a água através da parede de plástico (até 20 mm de espessura) e dá um sinal liga/desliga: tem água nesta altura ou não. Não fura a caixa, não encosta na água e não sofre com condensação. Custa cerca de R$ 25 cada.

- Caixa de serviço: 2 sensores, um a 30% ("precisa de água") e outro a 90% ("cheia"). Juntos dão três faixas: baixa, normal, cheia.
- Caixa R: 3 sensores, a 15% ("mínimo", B4 não pode puxar), 60% ("pedir água à B1") e 95% ("cheia").
- Cada sensor tem um cabo de 3 vias até a placa de cima, no mesmo andar, dentro de eletroduto com proteção UV. São 19 sensores no total.
- Ajuste: para mudar a altura de um ponto, basta descolar o sensor e colar em outra altura.
- Como o sinal é liga/desliga, o sistema mostra a faixa de cada caixa (baixa, normal, cheia), não o nível exato em litros. Não há consumo em litros por caixa; o consumo por unidade continua vindo dos hidrômetros.

Algumas caixas de serviço são interligadas, mas o projeto trata todas como independentes, cada uma com seu sensor. As interligadas vão mostrar o mesmo nível. O sistema guarda qual caixa abastece quais unidades, para avisar quem fica sem água.

Nas cisternas, o transdutor de pressão mede o nível contínuo, então o sistema mostra a porcentagem e os litros delas.

## Sensor das caixas: opções avaliadas
Para ligar e desligar bomba não é preciso saber o nível centímetro a centímetro. Basta saber em que faixa cada caixa está: **precisa de água**, **normal** ou **cheia**. Dois pontos por caixa resolvem.

| Opção | Por caixa | Custo por caixa (aprox.) | Fios | Observação |
|---|---|---|---|---|
| **A. Sensor sem contato colado do lado de fora + fio curto até a placa de cima** (recomendada) | 2 sensores capacitivos XKC-Y25, colados na parede da caixa na altura de 30% e 90% | R$ 50 | cabo curto de cada caixa até a placa da B4, dentro de eletroduto com proteção UV, só no 3º andar | não fura a caixa, não encosta na água, não sofre com condensação; ajuste de altura é só descolar e colar |
| B. Boias magnéticas + fio curto | 2 boias reed (tipo chave de nível horizontal ou vertical) | R$ 25 | igual à A | mais barata; precisa furar a caixa ou pendurar pela tampa |
| C. Sem fio por caixa | 2 boias ou 2 XKC-Y25 + ESP32-C3 pequeno + bateria + painel solar | R$ 90 a 120 | nenhum | sem fio nenhum, mas cada caixa vira um pequeno aparelho com bateria |

Nas opções A e B não há fio longo: os cabos vão só de cada caixa até a placa de cima, no mesmo andar, poucos metros, protegidos em eletroduto. O fio longo que resseca (do 3º andar até as bombas de baixo) continua eliminado, porque esse trecho vai por rádio.

O que se perde em relação a um sensor de nível contínuo: o consumo de cada caixa em litros por hora. O consumo por unidade continua vindo dos hidrômetros das saídas, que é o que entra na fatura.

## Lógica das bombas (proposta)

**B4, distribuição no 3º andar (caixa R → caixas de serviço)**
- Liga quando qualquer caixa de serviço fica abaixo do sensor de 30% por mais de 15 min (a rua não está repondo) **e** a R está acima do sensor de 15%.
- Desliga quando todas as caixas de serviço chegam ao sensor de 90%, quando a R fica abaixo do sensor de 15%, ou depois de 30 min ligada.
- Cada caixa de serviço tem torneira de boia mecânica na entrada: as que enchem primeiro fecham sozinhas. Um pressostato na saída da B4 desliga a bomba se todas fecharem.
- Qualquer sensor de caixa pode pedir a B4. Ela fica no 3º andar, perto da R e das caixas, com fios curtos.

**B1, recalque (cisterna B → caixa R)**
- Liga quando a R fica abaixo do sensor de 60% **e** a cisterna B está acima de 15%.
- Desliga quando a R chega ao sensor de 95%, quando a cisterna B chega a 10%, ou depois de 20 min ligada (encher 1.000 L com 1 CV leva poucos minutos; passar muito disso indica problema).
- A placa de baixo recebe o nível da R por rádio. Se ficar mais de 10 min sem notícia, não liga a B1 sozinha e avisa o administrador. Na fase de testes, a boia atual continua como reserva.

**B2, transferência (cisterna A → cisterna B)**
- Liga quando a cisterna B cai abaixo de 50% e a A está acima de 15%.
- Desliga quando a B chega a 95%, a A chega a 10%, ou depois de um tempo máximo.
- Não liga junto com B1 se o circuito elétrico não aguentar as duas partidas (confirmar).

**B3, reserva**
- Se B1 ou B2 receber o comando e a corrente não aparecer, ou ficar fora da faixa normal, a placa desliga a bomba, marca falha e passa a usar B3 naquela função, desde que a hidráulica permita (B3 ligada às duas linhas com retenção ou válvulas comandadas). Se a troca hoje é manual, a placa só avisa. **a definir**

**Comum a todas**
- Modo manual pelo aplicativo, com as mesmas proteções.
- Intervalo mínimo de 5 min entre um desligamento e a próxima partida da mesma bomba.
- Intertravamento por hardware, independente do firmware, com fios curtos no próprio local: boia de nível mínimo no reservatório de origem (R para B4, cisterna B para B1, cisterna A para B2) em série com a bobina do contator.
- Proteção do motor no quadro (disjuntor motor ou disjuntor + relé térmico). A placa comanda só as bobinas dos contatores.

## Arquitetura
- **19 sensores XKC-Y25** (2 por caixa de serviço, 3 na R), com cabo curto até a placa de cima.
- **Placa de bombas de cima (3º andar):** lê os 19 sensores, comanda a B4, mede a corrente da B4, lê a boia mínima da R e o pressostato. Envia a faixa da R para a placa de baixo e tudo para o sistema pelo Wi-Fi.
- **Placa de bombas de baixo (junto às cisternas):** comanda B1, B2 e B3, lê as 2 cisternas, mede as 3 bombas e recebe o nível da R.
- As duas placas de bombas são **o mesmo projeto de PCB**, montadas com quantidades diferentes de relés e medidores.
- **Rádio:** só entre a placa de cima e a de baixo: ESP-NOW com antena externa nas duas pontas; se o teste de alcance falhar, o elo passa pelo Wi-Fi da casa. É o único elo longo, e ele só carrega a faixa da R.
- **Energia no 3º andar:** a B4 precisa de tomada/circuito no 3º andar; a placa de cima usa o mesmo ponto de energia.
- **Rede (consolidação com o projeto da rede, 30/11/2026):** as placas ficam na VLAN 40, sem internet. Elas publicam no broker MQTT do servidor local de segurança, e o agente local repassa ao sistema. A lógica das bombas não depende disso: ela roda nas próprias placas e o elo entre elas é ESP-NOW.

## Integração com o sistema
- Tabelas: `iot_reservatorios` (nome, tipo caixa_servico/caixa_reserva/cisterna, dimensões, sensor, unidades atendidas), `iot_nivel_leituras` (reservatório, horário, altura, litros), `iot_bombas` (B1–B4, função, estado), `iot_bomba_eventos` (bomba, liga/desliga, motivo, duração, corrente média, kWh).
- Tela: painel com a faixa de cada uma das 8 caixas de serviço e da R (baixa/normal/cheia), o nível das 2 cisternas; as 4 bombas (estado, horas de uso, consumo); histórico de nível; eventos; botões manuais.
- Alertas: caixa de serviço abaixo de 20%, R abaixo de 30%, cisterna abaixo de 25%, bomba além do tempo máximo, bomba que não partiu ou rodou a seco, troca para a reserva, sensor com leitura incoerente (ex.: "cheia" ligado e "precisa de água" desligado ao mesmo tempo).

## Vazamento e coerência
Sem nível contínuo nas caixas, o vazamento aparece pelos hidrômetros (água correndo de madrugada) e pela frequência da B4: se ela passa a ligar muito mais vezes por dia do que o normal, o sistema avisa.

## Perguntas em aberto
1. Qual das 9 caixas vira a R? (Sugestão: a mais alta, que já tem a boia ligada à B1.)
2. Tem circuito elétrico no 3º andar para a B4 (½ CV, 127 ou 220 V)?
3. Tensão das bombas de baixo e como B2 e B3 são ligadas hoje.
4. B1 puxa só da cisterna B? Como B3 se liga às linhas (troca manual por registros?)
5. Profundidade das cisternas; tomada e Wi-Fi perto das bombas de baixo.
6. A entrada de cada caixa de serviço tem torneira de boia mecânica?
7. Qual caixa abastece quais unidades?
8. Marca e modelo das caixas de 1.000 L.
9. Espessura da parede das caixas (o XKC-Y25 funciona até 20 mm; caixa de polietileno costuma ter 5 a 10 mm).
