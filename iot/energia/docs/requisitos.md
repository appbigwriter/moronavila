# Requisitos: Medidor de consumo de energia

Status: rascunho

## Objetivo
Medir tensão, corrente, potência e kWh por circuito/unidade e enviar ao sistema para rateio e alertas de consumo.

## Condições de operação
- Local de instalação:
- Temperatura / umidade / exposição a água (grau IP):
- Distância até o access point mais próximo:

## Alimentação
Fonte isolada 5 V (HLK-PM01 ou similar) a partir da rede 127/220 V.
- Consumo máximo estimado:
- Comportamento em queda de energia:

## Interfaces
- Sensores: PZEM-004T v3 (UART, com TC de núcleo aberto 100 A).
- Atuadores: Nenhum.
- Comunicação: Wi-Fi 2,4 GHz + MQTT (`moronavila/energia/<id>/...`)
- Interface local (LED, botão, display):

## Exemplo de telemetria
```json
{"v": 220.1, "a": 3.42, "w": 745.0, "kwh": 1234.56, "fp": 0.98, "hz": 60.0}
```

## Custo
- Custo-alvo por unidade:
- Quantidade de unidades:

## Critérios de aceite
- [ ]
