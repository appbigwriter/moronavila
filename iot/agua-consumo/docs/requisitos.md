# Requisitos: Medidor de consumo de água

Status: rascunho (relato em 30/11/2026)

## Objetivo
Medir o consumo de água (litros) de cada unidade da propriedade (quartos com ponto de água, cozinha) para cobrar de cada residente o que ele gastou. O residente acompanha o consumo pelo aplicativo. Também avisa quando a água corre sem parar fora de horário (possível vazamento).

Integração com o sistema, cobrança e o que o residente vê: [../../_comum/medicao-por-unidade.md](../../_comum/medicao-por-unidade.md). Este arquivo trata só do que é específico da água.

## Medição
- Decisão de 30/11/2026: **hidrômetro comum de 3/4"**, um por ramal, com um **sensor óptico TCRT5000** (módulo pronto com comparador LM393) preso sobre o indicador de vazamento do mostrador (a estrela ou roda pequena que gira rápido). Cada ponta da estrela que passa é um pulso.
- O hidrômetro com saída de pulso foi descartado por ser caro demais.
- O fator é "pulsos por litro", decimal, por canal, porque depende do número de pontas da estrela e de quantas voltas ela dá por litro em cada modelo. É medido na instalação pelo modo de calibração da página local, com um volume conhecido (por exemplo, um balde de 10 L).
- O mostrador mecânico continua lá: uma vez por mês o administrador pode lançar a leitura dele para corrigir diferenças.
- Sensor de vazão Hall (YF-B10) continua descartado: erro de 5 a 10 %, fraco para cobrança.
- Uma placa central pode ler até 8 hidrômetros, se os ramais passarem pelo mesmo lugar.
- Antes de fabricar: teste de bancada com o modelo de hidrômetro que será comprado (se tem a estrela, quantos pulsos por litro, se o sensor lê através do vidro, sensibilidade à luz ambiente).

## Condições de operação
- Local de instalação:
- Temperatura / umidade / exposição a água (grau IP):
- Distância até o access point mais próximo:

## Alimentação
5 V de fonte externa, com bateria 18650 de reserva.
- Consumo máximo estimado: ~240 mA contínuos com 8 sensores (15 a 20 mA cada, LED infravermelho sempre aceso) e o Wi-Fi ligado; pico de ~510 mA com o Wi-Fi transmitindo.
- Comportamento em queda de energia: continua contando pela bateria, com Wi-Fi desligado e o ESP32 em sono leve; os sensores ficam acesos. Autonomia de 13 a 18 h com 8 sensores (as quedas na casa são de até 1 h). Envia tudo quando a energia volta. Detalhes em [projeto-placa.md](projeto-placa.md), seção 2.

## Interfaces
- Sensores: módulo TCRT5000 + LM393 (saída digital, 3,3 V) sobre a estrela de um hidrômetro comum de 3/4", ligado por borne de 3 vias (3V3, GND, sinal).
- Atuadores: Opcional: válvula solenoide de corte em caso de vazamento.
- Comunicação: Wi-Fi 2,4 GHz + MQTT (`moronavila/agua-consumo/<id>/...`)
- Interface local (LED, botão, display):

## Exemplo de telemetria
```json
{"canais": [{"canal": 1, "acumulado": 15342.5, "pulsos": 568073, "vazao_lpm": 4.2, "vazamento": false}], "ts": "2026-11-30T21:05:00-03:00"}
```

Formato completo em [integracao.md](integracao.md).

## Custo
- Custo-alvo por unidade:
- Quantidade de unidades:

## Critérios de aceite
- [ ]
