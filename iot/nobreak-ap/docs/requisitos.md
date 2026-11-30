# Requisitos: Mini nobreak para os Access Points

Status: rascunho

## Objetivo
Manter os APs (e o PoE) funcionando durante quedas curtas de energia e informar ao sistema o estado da bateria.

## Condições de operação
- Local de instalação:
- Temperatura / umidade / exposição a água (grau IP):
- Distância até o access point mais próximo:

## Alimentação
Entrada da fonte original do AP (12 V, 24 V passivo ou injetor PoE 48 V: confirmar o modelo de cada AP antes do esquemático).
- Consumo máximo estimado:
- Comportamento em queda de energia:

## Interfaces
- Sensores: INA219/INA226 (tensão e corrente da bateria e da saída), detecção de presença da rede.
- Atuadores: Nenhum no caminho de energia; o ESP32 só monitora. Comutação por diodo ideal/OR-ing (ex.: LTC4412 ou LM66100), sem relé.
- Comunicação: Wi-Fi 2,4 GHz + MQTT (`moronavila/nobreak-ap/<id>/...`)
- Interface local (LED, botão, display):

## Exemplo de telemetria
```json
{"rede": true, "bateria_v": 12.4, "bateria_pct": 88, "carga_w": 7.8, "autonomia_min": 95}
```

## Custo
- Custo-alvo por unidade:
- Quantidade de unidades:

## Critérios de aceite
- [ ]
