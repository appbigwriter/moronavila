# Mini nobreak para os Access Points

Manter os APs (e o PoE) funcionando durante quedas curtas de energia e informar ao sistema o estado da bateria.

| Item | Definição inicial |
|---|---|
| Placa | `esp32-c3-devkitm-1` |
| Alimentação | Entrada da fonte original do AP (12 V, 24 V passivo ou injetor PoE 48 V: confirmar o modelo de cada AP antes do esquemático). |
| Sensores | INA219/INA226 (tensão e corrente da bateria e da saída), detecção de presença da rede. |
| Atuadores | Nenhum no caminho de energia; o ESP32 só monitora. Comutação por diodo ideal/OR-ing (ex.: LTC4412 ou LM66100), sem relé. |
| Tópico MQTT | `moronavila/nobreak-ap/<id>/telemetria` |

## Pastas

- `docs/`: requisitos, diagrama de blocos, notas de teste e `datasheets/` (preferir links em `datasheets/LINKS.md` a PDFs pesados).
- `hardware/`: projeto KiCad (esquemático e PCB). `hardware/fabricacao/` guarda Gerber, BOM e arquivo de posicionamento de cada revisão.
- `firmware/`: projeto PlatformIO. `diagram.json` (quando existir) é a simulação no Wokwi.

## Cuidados

Bateria de lítio (3S/4S 18650 ou LiFePO4) exige BMS com proteção de sobrecarga, descarga profunda e curto, além de fusível. Dimensionar a autonomia pelo consumo real do AP medido com o INA.
