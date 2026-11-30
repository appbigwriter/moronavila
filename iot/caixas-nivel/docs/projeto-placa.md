# Projeto da placa: controlador de bombas (rev. A)

Status: especificação pronta para gerar o esquemático (30/11/2026), com as suposições da seção 7.
Base: [requisitos.md](requisitos.md).

Uma placa só, fabricada duas vezes e montada de forma diferente em cada lugar:

| Montagem | Onde | Bombas | Entradas usadas |
|---|---|---|---|
| **Cima** | 3º andar, junto à caixa R e à B4 | B4 (½ CV) | 19 sensores XKC-Y25 das caixas, boia mínima da R, pressostato da B4 |
| **Baixo** | junto às cisternas | B1, B2, B3 (1 CV) | 2 transdutores 4–20 mA das cisternas, boias mínimas, pressostato da B1 |

As duas falam entre si por ESP-NOW (só a faixa da caixa R desce) e com o sistema pelo Wi-Fi. Nenhum fio liga o 3º andar ao térreo.

Duas camadas, cerca de 120 × 80 mm, caixa IP65 com prensa-cabos.

## 1. Blocos

```
Rede 127/220 V ─► F1 ─► RV1 ─► PS1 IRM-10-24 (24 V / 10 W, isolada) ─► +24V
+24V ─► U2 AP63203WU (buck) ─► +3V3 ─► U1 ESP32-S3-MINI-1U (antena externa)
+24V ─► bornes de alimentação dos sensores XKC-Y25 (polyfuse por grupo de 8)
+24V ─► laços 4–20 mA (2) ─► shunt 150 Ω ─► U3 ADS1115
+24V ─► bobinas K1–K6 (G5LE-1 24 V) ◄─ U4 ULN2003A ◄─ U1
24 entradas digitais ─► proteção (R série, TVS, RC) ─► U6/U7 MCP23017 (I²C, 0x20/0x21) ─► U1
U1 ─► U5 SP3485 ─► RS485 ─► PZEM-016 (1 em cima, 3 embaixo)
```

## 2. Entradas digitais (sensores e boias)

24 entradas iguais, numeradas no silk. O XKC-Y25 usado é a versão **NPN** (saída coletor aberto, alimentação 5–24 V, cabo de 3 vias: marrom +24 V, azul GND, amarelo sinal).

Cada entrada:
- borne de 3 vias (+24 V, GND, sinal) para o sensor, ou 2 vias para boia/pressostato (contato seco entre sinal e GND);
- pull-up de 10 k para 3,3 V no sinal (o coletor aberto puxa para GND quando detecta água);
- resistor série de 1 k + 100 nF + TVS de 3,3 V (proteção do cabo);
- leitura pelo MCP23017, com interrupção para o ESP32 quando qualquer entrada muda;
- LED indicador por entrada é opcional (ocupa espaço; avaliar no layout).

Distribuição na montagem de cima:
| Entradas | Uso |
|---|---|
| 1–16 | caixas de serviço 1 a 8: sensor 30% e sensor 90% |
| 17–19 | caixa R: 15%, 60%, 95% |
| 20 | boia mínima da R (também em série com o contator da B4) |
| 21 | pressostato da B4 |
| 22–24 | reserva |

Na montagem de baixo, as entradas 1–4 recebem as boias mínimas das cisternas, o pressostato da B1 e reserva.

## 3. Relés

Seis relés G5LE-1 (10 A / 250 Vac, bobina 24 V), em pares por bomba, chaveando só a bobina do contator:

| Relé | Contato | Função |
|---|---|---|
| K1 / K3 / K5 | NA | liga a bomba (comando) |
| K2 / K4 / K6 | NF | bloqueia a bomba (em série) |

Em cima usa só K1/K2 (B4). Embaixo usa os seis (B1, B2, B3). Na fase de transição, embaixo, o NA de B1 fica em paralelo com a boia atual. Relés soltos no boot (pull-down nas entradas do ULN2003A).

Lado dos contatos separado da lógica por 6 mm, com recorte na placa; bornes de 5,08 mm.

