# Requisitos: Controlador de irrigação do jardim

Status: adiado (30/11/2026). O jardim está sendo refeito; os requisitos serão definidos depois do novo plano do jardim.

## Objetivo
Acionar setores de irrigação por agenda e por umidade do solo, com comando manual pelo sistema.

## Condições de operação
- Local de instalação:
- Temperatura / umidade / exposição a água (grau IP):
- Distância até o access point mais próximo:

## Alimentação
Fonte 24 VAC (válvulas) ou 12 VDC, com regulador para 3,3 V da lógica.
- Consumo máximo estimado:
- Comportamento em queda de energia:

## Interfaces
- Sensores: Sensores capacitivos de umidade do solo, opcional sensor de chuva.
- Atuadores: Válvulas solenoides por setor, acionadas por relé (24 VAC) ou MOSFET (12 VDC) com diodo de roda livre.
- Comunicação: Wi-Fi 2,4 GHz + MQTT (`moronavila/irrigacao/<id>/...`)
- Interface local (LED, botão, display):

## Exemplo de telemetria
```json
{"setores": [{"id": 1, "aberto": false, "umidade_pct": 38}], "chuva": false}
```

## Custo
- Custo-alvo por unidade:
- Quantidade de unidades:

## Critérios de aceite
- [ ]
