# Medidor de consumo de água

Contar litros consumidos por ponto (hidrômetro ou ramal) e detectar vazamento por fluxo contínuo fora de horário.

| Item | Definição inicial |
|---|---|
| Placa | `esp32-c3-devkitm-1` |
| Alimentação | 5 V de fonte externa; avaliar bateria + deep sleep se o ponto não tiver tomada. |
| Sensores | Hidrômetro com saída de pulso (reed) ou sensor de vazão Hall YF-B10 (3/4"). |
| Atuadores | Opcional: válvula solenoide de corte em caso de vazamento. |
| Tópico MQTT | `moronavila/agua-consumo/<id>/telemetria` |

## Pastas

- `docs/`: requisitos, diagrama de blocos, notas de teste e `datasheets/` (preferir links em `datasheets/LINKS.md` a PDFs pesados).
- `hardware/`: projeto KiCad (esquemático e PCB). `hardware/fabricacao/` guarda Gerber, BOM e arquivo de posicionamento de cada revisão.
- `firmware/`: projeto PlatformIO. `diagram.json` (quando existir) é a simulação no Wokwi.

## Cuidados

Pulso do sensor Hall é 5 V: usar divisor ou optoacoplador antes do GPIO (3,3 V). Gravar o contador em NVS para não perder em queda de energia.
