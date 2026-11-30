# Requisitos: Medidor de consumo de água

Status: rascunho (relato em 30/11/2026)

## Objetivo
Medir o consumo de água (litros) de cada unidade da propriedade (quartos com ponto de água, cozinha) para cobrar de cada residente o que ele gastou. O residente acompanha o consumo pelo aplicativo. Também avisa quando a água corre sem parar fora de horário (possível vazamento).

Integração com o sistema, cobrança e o que o residente vê: [../../_comum/medicao-por-unidade.md](../../_comum/medicao-por-unidade.md). Este arquivo trata só do que é específico da água.

## Medição
- Preferência: hidrômetro de 3/4" com saída de pulso (1 pulso = 1 litro), um por ramal. É mais preciso que sensor de vazão e aguenta a pressão da rede.
- Alternativa barata: sensor de vazão Hall (YF-B10), com erro de 5 a 10%. Serve para acompanhar, mas é fraco para cobrança.
- Uma placa central pode ler até 8 hidrômetros (entradas de pulso isoladas), se os ramais passarem pelo mesmo lugar.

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
