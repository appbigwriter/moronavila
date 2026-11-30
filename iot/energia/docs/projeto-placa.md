# Projeto da placa: medidor de energia (rev. A)

> Desde 30/11/2026 esta placa é a **alternativa**, não o caminho principal: a medição passou para disjuntores Aitek Alpha-705 (ver `requisitos.md`). Arquivos da placa em `../alternativa-placa-propria/`.

Status: especificação pronta para gerar o esquemático (30/11/2026).
Base: [requisitos.md](requisitos.md) e [../../_comum/medicao-por-unidade.md](../../_comum/medicao-por-unidade.md).

A placa não mede nada sozinha: ela é o "concentrador" Wi-Fi de 1 a 8 medidores PZEM-016 ligados num barramento RS485. A mesma placa serve junto a um quarto (1 ou 2 PZEM) ou no quadro elétrico (até 8 PZEM). A medição de energia fica dentro do PZEM, que já é isolado da rede.

Duas camadas, cerca de 60 × 45 mm, para caixa de trilho DIN de 4 módulos (ou caixa plástica de sobrepor).

## 1. Blocos

```
Rede 127/220 V ─► F1 fusível 500 mA ─► RV1 varistor ─► PS1 HLK-PM01 (isolado, 5 V / 600 mA) ─► +5V
USB-C (bancada) ─► D2 SS14 ────────────────────────────────────────────────────────────────┘ (D1 SS14 na saída do PS1)
+5V ─► U2 AP2112K-3.3 ─► +3V3 ─► U1 ESP32-C3-WROOM-02U (antena externa) ─► Wi-Fi
                                   │ UART1 + DE/RE
                                   ▼
                          U3 SP3485EN (RS485, 3,3 V) ─► J3 borne A/B/GND ─► PZEM-016 #1 … #8
```

- ESP32-C3-WROOM-02U, com conector U.FL e antena externa, porque quadro elétrico metálico bloqueia o Wi-Fi. Para instalação em caixa plástica junto ao quarto, montar a variante WROOM-02 (antena na placa), que tem o mesmo footprint.
- Os PZEM-016 são alimentados pelo próprio lado AC do circuito que medem. O barramento RS485 só leva dados.

## 2. Pinagem do ESP32-C3-WROOM-02U

| GPIO | Função | Observação |
|---|---|---|
| 0 | livre (expansão) | |
| 1 | livre (expansão) | |
| 2 | — | strap: pull-up 10 k |
| 3 | LED status (verde) | via 1 k |
| 4 | LED erro/comunicação (vermelho) | via 1 k |
| 5 | I²C SDA (expansão, display opcional) | pull-up 4,7 k |
| 6 | I²C SCL (expansão) | pull-up 4,7 k |
| 7 | RS485 DE/RE (U3) | pull-down 10 k (receptor ligado no boot) |
| 8 | — | strap: pull-up 10 k |
| 9 | Botão BOOT / configuração Wi-Fi | pull-up 10 k (strap: alto no boot) |
| 10 | Detecção de rede presente (opcional) | divisor do 5 V |
| 18 / 19 | USB D− / D+ | gravação e log |
| 20 | UART1 RX ← RS485 RO | |
| 21 | UART1 TX → RS485 DI | |
| EN | Reset | pull-up 10 k + 1 µF, botão RESET |

## 3. Lista de componentes

Símbolos verificados na biblioteca do KiCad 10.0.8.

