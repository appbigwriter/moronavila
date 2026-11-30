# Controle de entrada com reconhecimento facial

Liberar a fechadura para moradores/hóspedes cadastrados e registrar cada acesso no sistema.

| Item | Definição inicial |
|---|---|
| Placa | `esp32-s3-devkitc-1` |
| Alimentação | 12 VDC (fechadura) com regulador para a placa; nobreak recomendado. |
| Sensores | Câmera OV2640/OV5640 (ESP32-S3-CAM), sensor de porta aberta (reed), botão de saída. |
| Atuadores | Relé ou MOSFET da fechadura eletroímã/solenoide, buzzer. |
| Tópico MQTT | `moronavila/acesso-facial/<id>/telemetria` |

## Pastas

- `docs/`: requisitos, diagrama de blocos, notas de teste e `datasheets/` (preferir links em `datasheets/LINKS.md` a PDFs pesados).
- `hardware/`: projeto KiCad (esquemático e PCB). `hardware/fabricacao/` guarda Gerber, BOM e arquivo de posicionamento de cada revisão.
- `firmware/`: projeto PlatformIO. `diagram.json` (quando existir) é a simulação no Wokwi.

## Cuidados

O ESP32 só captura a imagem; o reconhecimento roda em servico-reconhecimento/ (Python em Docker) ou num terminal comercial com API. Biometria é dado sensível (LGPD): exige consentimento, prazo de retenção e exclusão.
