# Projeto da placa: medidor de água (rev. A)

Status: revisado em 30/11/2026 (noite) com a troca de sensor decidida pelo usuário. O hidrômetro com saída de pulso saiu (caro demais); entra o **hidrômetro comum de 3/4"** com um **sensor óptico TCRT5000** lendo o indicador de vazamento do mostrador.
Base: [requisitos.md](requisitos.md) e [../../_comum/medicao-por-unidade.md](../../_comum/medicao-por-unidade.md). O circuito executável está em `hardware/agua.py`; as escolhas feitas na execução estão em [pendencias.md](pendencias.md).

Placa com Wi-Fi que conta os pulsos de 1 a 8 sensores ópticos, um por hidrômetro. A mesma placa serve junto a um quarto (1 canal) ou no barrilete (até 8 canais). Duas camadas, 112 × 80 mm (ver seção 6), em caixa plástica IP54.

## 1. Sensor: TCRT5000 sobre a estrela do hidrômetro

O mostrador do hidrômetro comum tem um indicador de vazamento: uma estrela (ou roda pequena) que gira rápido mesmo com vazão baixa. Um módulo pronto TCRT5000 com comparador LM393 fica preso sobre o vidro, apontado para a estrela. Cada ponta que passa sob o sensor vira um pulso na saída digital (DO).

- Módulo: TCRT5000 + LM393, saída DO, alimentação 3,3 a 5 V (aqui 3,3 V), trimpot de sensibilidade. Consumo de 15 a 20 mA, contínuo: o LED infravermelho fica sempre aceso. O LED indicador de alimentação do módulo gasta 1 a 3 mA e pode ser retirado para poupar a bateria.
- Fator: **pulsos por litro**, número decimal, por canal. Depende de quantas pontas a estrela tem e de quantas voltas ela dá por litro em cada modelo de hidrômetro. Ele é medido na instalação pelo modo de calibração da página local: passa-se um volume conhecido (um balde de 10 L, por exemplo) e a placa calcula e grava o fator.
- Velocidade: um ramal de 3/4" chega a uns 30 L/min. Com, por exemplo, 100 pulsos por litro são 50 pulsos/s (meio período de 10 ms). O filtro do firmware exige o nível estável por 3 ms (configurável de 1 a 20 ms), o que aceita até ~160 pulsos/s e descarta a oscilação do comparador na transição.
- A correção mensal pelo mostrador mecânico continua valendo: no fechamento, o administrador pode lançar a leitura do mostrador.

## 2. Energia e falta de energia

Sem luz, a caixa d'água continua abastecendo por gravidade, então a placa tem **bateria de reserva** (uma célula 18650):
- com energia, a placa carrega a bateria e funciona normalmente;
- sem energia, o ESP32-C3 desliga o Wi-Fi e entra em sono leve, acordando a cada borda de pulso; **os sensores continuam acesos**, porque a estrela precisa ser lida o tempo todo;
- quando a energia volta, envia tudo o que acumulou.

```
5 V (USB-C ou borne J1) ─► D1 SS14 ─► VSYS ─► U3 AP7361C-3.3 ─► +3V3 ─┬─► U1 ESP32-C3-WROOM-02U
        │                              ▲                               ├─► F1 (200 mA) ─► sensores 1–4
        └─► U4 MCP73831 ─► BT1 18650 ──┘ Q1 MOSFET P                   └─► F2 (200 mA) ─► sensores 5–8
Sensores 1–8 (DO) ─► J3..J10 ─► proteção (pull-up, R série, TVS, RC) ─► U5/U6 74HC14 ─► GPIOs
```

**Regulador.** O AP2112K-3.3 (600 mA, SOT-23-5) do projeto anterior não serve:
- carga contínua com 8 sensores: 8 × 20 mA + ESP32 conectado (~80 mA) ≈ 240 mA; pico com o Wi-Fi transmitindo ≈ 160 + 350 = 510 mA, a 90 mA do limite;
- calor: com 4,6 V na entrada, (4,6 − 3,3) × 0,24 A ≈ 0,31 W contínuos num SOT-23-5 (cerca de 250 °C/W) dariam uns 80 °C acima do ambiente.

Trocado por **AP7361C-33E** (1 A, SOT-223, queda de ~0,1 V a 250 mA). No SOT-223 com cobre de GND em volta, os mesmos 0,31 W ficam em torno de 20 a 30 °C acima do ambiente. Um regulador só alimenta o ESP32 e os sensores; cada grupo de 4 sensores passa por um **polyfuse de 200 mA** (4 × 20 = 80 mA de carga) com 10 µF depois dele, para um cabo em curto não derrubar a placa.

**Autonomia na bateria** (célula de 2.500 mAh, ~2.200 mAh úteis até 3,45 V, abaixo do que o regulador ainda entrega 3,3 V):

| Sensores ligados | Corrente média | Autonomia |
|---|---|---|
| 8 | 8 × 15–20 mA + ESP32 em sono leve ~5 mA + pull-ups ~1 mA ≈ 125–165 mA | **13 a 18 h** (≈ 15 h no meio) |
| 4 | ≈ 65–85 mA | 26 a 34 h |
| 1 | ≈ 21–26 mA | 85 a 105 h |

Antes (hidrômetro com saída de pulso, sem sensor aceso) eram ~1 mA e vários dias de autonomia. As quedas na casa são de até 1 h, então 13 a 18 h com 8 canais atendem com folga. O ESP32 em sono leve acorda duas vezes por ponta da estrela (cerca de 4 ms acordado em cada); com água correndo ele passa mais tempo acordado, daí os ~5 mA médios estimados. Medir na bancada (pendências).

