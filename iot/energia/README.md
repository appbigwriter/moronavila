# Medidor de consumo de energia

Medir tensão, corrente, potência e kWh por circuito/unidade e enviar ao sistema para rateio e alertas de consumo.

| Item | Definição inicial |
|---|---|
| Placa | ESP32-C3-WROOM-02U (`esp32-c3-devkitm-1` no firmware) |
| Alimentação | Fonte isolada 5 V (HLK-PM01 ou similar) a partir da rede 127/220 V. |
| Sensores | PZEM-016 (RS485 Modbus, TC de núcleo aberto 100 A), 1 a 8 por placa |
| Atuadores | Nenhum. |
| Tópico MQTT | `moronavila/energia/<id>/telemetria` |

## Pastas

- `docs/`: requisitos, diagrama de blocos, notas de teste e `datasheets/` (preferir links em `datasheets/LINKS.md` a PDFs pesados).
- `hardware/`: projeto KiCad (esquemático e PCB). `hardware/fabricacao/` guarda Gerber, BOM e arquivo de posicionamento de cada revisão.
- `firmware/`: projeto PlatformIO. `diagram.json` (quando existir) é a simulação no Wokwi.

## Cuidados

Trabalha junto à rede elétrica: isolação mínima de 6 mm entre o lado AC e o lado de baixa tensão na PCB, fusível na entrada e invólucro fechado.
