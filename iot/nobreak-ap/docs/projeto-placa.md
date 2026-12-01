# Projeto da placa: mini nobreak 12 V (rev. A)

Status: especificação pronta para gerar o esquemático (30/11/2026), saída 12 V. A opção de saída PoE 24 V fica para a rev. B, depois de saber os modelos dos APs.
Base: [requisitos.md](requisitos.md).

Duas camadas, cerca de 80 × 60 mm. Caixa IP65 com o pacote 4S2P de 18650 LiFePO4 ao lado da placa.

## 1. Blocos

```
Fonte 15 V / 2 A (substitui a fonte 12 V original) ─► J1 ─► F1 ─► D1 TVS
   ├─► U3 carregador 4S LiFePO4 (14,2 V, 1 A) ─► BMS 4S (módulo) ─► pacote 4S2P ─┐
   └─► U2 TPS54202 (buck, 13,6 V / 2 A) ─► ideal diode U4 (LTC4412 + PMOS) ─┐     │
                                                                           ├──► Q3 chave de saída ─► J3 saída 12 V (12–14,4 V)
pacote 4S2P ─► R shunt 10 mΩ (U5 INA226) ─► ideal diode U6 (LTC4412 + PMOS) ─┘
+VSYS ─► U7 regulador 3,3 V (AP63203WU) ─► U1 ESP32-C3-WROOM-02
```

- **Com energia:** a fonte alimenta a saída por U2 (13,6 V) e carrega a bateria por U3. Como 13,6 V é maior que a tensão de repouso da bateria (cerca de 13,3 V), o diodo ideal da bateria fica bloqueado.
- **Sem energia:** o diodo ideal da bateria conduz na hora, sem intervalo. A saída passa a ser a tensão da bateria (14,4 V cheia, 12 V vazia), dentro da faixa de equipamentos de 12 V.
- **Q3 (MOSFET P de potência + driver):** a placa corta a saída quando a bateria chega a 11,6 V, antes do BMS, e religa quando a energia volta.
- O ESP32 e o INA226 ficam ligados em VSYS (o maior entre fonte e bateria), então continuam informando durante a queda.

## 2. Pinagem ESP32-C3-WROOM-02

| GPIO | Função |
|---|---|
| 5 / 6 | I²C SDA / SCL (INA226) |
| 7 | ALERT do INA226 (sobrecorrente, subtensão) |
| 3 | Q3: liga/desliga a saída (pull-down: saída ligada por padrão, ver nota) |
| 4 | Habilita o carregador U3 (desliga carga fora de 0–45 °C) |
| 0 | ADC: NTC do pacote |
| 1 | ADC: tensão da fonte (presença de energia), divisor |
| 10 | LED status (verde) |
| 21 | LED bateria/alerta (vermelho) |
| 9 | Botão BOOT / configuração |
| 18 / 19 | USB |
| 2, 8 | strap: pull-up |

Nota sobre Q3: com o ESP32 travado ou desligado, a saída **fica ligada** (prioridade é manter a câmera/AP funcionando). Quem protege a bateria nesse caso é o BMS.

## 3. Componentes principais

| Ref | Componente | Símbolo KiCad |
|---|---|---|
| U1 | ESP32-C3-WROOM-02 | `RF_Module:ESP32-C3-WROOM-02` |
| U2 | TPS54202DDC (buck 2 A, até 28 V) | `Regulator_Switching:TPS54202DDC` |
| U3 | Carregador multicélula: BQ24650 ou CN3722, ajustado para 14,2 V (0,1 %) / 1 A | confirmar ou criar símbolo em `_comum/kicad-lib` |
| U4, U6 | LTC4412 (controlador de diodo ideal) + PMOS AO3401A ou DMP3013SFV | `Power_Management:LTC4412xS6`, `Transistor_FET:AO3401A` |
| U5 | INA226 + shunt 10 mΩ 1% | `Sensor_Energy:INA226` (confirmar pasta) |
| U7 | AP63203WU | `Regulator_Switching:AP63203WU` |
| Q3 | MOSFET P 30 V / 10 A + NPN de acionamento | `Transistor_FET:DMP3013SFV` |
| RT1 | NTC 10 k no pacote (cabo) | `Device:Thermistor_NTC` |
| BMS | Módulo BMS 4S LiFePO4 com balanceamento, 10 A | fora da placa (no pacote) |
| J1 | P4 fêmea + borne (entrada 15 V) | |
| J2 | Borne/XT30 para o pacote (B+, B−) + 2 vias do NTC | |
| J3 | P4 macho + borne (saída 12 V) | |
| F1, F2, F3 | F1: polyfuse 3 A na entrada. F2: fusível SMD 7,5 A no J2 (pacote). F3: polyfuse 3 A na saída J3 | `Device:Polyfuse`, `Device:Fuse` |

## 4. Autonomia e dimensionamento

| Carga | Pacote 4S2P LiFePO4 (≈ 38 Wh, 30 Wh úteis) |
|---|---|
| 5 W (câmera de dia) | ~6 h |
| 10 W (AP ou câmera com IR) | ~3 h |
| 15 W (AP + câmera juntos) | ~2 h → usar 4S3P |

O ESP32 estima a autonomia em tempo real (energia restante ÷ potência média dos últimos 5 min).

## 5. Firmware (resumo)

- Lê o INA226 a cada 1 s; integra Wh carregados e descarregados (contador de carga) e recalibra em 100% quando o carregador termina.
- Publica a cada 1 min com energia, a cada 10 s durante a queda, e imediatamente em cada mudança (queda, volta, corte).
- Teste de autonomia sob demanda pelo aplicativo: corta a fonte por software (desliga U2 pelo pino EN) por X minutos e mede quanto a bateria cai, sem esperar uma queda real.
- Corte da saída a 11,6 V; religa com a fonte de volta e bateria acima de 12,8 V.

## 6. Regras de layout

- Caminho de potência (entrada → diodos ideais → Q3 → saída) com trilhas largas (2 A contínuos, 5 A de pico) e plano de cobre.
- Shunt do INA226 com ligação Kelvin.
- Regulador e carregador longe do NTC e do pacote.

## 7. Pontos a confirmar

1. Modelos e alimentação dos APs externos (decide se entra a rev. B com saída PoE 24 V).
2. Consumo real de cada câmera externa com infravermelho ligado (define 4S2P ou 4S3P).
3. Escolha do carregador U3 (BQ24650 tem símbolo provável na biblioteca; CN3722 é mais simples mas precisa de símbolo próprio).
4. Disponibilidade de 18650 LiFePO4 no Brasil; alternativa: 26650 LiFePO4 (3.000 mAh, menos células).