Outros pontos de energia:
- Entrada principal: 5 V por USB-C ou borne (fonte de parede 5 V / 1 A). No barrilete sem tomada, puxar 12 V e usar um conversor 12 → 5 V na caixa.
- U4 MCP73831 carrega a 18650 a 303 mA. Com 5 V presentes, a carga é alimentada pelos 5 V; sem 5 V, o MOSFET P DMG2305UX liga a bateria ao VSYS.
- Divisor da bateria para o ADC (100 k / 100 k), ligado só na hora da medição.

## 3. Pinagem do ESP32-C3-WROOM-02U

GPIO 2, 8 e 9 são pinos de boot e não recebem sensor.

| GPIO | Função | Observação |
|---|---|---|
| 0 | Sensor 1 | |
| 1 | Sensor 2 | |
| 3 | Sensor 3 | |
| 5 | Sensor 4 | |
| 6 | Sensor 5 | |
| 7 | Sensor 6 | |
| 10 | Sensor 7 | |
| 20 | Sensor 8 | (UART0 RX, livre porque o log vai pela USB) |
| 4 | ADC tensão da bateria | divisor 100 k / 100 k, chaveado no lado alto (Q3 P-MOS + Q2 2N7002) |
| 21 | LED status | via 1 k |
| 2 | liga o divisor da bateria | strap: pull-up 10 k, alto no boot |
| 8 | Detecção de 5 V presente | divisor 10 k / 15 k; só precisa estar alto no modo de gravação (USB ligado) |
| 9 | Botão BOOT / configuração Wi-Fi | pull-up 10 k |
| 18 / 19 | USB D− / D+ | |
| EN | Reset | pull-up 10 k + 1 µF, botão RESET |

## 4. Entradas dos sensores

Cada entrada:
- borne de **3 vias**: 3V3 (do polyfuse do grupo), GND, sinal (DO do módulo);
- pull-up de 10 k para 3,3 V (o módulo tem o seu também);
- resistor série de 1 k + capacitor de 100 nF (filtro de 0,1 ms) + diodo TVS de 3,3 V (PESD3V3L4UW cobre 4 entradas) contra surto no cabo;
- Schmitt trigger 74HC14 alimentado em 3,3 V (dois CIs para 8 canais) antes do GPIO;
- filtro de estabilidade de 3 ms no firmware.

Cabo até o sensor: até uns 10 m, cabo de 3 vias (de preferência blindado). Com cabo longo, a queda no fio da alimentação e o ruído no DO crescem; testar na bancada com o comprimento real.

## 5. Lista de componentes

| Ref | Componente | Símbolo KiCad | Encapsulamento |
|---|---|---|---|
| U1 | ESP32-C3-WROOM-02U | `RF_Module:ESP32-C3-WROOM-02U` | módulo |
| U3 | AP7361C-33E (LDO 1 A) | `Regulator_Linear:AP7361C-33E` | SOT-223 |
| U4 | MCP73831-2-OT (carregador Li-ion) | `Battery_Management:MCP73831-2-OT` | SOT-23-5 |
| U5, U6 | 74HC14 | `74xx:74HC14` | SOIC-14 |
| U7, U8 | PESD3V3L4UW (TVS 4 canais) | `Power_Protection:PESD3V3L4UW` | SOT-665 |
| Q1, Q3 | DMG2305UX (MOSFET P) | `Transistor_FET:DMG2301L` (mesma pinagem, a confirmar) | SOT-23 |
| Q2 | 2N7002 | `Transistor_FET:2N7002` | SOT-23 |
| D1 | SS14 | `Diode:SS14` | SMA |
| F1, F2 | Polyfuse 200 mA (manutenção) | `Device:Polyfuse` | 1206 |
| BT1 | Suporte 18650 para PCB | `Device:Battery_Cell` | THT (MPD BH-18650-PC) |
| J1 | Borne 2 vias 5 V | `Connector:Screw_Terminal_01x02` | THT 3,5 mm |
| J2 | USB-C 16 pinos | `Connector:USB_C_Receptacle_USB2.0_16P` | SMD |
| J3–J10 | Borne **3 vias** por sensor | `Connector:Screw_Terminal_01x03` | THT 3,5 mm |
| LED1, LED2 | Status, carga | `Device:LED` | 0603 |
| SW1, SW2 | BOOT, RESET | `Switch:SW_Push` | SMD 5,1 mm (TS-1187A) |
| R/C | passivos | `Device:R`, `Device:C` | 0603 / 0805 |
| — | 1 a 8 módulos TCRT5000 + LM393 (fora da placa) | — | — |

## 6. Regras de layout

- Bornes dos sensores numa borda só, numerados de 1 a 8 no silk. Com 3 vias cada borne ocupa 11,5 mm, por isso a placa passou para 112 × 80 mm.
- Proteção (TVS, RC) colada aos bornes, antes de qualquer trilha longa.
- Suporte da 18650 longe do módulo e do regulador (calor). O regulador em SOT-223 com o pad de GND ligado cheio no plano.
- Antena: U.FL na borda (barrilete costuma ter laje e caixa d'água no caminho do sinal).
- Furos para fixação no fundo da caixa IP54; prensa-cabos para os cabos dos sensores.

## 7. Pontos a confirmar

1. Pinagem do DMG2305UX (símbolo do DMG2301L) e do AP7361C-33E no SOT-223.
2. **Teste de bancada com o modelo de hidrômetro que será comprado**, antes de fabricar: se ele tem a estrela, quantos pulsos por litro, se o TCRT5000 lê através do vidro e se a luz ambiente atrapalha.
3. Pinos de boot do ESP32-C3 (2, 8, 9) no datasheet.
4. Consumo real na bateria com 8 sensores (estimativa: 125 a 165 mA).
5. Se no barrilete não houver tomada: fonte 12 V com cabo e conversor 12 → 5 V na caixa.
