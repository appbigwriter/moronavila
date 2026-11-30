# Requisitos: Controle de entrada com reconhecimento facial

Status: rascunho

## Objetivo
Liberar a fechadura para moradores/hóspedes cadastrados e registrar cada acesso no sistema.

## Condições de operação
- Local de instalação:
- Temperatura / umidade / exposição a água (grau IP):
- Distância até o access point mais próximo:

## Alimentação
12 VDC (fechadura) com regulador para a placa; nobreak recomendado.
- Consumo máximo estimado:
- Comportamento em queda de energia:

## Interfaces
- Sensores: Câmera OV2640/OV5640 (ESP32-S3-CAM), sensor de porta aberta (reed), botão de saída.
- Atuadores: Relé ou MOSFET da fechadura eletroímã/solenoide, buzzer.
- Comunicação: Wi-Fi 2,4 GHz + MQTT (`moronavila/acesso-facial/<id>/...`)
- Interface local (LED, botão, display):

## Exemplo de telemetria
```json
{"evento": "acesso", "pessoa_id": "uuid", "resultado": "liberado", "confianca": 0.93}
```

## Custo
- Custo-alvo por unidade:
- Quantidade de unidades:

## Critérios de aceite
- [ ]
