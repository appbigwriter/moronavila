# Projeto da placa: acesso facial (rev. A)

Status: especificação pronta para gerar o esquemático (30/11/2026).
Base: [requisitos.md](requisitos.md) e [diagrama-blocos.svg](diagrama-blocos.svg).

Uma placa, fabricada duas vezes (entrada e saída). Duas camadas, cerca de 70 × 50 mm, 1,6 mm, acabamento HASL sem chumbo, montagem SMD pela JLCPCB quando possível.

## 1. Árvore de energia

```
RJ45 PoE (cabo) ──► Ag9905LP (isolado, 5 V / 1,8 A) ──► D1 SS34 ──┐
USB-C VBUS ──► F1 polyfuse 500 mA ──► D2 SS34 ────────────────────┼──► +5V (≈4,6 V)
                                                     D3 SMBJ5.0A ─┘   (TVS para GND)
+5V ──► U3 TLV75733PDBV ──► +3V3 (1 A)      ESP32-S3, W5500, radar lógica
+5V ──► U4 XC6206P282MR ──► +2V8 (200 mA)   câmera AVDD e DOVDD
+5V ──► U5 XC6206P152MR ──► +1V5 (200 mA)   câmera DVDD (OV5640)
+5V ──► radar LD2410C (VCC), WS2812B (VDD), buzzer
```

Diodos Schottky no lugar do diodo ideal: mais simples, e os 0,4 V de queda não atrapalham (o TLV757 precisa de 3,8 V na entrada). Se o consumo medido passar de 600 mA, trocar D1/D2 por LM66100DCK (símbolo já existe na biblioteca).

Orçamento de corrente: ESP32-S3 com Wi-Fi em pico 500 mA, W5500 130 mA, câmera 150 mA, radar 80 mA, LED 50 mA, buzzer 30 mA. Total de pico ≈ 940 mA em 5 V, ou 4,7 W. Cabe no 802.3af classe 0 (12,95 W na carga).

## 2. Pinagem do ESP32-S3-WROOM-1-N16R8

GPIO 35, 36 e 37 ficam reservados para a PSRAM octal e não podem ser usados. GPIO 19 e 20 são o USB nativo.

| GPIO | Função | Observação |
|---|---|---|
| 0 | Botão BOOT / serviço | pull-up 10 k, botão para GND (strap: alto no boot) |
| 1 | I²C SDA expansão | pull-up 4,7 k |
| 2 | I²C SCL expansão | pull-up 4,7 k |
| 3 | GPIO livre expansão | strap JTAG: não puxar no boot |
| 4 | Câmera SIOD (SCCB) | pull-up 4,7 k para 2V8 (ver seção 6, item 3) |
| 5 | Câmera SIOC (SCCB) | idem |
| 6 | Câmera VSYNC | |
| 7 | Câmera HREF | |
| 8 | Câmera Y4 | |
| 9 | Câmera Y3 | |
| 10 | Câmera Y5 | |
| 11 | Câmera Y2 | |
| 12 | Câmera Y6 | |
| 13 | Câmera PCLK | |
| 14 | W5500 RSTn | pull-up 10 k |
| 15 | Câmera XCLK | 20 MHz |
| 16 | Câmera Y9 | |
| 17 | Câmera Y8 | |
| 18 | Câmera Y7 | |
| 19 / 20 | USB D− / D+ | via USBLC6-2SC6 |
| 21 | Radar OUT | presença (nível alto) |
| 38 | W5500 INTn | pull-up 10 k |
| 39 | W5500 SCSn | |
| 40 | W5500 MOSI | |
| 41 | W5500 SCLK | |
| 42 | W5500 MISO | |
| 43 | UART TX → radar RX | |
| 44 | UART RX ← radar TX | 256000 baud |
| 45 | não usar | strap VDD_SPI: precisa ficar baixo no boot |
| 46 | GPIO livre expansão | strap: não puxar para alto no boot |
| 47 | Buzzer (base do MMBT3904 via 1 k) | |
| 48 | WS2812B DIN (via 330 Ω) | |
| EN | Reset | pull-up 10 k + 1 µF, botão RESET para GND |

O mapeamento da câmera é o mesmo das placas ESP32-S3 com OV2640/OV5640 vendidas no mercado (PWDN e RESET não usam GPIO), então o `esp32-camera` funciona sem adaptação. Log do firmware vai pela USB CDC; UART0 fica para o radar.

## 3. Lista de componentes (rev. A)

Símbolos verificados na biblioteca do KiCad 10.0.8, exceto os marcados com *.

