# Requisitos: Mini nobreak para APs e câmeras externas

Status: rascunho (relato em 30/11/2026)

## Objetivo
Manter funcionando, durante quedas de energia, os equipamentos externos de segurança: os access points externos e as câmeras do nível estratégico de segurança (área externa). Autonomia de 2 a 3 horas. O sistema acompanha o nível da bateria de cada nobreak.

Fora do escopo: todas as câmeras PoE (corredor e áreas comuns). Decidido: elas recebem energia pelo switch PoE+ do rack, que fica no banco de baterias ou num no-break próprio do rack (consolidação, item 3.4). Nenhuma delas usa mini nobreak.

## Contexto do projeto da rede (consolidação de 30/11/2026)
O projeto da rede (documento "Projeto da Rede: Fibra + Starlink") já define:
- **Banco de baterias da rede**: 12 V LiFePO4 de 100 Ah, sempre ligado, alimentando ONU, RB750GL, laptop roteador e os dois **APs Positivo PST-ACP-G61P** (12 V / 1 A pela entrada DC). Esses dois APs **não precisam de mini nobreak**.
- **Mini no-breaks** previstos hoje: modelo pronto QNB02P (saídas de 9 V e 12 V, cerca de 7 Wh). O próprio documento aponta que eles perdem capacidade em 1 a 2 anos, mais rápido no calor, e não avisam quando enfraquecem. **Este projeto substitui os QNB02P**.
- Cargas que ficam no mini nobreak, com o consumo estimado no documento da rede:

| Carga | Consumo | Autonomia com o pacote 4S2P (≈ 30 Wh úteis) |
|---|---|---|
| Switch Gigabit de 5 portas | 1,5 a 3 W | 10 h ou mais |
| Switch Gigabit de 8 portas | 2,5 a 5 W | 6 h ou mais |
| Câmera IP Wi-Fi externa (mais à noite, com infravermelho) | 3 a 6 W | 5 h ou mais |
| AP convencional (até 4 portas) | 5 a 8 W | ~4 h |
| AP convencional + switch juntos | 8 a 11 W | ~3 h |

- Câmeras PoE e o terminal/placas PoE são alimentados pelo switch PoE no banco de baterias e também não usam mini nobreak.
- Alternativa do documento da rede para pontos a até ~20 m do rack: cabo 12 V direto do banco (2,5 mm²), sem mini nobreak.
- **Uso provável que o documento da rede deixou pendente:** se o AP Positivo 2 (área externa) ficar a mais de ~20 m do rack, os 12 V chegam fracos pelo cabo e ele precisa de alimentação no local. É um candidato natural a este mini nobreak (12 V / 1 A).

**Pendência herdada do documento da rede:** tensão e marca dos APs convencionais e dos switches de área. O QNB02P tinha saída de 9 V; se algum equipamento for de 9 V, a placa ganha uma segunda saída (buck 9 V) como opção de montagem.

## Princípios
- Simples e funcional: uma placa pequena, um pacote de células 18650 de lítio recarregáveis e uma caixa.
- Um mini nobreak por equipamento (ou por par de equipamentos próximos), instalado junto dele.
- O mini nobreak entra entre a fonte do equipamento e o equipamento. Sem relé: a troca para a bateria é instantânea, o equipamento não reinicia.
- Monitorado: tensão e corrente da bateria, presença de energia, temperatura, autonomia estimada, enviados ao sistema.

## Bateria
- 4 células 18650 em série (4S). Recomendação: **18650 LiFePO4** (3,2 V, cerca de 1.500 mAh), em vez das 18650 de íon-lítio comuns:
  - 4S LiFePO4 dá 12,8 V nominal (de 12 a 14,4 V). Câmeras e APs de 12 V costumam aceitar essa faixa sem conversor na saída, mas é preciso conferir a tensão máxima de cada equipamento (a dos switches de área ainda está pendente); se algum não aceitar 14,4 V, a saída ganha um regulador de 12 V;
  - aguenta melhor o calor de caixa externa e não pega fogo com facilidade;
  - dura de 2.000 a 3.000 ciclos.
- 4S2P (8 células) = 12,8 V × 3 Ah ≈ 38 Wh. Para um equipamento de 10 W, dá cerca de 3 h, já descontadas as perdas e a reserva de segurança.
- Proteção do pacote: placa BMS 4S LiFePO4 com balanceamento (sobrecarga, descarga profunda, curto).
- Corte por software antes do BMS: a placa desliga a saída com a bateria a 11,6 V (cerca de 10% restante) e avisa o sistema.
- Carga só entre 0 °C e 45 °C (sensor NTC no pacote).

## Equipamentos atendidos
| Tipo | Alimentação típica | Atendido pela rev. A |
|---|---|---|
| Câmera externa 12 V | 12 V DC, 4 a 8 W (mais com infravermelho à noite) | sim |
| AP externo com fonte 12 V | 12 V DC | sim |
| AP com PoE passivo 24 V | 24 V pelo cabo de rede | opção: módulo de saída 24 V (conversor elevador + injetor PoE passivo na placa) |
| AP com PoE 802.3af (48 V) | switch ou injetor PoE | não: nesse caso, o nobreak vai no switch PoE, e um só atende vários APs |

## Comunicação
- Wi-Fi (o próprio AP que ele alimenta mantém a rede durante a queda) + MQTT, tópico `moronavila/nobreak-ap/<id>/telemetria`.
- Página local com estado e histórico curto, como nos outros dispositivos.

```json
{"rede": false, "bateria_v": 13.1, "bateria_pct": 72, "corrente_a": -0.78, "carga_w": 10.2, "temp_c": 31, "autonomia_min": 118, "saida": true}
```

## Alertas no sistema
- Queda de energia num nobreak (com hora de início e fim).
- Bateria abaixo de 30% e corte da saída.
- Temperatura acima de 50 °C.
- Bateria que não segura carga (autonomia medida bem menor que a esperada): hora de trocar as células.

## Perguntas em aberto
1. Quantos APs externos e quantas câmeras externas? Marca/modelo e como cada um é alimentado (12 V, PoE passivo 24 V, PoE 48 V).
2. Quais equipamentos ficam perto um do outro (para um nobreak atender dois)?
3. Os locais externos pegam sol direto? (Define caixa e ventilação.)
