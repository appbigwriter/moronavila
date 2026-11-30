# Requisitos: Medidor de consumo de água

Status: rascunho

## Objetivo
Contar litros consumidos por ponto (hidrômetro ou ramal) e detectar vazamento por fluxo contínuo fora de horário.

## Condições de operação
- Local de instalação:
- Temperatura / umidade / exposição a água (grau IP):
- Distância até o access point mais próximo:

## Alimentação
5 V de fonte externa; avaliar bateria + deep sleep se o ponto não tiver tomada.
- Consumo máximo estimado:
- Comportamento em queda de energia:

## Interfaces
- Sensores: Hidrômetro com saída de pulso (reed) ou sensor de vazão Hall YF-B10 (3/4").
- Atuadores: Opcional: válvula solenoide de corte em caso de vazamento.
- Comunicação: Wi-Fi 2,4 GHz + MQTT (`moronavila/agua-consumo/<id>/...`)
- Interface local (LED, botão, display):

## Exemplo de telemetria
```json
{"litros_total": 15342.5, "vazao_lpm": 4.2, "vazamento": false}
```

## Custo
- Custo-alvo por unidade:
- Quantidade de unidades:

## Critérios de aceite
- [ ]