| Ref | Componente | Símbolo KiCad | Encapsulamento |
|---|---|---|---|
| U1 | ESP32-C3-WROOM-02U (ou -02) | `RF_Module:ESP32-C3-WROOM-02U` | módulo |
| U2 | AP2112K-3.3 (600 mA) | `Regulator_Linear:AP2112K-3.3` | SOT-23-5 |
| U3 | SP3485EN (RS485 3,3 V) | `Interface_UART:SP3485EN` | SOIC-8 |
| PS1 | HLK-PM01 (AC-DC 5 V 3 W, isolado) | `Converter_ACDC:HLK-PM01` | THT |
| F1 | Fusível 500 mA lento, porta-fusível 5×20 ou fusível PCB | `Device:Fuse` | THT |
| RV1 | Varistor 14D431K (275 Vac, serve para 127 e 220 V) | `Device:Varistor` | THT 14 mm |
| D1, D2 | SS14 (OR-ing 5 V) | `Diode:SS14` | SMA |
| D3 | SMAJ6.5CA (TVS no A/B do RS485) — ou SM712 | `Diode:SMAJ*` | SMA |
| J1 | Borne 2 vias 5,08 mm (L, N) | `Connector:Screw_Terminal_01x02` | THT |
| J2 | USB-C 16 pinos (bancada) | `Connector:USB_C_Receptacle_USB2.0_16P` | SMD |
| J3 | Borne 3 vias 3,5 mm (A, B, GND) | `Connector:Screw_Terminal_01x03` | THT |
| J4 | Expansão I²C 4 vias (3V3, GND, SDA, SCL) | `Connector_Generic:Conn_01x04` | JST-SH |
| JP1 | Jumper terminação 120 Ω | `Jumper:SolderJumper_2_Open` | SMD |
| R | 120 Ω (terminação), 2× 680 Ω (polarização A/B), pull-ups | `Device:R` | 0603 |
| LED1, LED2 | Verde, vermelho | `Device:LED` | 0603 |
| SW1, SW2 | BOOT, RESET | `Switch:SW_Push` | SMD |
| ANT | Antena 2,4 GHz com cabo U.FL (fora da placa, sai pela caixa) | — | — |

## 4. Barramento RS485 e PZEM-016

- Endereço Modbus de cada PZEM-016 de 1 a 8, gravado uma vez pela própria placa (modo instalação, um PZEM ligado por vez).
- 9600 baud, 8N1. Leitura de cada PZEM a cada 10 s; envio do acumulado a cada 5 min (ver documento comum).
- Terminação de 120 Ω só na placa e no último PZEM da linha (JP1 fechado na placa).
- Polarização (fail-safe) de 680 Ω em A e B na placa.
- Cabo: par trançado (um par de cabo de rede serve), até 100 m.
- Registros lidos: tensão, corrente, potência, energia (Wh), frequência, fator de potência e alarme.

## 5. Regras de layout

- Área da rede (J1, F1, RV1, entrada do PS1) separada da lógica por 6 mm (isolação reforçada para 220 V), com recorte (slot) na placa entre os lados.
- Nenhuma trilha de lógica passa por baixo do PS1.
- Antena: com WROOM-02U, conector U.FL na borda; com WROOM-02, antena na borda com área de exclusão.
- RS485: TVS e borne juntos, perto da borda.
- Silk: "PERIGO 127/220 V" na área da rede.

## 6. Firmware (resumo)

- Biblioteca `MoronaIoT` (Wi-Fi, MQTT com usuário e senha no broker local da VLAN 40, página local, configuração por AP).
- Leitura Modbus (biblioteca `4-20ma/ModbusMaster` ou implementação própria), mapa canal → endereço PZEM em NVS.
- Total acumulado por canal gravado na flash (LittleFS) a cada envio; fila de 7 dias sem rede.
- Página local: leitura de cada canal, endereço do PZEM, sinal Wi-Fi, último envio.

## 7. Pontos a confirmar

1. Mapa de registros do PZEM-016 (é o mesmo do PZEM-004T v3, conferir no manual do fabricante Peacefair).
2. Se o PZEM-016 aceita a troca de endereço com outros no barramento ou precisa estar sozinho.
3. Folga de isolação do HLK-PM01 e distância mínima conforme a norma para 220 V.
4. Medir no local se o chuveiro de cada quarto tem circuito próprio (1 ou 2 canais por quarto).
5. Caixa DIN de 4 módulos: conferir dimensões internas antes de fechar o contorno da placa.
