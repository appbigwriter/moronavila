# Controlador de irrigação do jardim

Acionar setores de irrigação por agenda e por umidade do solo, com comando manual pelo sistema.

| Item | Definição inicial |
|---|---|
| Placa | `esp32dev` |
| Alimentação | Fonte 24 VAC (válvulas) ou 12 VDC, com regulador para 3,3 V da lógica. |
| Sensores | Sensores capacitivos de umidade do solo, opcional sensor de chuva. |
| Atuadores | Válvulas solenoides por setor, acionadas por relé (24 VAC) ou MOSFET (12 VDC) com diodo de roda livre. |
| Tópico MQTT | `moronavila/irrigacao/<id>/telemetria` |

## Pastas

- `docs/`: requisitos, diagrama de blocos, notas de teste e `datasheets/` (preferir links em `datasheets/LINKS.md` a PDFs pesados).
- `hardware/`: projeto KiCad (esquemático e PCB). `hardware/fabricacao/` guarda Gerber, BOM e arquivo de posicionamento de cada revisão.
- `firmware/`: projeto PlatformIO. `diagram.json` (quando existir) é a simulação no Wokwi.

## Cuidados

Firmware deve fechar todas as válvulas no boot e ter tempo máximo por setor (watchdog) para não alagar se perder conexão.