| Ref | Componente | Símbolo KiCad | Encapsulamento |
|---|---|---|---|
| U1 | ESP32-S3-WROOM-1-N16R8 | `RF_Module:ESP32-S3-WROOM-1` | módulo |
| U2 | W5500 | `Interface_Ethernet:W5500` | LQFP-48 |
| U3 | TLV75733PDBV (3,3 V 1 A) | `Regulator_Linear:TLV757*` | SOT-23-5 |
| U4 | XC6206P282MR (2,8 V) | `Regulator_Linear:XC6206PxxxMR` | SOT-23 |
| U5 | XC6206P152MR (1,5 V) | `Regulator_Linear:XC6206PxxxMR` | SOT-23 |
| U6 | USBLC6-2SC6 | `Power_Protection:USBLC6-2SC6` | SOT-23-6 |
| PS1 | Silvertel Ag9905LP (PoE 5 V) | `Converter_DCDC:Ag9905LP` | SIL |
| J1 | RJ45 com magnéticos e center tap para PoE | `Connector:RJ45_*` * escolher modelo PoE | THT |
| J2 | USB-C 16 pinos | `Connector:USB_C_Receptacle_USB2.0_16P` | SMD |
| J3 | FPC 24 pinos 0,5 mm (câmera) | `Connector_Generic:Conn_01x24` | FFC 0,5 mm, contato embaixo |
| J4 | Radar LD2410C, 5 pinos | `Connector_Generic:Conn_01x05` | 1,27 mm ou JST-GH |
| J5 | Expansão, 6 pinos (3V3, GND, SDA, SCL, IO3, IO46) | `Connector_Generic:Conn_01x06` | JST-SH 1 mm |
| Y1 | Cristal 25 MHz, 18 pF | `Device:Crystal_GND24` | 3225 |
| D1, D2 | SS34 | `Diode:SS34` | SMA |
| D3 | SMBJ5.0A (TVS) | `Device:D_TVS` | SMB |
| D4 | WS2812B | `LED:WS2812B` | 5050 |
| Q1 | MMBT3904 | `Transistor_BJT:MMBT3904` | SOT-23 |
| BZ1 | Buzzer piezo passivo 12 mm | `Device:Buzzer` | THT |
| F1 | Polyfuse 500 mA | `Device:Polyfuse` | 1206 |
| SW1, SW2 | BOOT, RESET | `Switch:SW_Push` | SMD 4×4 |
| R/C | passivos | `Device:R`, `Device:C` | 0402/0603 |

Peças de suporte do W5500 (seguir o reference design da WIZnet): R 12,4 k 1% no EXRES1, C 4,7 µF no TOCAP, C 10 nF no 1V2O, 2× 18 pF no cristal, terminações de 49,9 Ω 1% nos pares TX e RX com 6,8 nF no center tap do RX, desacoplamento 100 nF em cada AVDD/VDD, PMODE[2:0] alto (autonegociação).

USB-C: CC1 e CC2 com 5,1 k para GND.

## 4. Conexões da câmera (J3, padrão de 24 pinos)

| Pino | Sinal | Pino | Sinal |
|---|---|---|---|
| 1 | NC | 13 | XCLK (GPIO15) |
| 2 | AGND | 14 | Y8 (GPIO17) |
| 3 | SIOD (GPIO4) | 15 | DGND |
| 4 | AVDD 2V8 | 16 | Y7 (GPIO18) |
| 5 | SIOC (GPIO5) | 17 | PCLK (GPIO13) |
| 6 | RESET (pull-up 10 k para DOVDD) | 18 | Y6 (GPIO12) |
| 7 | VSYNC (GPIO6) | 19 | Y2 (GPIO11) |
| 8 | PWDN (GND) | 20 | Y5 (GPIO10) |
| 9 | HREF (GPIO7) | 21 | Y3 (GPIO9) |
| 10 | DVDD 1V5 | 22 | Y4 (GPIO8) |
| 11 | DOVDD 2V8 | 23 | Y1 (NC) |
| 12 | Y9 (GPIO16) | 24 | Y0 (NC) |

Desacoplamento junto ao conector: 1 µF + 100 nF em cada trilho (AVDD, DOVDD, DVDD).

## 5. Regras de layout

- Zona isolada do PoE: RJ45, lado primário do Ag9905LP e center taps separados do resto por 2 mm, sem plano de terra embaixo.
- Antena do ESP32-S3 na borda da placa, sem cobre embaixo nem ao redor (área de exclusão do datasheet).
- Pares Ethernet W5500 ↔ RJ45: diferenciais, 100 Ω, curtos, sem vias.
- USB D+/D−: diferencial 90 Ω, USBLC6 colado no conector.
- Barramento da câmera (DVP): trilhas curtas e de comprimento parecido, XCLK longe dos pares Ethernet.
- Plano de GND inteiro na camada de baixo; desacoplamentos a menos de 2 mm dos pinos.
- Furos de fixação M3 nos 4 cantos; câmera centralizada no lado de cima, com recorte ou suporte para o flex.
- Rótulos na serigrafia: "ENTRADA / SAÍDA" (marcar à mão), versão, data, URL do repositório.

## 6. Pontos a confirmar no datasheet antes da PCB

1. **RJ45 para PoE:** o modelo precisa ter magnéticos com center tap acessível e corrente de PoE (o HR911105A comum não serve). Escolher e conferir a pinagem.
2. **Ag9905LP:** pinagem, resistor de ajuste de saída (5 V) e se o modelo inclui pontes retificadoras na entrada.
3. **OV5640 DOVDD:** o máximo do sensor é 3,0 V e o ESP32 sai com 3,3 V em XCLK/SIOC/SIOD. Confirmar no módulo comprado se ele já tem tradução de nível; senão, colocar resistores série de 33 Ω e manter DOVDD em 2,8 V. Se a câmera for OV2640, trocar U5 para 1,2 V.
4. **W5500:** conferir as terminações e o center tap no reference schematic da WIZnet (variam entre RJ45 com e sem magnéticos).
5. **LD2410C:** confirmar nível lógico do UART (3,3 V) e o conector do módulo.
6. **TLV75733PDBV:** confirmar o nome exato do símbolo na biblioteca (a busca achou a família TLV757xx).

## 7. Alternativa se o PoE na placa der trabalho

Um splitter PoE comercial 802.3af → 5 V (R$ 40 a 60) fora da placa entrega 5 V por USB-C e um cabo de rede comum. A placa perde PS1 e a zona isolada, e o RJ45 vira um modelo comum com magnéticos. Usar se o item 1 ou 2 não tiver peça disponível.