## 4. Pinagem ESP32-S3-MINI-1U (N8, sem PSRAM)

| GPIO | Função |
|---|---|
| 1, 2, 4, 5, 6, 7 | K1–K6 (ULN2003A, pull-down 10 k) |
| 8 / 9 | I²C SDA / SCL (ADS1115, MCP23017 ×2) |
| 10 | INT dos MCP23017 (wired-OR) |
| 11 | ALERT do ADS1115 |
| 14 / 15 | LED status / LED falha |
| 16 | RS485 DE/RE |
| 17 / 18 | RS485 TX / RX |
| 19 / 20 | USB |
| 0 | botão BOOT / configuração |
| 3, 45, 46 | strap: não usar |

## 5. Componentes principais

Símbolos conferidos na biblioteca do KiCad 10.0.8.

| Ref | Componente | Símbolo KiCad |
|---|---|---|
| U1 | ESP32-S3-MINI-1U | `RF_Module:ESP32-S3-MINI-1U` |
| U2 | AP63203WU | `Regulator_Switching:AP63203WU` |
| U3 | ADS1115IDGS | `Analog_ADC:ADS1115IDGS` |
| U4 | ULN2003A | `Transistor_Array:ULN2003A` |
| U5 | SP3485EN | `Interface_UART:SP3485EN` |
| U6, U7 | MCP23017 (SO-28) | `Interface_Expansion:MCP23017x-x-SO` |
| K1–K6 | G5LE-1 24 V | `Relay:G5LE-1` |
| PS1 | IRM-10-24 | `Converter_ACDC:IRM-10-24` |
| F1, RV1 | fusível 500 mA, varistor 14D431K | `Device:Fuse`, `Device:Varistor` |
| F2–F4 | polyfuse 200 mA (alimentação dos sensores, 3 grupos de 8) | `Device:Polyfuse` |
| D | TVS 3,3 V por entrada (PESD3V3L4UW, 4 por CI) | `Diode:PESD3V3L4UW` |
| J | bornes 3 vias 3,5 mm (entradas), 2 vias 5,08 mm (relés, rede) | `Connector:Screw_Terminal_01x03`, `_01x02` |

Consumo dos sensores: 19 × ~5 mA × 24 V ≈ 2,3 W. Com relés ligados (2 × 0,4 W) e o ESP32 (~1 W), cabe nos 10 W da IRM-10-24.

## 6. Firmware (resumo)

- Mesmo firmware nas duas montagens; o papel (`cima`/`baixo`) e o mapa de entradas ficam na configuração (NVS), editável pela página local.
- Cima: lógica da B4; envia a faixa da R para a placa de baixo a cada mudança e a cada 1 min.
- Baixo: lógica de B1, B2, B3; se ficar 10 min sem notícia da placa de cima, não liga B1 sozinha e avisa.
- Coerência dos sensores: "cheia" ligado com "precisa de água" desligado ao mesmo tempo é impossível; marca o par como com defeito e avisa.
- Filtro: uma entrada só muda de estado depois de 5 s estável (a água balança quando a torneira de boia está aberta).
- Watchdog ativo; ao reiniciar, todos os relés começam soltos.

## 7. Suposições e pontos a confirmar

1. XKC-Y25 versão NPN, 5–24 V. Testar numa caixa real antes de comprar os 19: parede de 5 a 10 mm deve funcionar; caixa muito grossa ou com camada de ar não.
2. Tensão das bobinas dos contatores (127 ou 220 V). Os relés servem para as duas.
3. Circuito elétrico no 3º andar para a B4 e para a placa de cima.
4. Como B2 e B3 são comandadas hoje (se não houver automático, o NA fica no lugar da chave).
5. Profundidade das cisternas (transdutor 0–3 ou 0–5 mca).
6. Teste de alcance do ESP-NOW entre o 3º andar e o local das bombas antes de fabricar (dois ESP32 de desenvolvimento bastam).
7. Hidráulica de B3 (troca automática só se ela estiver ligada às duas linhas).
