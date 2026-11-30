# Requisitos: Gestor de nível das caixas d'água

Status: rascunho

## Objetivo
Medir o nível de cada caixa, avisar nível baixo/transbordo e, opcionalmente, ligar/desligar a bomba.

## Condições de operação
- Local de instalação:
- Temperatura / umidade / exposição a água (grau IP):
- Distância até o access point mais próximo:

## Alimentação
5 V de fonte externa; cabo até o sensor pode ter vários metros.
- Consumo máximo estimado:
- Comportamento em queda de energia:

## Interfaces
- Sensores: Ultrassônico à prova d'água JSN-SR04T ou transdutor de pressão submersível 4-20 mA (com ADS1115 + resistor shunt).
- Atuadores: Opcional: relé/contator da bomba de recalque.
- Comunicação: Wi-Fi 2,4 GHz + MQTT (`moronavila/caixas-nivel/<id>/...`)
- Interface local (LED, botão, display):

## Exemplo de telemetria
```json
{"caixa": "superior-1", "nivel_pct": 72, "distancia_cm": 41.3, "bomba": "desligada"}
```

## Custo
- Custo-alvo por unidade:
- Quantidade de unidades:

## Critérios de aceite
- [ ]
