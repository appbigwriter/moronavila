# Gestor de nível das caixas d'água

Medir o nível de cada caixa, avisar nível baixo/transbordo e, opcionalmente, ligar/desligar a bomba.

| Item | Definição inicial |
|---|---|
| Placa | Controlador de bombas ESP32-S3-MINI-1U, montado em cima (B4) e embaixo (B1, B2, B3) |
| Alimentação | 5 V de fonte externa; cabo até o sensor pode ter vários metros. |
| Sensores | Ultrassônico à prova d'água JSN-SR04T ou transdutor de pressão submersível 4-20 mA (com ADS1115 + resistor shunt). |
| Atuadores | Opcional: relé/contator da bomba de recalque. |
| Tópico MQTT | `moronavila/caixas-nivel/<id>/telemetria` |

## Pastas

- `docs/`: requisitos, diagrama de blocos, notas de teste e `datasheets/` (preferir links em `datasheets/LINKS.md` a PDFs pesados).
- `hardware/`: projeto KiCad (esquemático e PCB). `hardware/fabricacao/` guarda Gerber, BOM e arquivo de posicionamento de cada revisão.
- `firmware/`: projeto PlatformIO. `diagram.json` (quando existir) é a simulação no Wokwi.

## Cuidados

Condensação dentro da caixa afeta o ultrassônico. Bomba precisa de intertravamento por hardware (boia) além do firmware.
