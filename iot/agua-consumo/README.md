# Medidor de consumo de água

Conta os litros de cada quarto e da unidade "Áreas compartilhadas" para a fatura mensal da unidade, em nome do residente principal. Também avisa quando a água corre sem parar fora de horário.

| Item | Definição inicial |
|---|---|
| Placa | ESP32-C3-WROOM-02U, 1 a 8 canais (`esp32-c3-devkitm-1` no firmware) |
| Alimentação | 5 V (USB-C ou borne) com bateria 18650 de reserva |
| Sensores | Hidrômetro comum 3/4" com sensor óptico TCRT5000 sobre a estrela do mostrador; fator em pulsos por litro, calibrado na instalação |
| Primeira fase | 12 quartos + áreas compartilhadas |
| Tópico MQTT | `moronavila/agua-consumo/<id>/telemetria` |

Documentos: [requisitos](docs/requisitos.md), [projeto da placa](docs/projeto-placa.md) e a parte comum com a energia em [../_comum/medicao-por-unidade.md](../_comum/medicao-por-unidade.md).

## Pastas

- `docs/`: requisitos, projeto da placa, notas de teste e `datasheets/` (preferir links em `datasheets/LINKS.md` a PDFs pesados).
- `hardware/`: projeto KiCad (esquemático e PCB). `hardware/fabricacao/` guarda Gerber, BOM e arquivo de posicionamento de cada revisão.
- `firmware/`: projeto PlatformIO.

## Cuidados

Sem energia elétrica a água continua saindo da caixa por gravidade. Por isso a placa tem bateria de reserva e continua contando pulsos durante a queda. Os sensores ópticos ficam acesos o tempo todo (15 a 20 mA cada), então a bateria dura de 13 a 18 h com 8 sensores, contra quedas de até 1 h na casa.
