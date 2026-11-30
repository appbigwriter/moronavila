# Projeto da placa: medidor de água (rev. A)

Status: especificação pronta para gerar o esquemático (30/11/2026).
Base: [requisitos.md](requisitos.md) e [../../_comum/medicao-por-unidade.md](../../_comum/medicao-por-unidade.md).

Placa com Wi-Fi que conta os pulsos de 1 a 8 hidrômetros. A mesma placa serve junto a um quarto (1 canal) ou no barrilete (até 8 canais). Duas camadas, cerca de 70 × 50 mm, em caixa plástica IP54.

## 1. Ponto crítico: falta de energia

Na energia elétrica, sem luz não há consumo. Na água é o contrário: a caixa d'água continua abastecendo por gravidade, e um medidor desligado perderia esses litros. Por isso esta placa tem **bateria de reserva** (uma célula 18650):
- com energia, a placa carrega a bateria e funciona normalmente;
- sem energia, o ESP32-C3 entra em sono leve, acorda a cada pulso para contar e desliga o Wi-Fi; consumo de cerca de 1 mA, o que dá vários dias com uma célula de 2.500 mAh;
- quando a energia volta, envia tudo o que acumulou.

Mesmo assim, o hidrômetro tem seu próprio mostrador mecânico. Uma vez por mês, no fechamento, o administrador pode lançar a leitura do mostrador para corrigir qualquer diferença.

## 2. Blocos

```
5 V (USB-C ou borne J1) ─► D1 SS14 ─► VSYS ─► U3 AP2112K-3.3 ─► +3V3 ─► U1 ESP32-C3-WROOM-02U
        │                              ▲
        └─► U4 MCP73831 ─► BT1 18650 ──┘ Q1 MOSFET P (liga a bateria ao VSYS quando falta 5 V)
Hidrômetros 1–8 ─► J3..J10 ─► proteção (R série, TVS, RC) ─► U5/U6 74HC14 (Schmitt) ─► GPIOs
```

Energia:
- Entrada principal: **5 V por USB-C ou borne** (fonte de parede 5 V / 1 A). No barrilete sem tomada, puxar 12 V e usar um conversor 12 → 5 V na caixa (módulo pronto), mantendo a placa igual.
- U4 MCP73831 carrega a 18650 a partir dos 5 V (corrente de 300 mA).
- Caminho de energia: com 5 V presente, a carga é alimentada pelos 5 V; sem 5 V, um MOSFET P (DMG2305UX) passa a bateria para a entrada do regulador.
- U3: regulador de baixa queda e baixo consumo próprio (AP2112K-3.3, 55 µA), que funciona de 3,5 V a 5,5 V na entrada.
- Divisor da bateria para o ADC, para avisar bateria fraca.

## 3. Pinagem do ESP32-C3-WROOM-02U

GPIO 2, 8 e 9 são pinos de boot e não podem receber pulso de hidrômetro, porque um reed fechado no boot travaria a placa.

| GPIO | Função | Observação |
|---|---|---|
| 0 | Hidrômetro 1 | |
| 1 | Hidrômetro 2 | |
| 3 | Hidrômetro 3 | |
| 5 | Hidrômetro 4 | |
| 6 | Hidrômetro 5 | |
| 7 | Hidrômetro 6 | |
| 10 | Hidrômetro 7 | |
| 20 | Hidrômetro 8 | (UART0 RX, livre porque o log vai pela USB) |
| 4 | ADC tensão da bateria | divisor 100 k / 100 k, chaveado por MOSFET para não descarregar |
| 21 | LED status | via 1 k |
| 2 | Detecção de 5 V presente | divisor; strap: pull-up 10 k mantém alto no boot |
| 8 | — | strap: pull-up 10 k |
| 9 | Botão BOOT / configuração Wi-Fi | pull-up 10 k |
| 18 / 19 | USB D− / D+ | |
| EN | Reset | pull-up 10 k + 1 µF, botão RESET |

## 4. Entradas de pulso

Hidrômetro com saída de pulso por reed (contato seco), 1 pulso por litro (ou 10 L, configurável por canal).

Cada entrada:
- borne de 2 vias (sinal, GND);
- pull-up de 10 k para 3,3 V;
- resistor série de 1 k + capacitor de 100 nF (filtro, constante de 0,1 ms) + diodo TVS de 3,3 V (PESD3V3L4UW cobre 4 entradas) contra surto no cabo;
- Schmitt trigger 74HC14 alimentado em 3,3 V (dois CIs para 8 canais) antes do GPIO;
- debounce de 20 ms no firmware.

Cabo até o hidrômetro: até 30 m, par trançado ou cabo blindado de 2 vias.

Vazão máxima de um ramal de 3/4" é de uns 30 L/min, ou 0,5 pulso por segundo. Contar isso é trivial para o ESP32.

## 5. Lista de componentes

| Ref | Componente | Símbolo KiCad | Encapsulamento |
|---|---|---|---|
| U1 | ESP32-C3-WROOM-02U (ou -02) | `RF_Module:ESP32-C3-WROOM-02U` | módulo |
| U3 | AP2112K-3.3 | `Regulator_Linear:AP2112K-3.3` | SOT-23-5 |
| U4 | MCP73831-2-OT (carregador Li-ion) | `Battery_Management:MCP73831-2-OT` | SOT-23-5 |
| U5, U6 | 74HC14 | `74xx:74HC14` | SOIC-14 |
| U7, U8 | PESD3V3L4UW (TVS 4 canais) | `Diode:PESD3V3L4UW` | SOT-665 |
| Q1 | DMG2305UX (MOSFET P, caminho de energia) | `Transistor_FET:DMG2305UX` | SOT-23 |
| Q2 | 2N7002 (chaveia divisor da bateria) | `Transistor_FET:2N7002` | SOT-23 |
| D1 | SS14 | `Diode:SS14` | SMA |
| BT1 | Suporte 18650 para PCB | `Device:Battery_Cell` | THT |
| J1 | Borne 2 vias 5 V | `Connector:Screw_Terminal_01x02` | THT 3,5 mm |
| J2 | USB-C 16 pinos | `Connector:USB_C_Receptacle_USB2.0_16P` | SMD |
| J3–J10 | Borne 2 vias por hidrômetro | `Connector:Screw_Terminal_01x02` | THT 3,5 mm |
| LED1, LED2 | Status, carga | `Device:LED` | 0603 |
| SW1, SW2 | BOOT, RESET | `Switch:SW_Push` | SMD |
| R/C | passivos | `Device:R`, `Device:C` | 0603 |

## 6. Regras de layout

- Bornes dos hidrômetros numa borda só, numerados de 1 a 8 no silk.
- Proteção (TVS, RC) colada aos bornes, antes de qualquer trilha longa.
- Suporte da 18650 longe do módulo e do regulador (calor).
- Antena: U.FL na borda (barrilete costuma ter laje e caixa d'água no caminho do sinal).
- Furos para fixação no fundo da caixa IP54; prensa-cabos para os cabos dos hidrômetros.

## 7. Pontos a confirmar

1. Símbolos `Transistor_FET:DMG2305UX` e `Battery_Management:MCP73831-2-OT`: conferir nomes exatos na biblioteca (a família foi encontrada).
2. Modelo do hidrômetro com saída de pulso disponível na região (pulsos por litro, tipo de saída: reed ou coletor aberto).
3. Pinos de boot do ESP32-C3 (2, 8, 9): conferir no datasheet que o divisor de 5 V no GPIO2 mantém nível alto no boot.
4. Consumo real em sono leve com 8 entradas (medir na bancada) para calcular a autonomia da bateria.
5. Se no barrilete não houver tomada: fonte 12 V com cabo e conversor 12 → 5 V na caixa.
