# -*- coding: utf-8 -*-
"""
Mini nobreak 12 V (rev. A): circuito em SKiDL.

Gera:
  nobreak.net        netlist KiCad (entrada do kinet2pcb / pcbnew)
  nobreak_sch/       esquemático KiCad 10 (se o pacote schematizer conseguir desenhar)

Rodar (Python com skidl 3 e schematizer):
  python nobreak.py            -> netlist + ERC do SKiDL
  python nobreak.py --sch      -> também tenta gerar o .kicad_sch

Especificação: ../docs/projeto-placa.md. Escolhas que não estão lá estão em
../docs/pendencias.md (cada uma com o motivo).

Regra de projeto: o corte da saída (Q3) só acontece enquanto o ESP32 gera um
sinal PWM em IO3 (bomba de carga D7/D8 -> Q5 -> Q4). Sinal parado em 0 ou em 1,
ou pino flutuando, deixa a saída ligada. Vale para reset e ESP32 desligado, e
é por isso que o firmware não usa deep sleep depois do corte. Com o ESP32
travado só vale em parte: o PWM do LEDC continua em hardware (a saída segue
cortada) e, se o watchdog reiniciar, rtc_cortada restaura o corte.
"""

import builtins
import os
import sys

KICAD = r"C:/Users/OEM/AppData/Local/Programs/KiCad/10.0/share/kicad"
for var in ("KICAD10_SYMBOL_DIR", "KICAD_SYMBOL_DIR"):
    os.environ.setdefault(var, KICAD + "/symbols")
for var in ("KICAD10_FOOTPRINT_DIR", "KICAD_FOOTPRINT_DIR"):
    os.environ.setdefault(var, KICAD + "/footprints")

from skidl import (  # noqa: E402
    ERC,
    KICAD10,
    POWER,
    Net,
    Part,
    generate_netlist,
    generate_schematic,
    set_default_tool,
)

set_default_tool(KICAD10)
circuito = builtins.default_circuit  # criado pelo skidl na importação
NC = circuito.NC
AQUI = os.path.dirname(os.path.abspath(__file__))

# ---------------------------------------------------------------- footprints
FP_R0603 = "Resistor_SMD:R_0603_1608Metric"
FP_R1206 = "Resistor_SMD:R_1206_3216Metric"
FP_C0603 = "Capacitor_SMD:C_0603_1608Metric"
FP_C0805 = "Capacitor_SMD:C_0805_2012Metric"
FP_C1206 = "Capacitor_SMD:C_1206_3216Metric"
FP_C1210 = "Capacitor_SMD:C_1210_3225Metric"
FP_LED = "LED_SMD:LED_0603_1608Metric"
FP_SOT23 = "Package_TO_SOT_SMD:SOT-23"


def R(valor, fp=FP_R0603, **kw):
    return Part("Device", "R", value=valor, footprint=fp, **kw)


def C(valor, fp=FP_C0603, **kw):
    return Part("Device", "C", value=valor, footprint=fp, **kw)


# ---------------------------------------------------------------- redes
gnd = Net("GND")
vin_raw = Net("VIN_RAW")      # conector de entrada, antes do polyfuse
vin = Net("VIN")              # 15 V depois de F1 / D1
vin_chg = Net("VIN_CHG")      # entrada do carregador, depois do diodo de bloqueio
v_buck = Net("V_BUCK")        # saída do TPS54202 (13,7 V)
vbat_pack = Net("VBAT_PACK")  # B+ do pacote (lado do pacote do shunt)
vbat = Net("VBAT")            # B+ do lado da placa (depois do shunt)
v_bus = Net("V_BUS")          # barramento OR dos diodos ideais
v_out = Net("V_OUT")          # saída J3, depois de Q3
vsys = Net("VSYS")            # maior entre VIN e VBAT (alimenta o 3,3 V)
v3 = Net("+3V3")
for n in (gnd, vin, vbat, v3, vsys, v_buck):
    n.drive = POWER

# ============================================================ entrada 15 V
j1 = Part("Connector", "Barrel_Jack_Switch", ref="J1", value="Entrada 15V 2A",
          footprint="Connector_BarrelJack:BarrelJack_Horizontal")
j1[1] += vin_raw
j1[2] += gnd
j1[3] += gnd
j5 = Part("Connector", "Screw_Terminal_01x02", ref="J5", value="Entrada 15V (borne)",
          footprint="TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal")
j5[1] += vin_raw
j5[2] += gnd

f1 = Part("Device", "Polyfuse", ref="F1", value="3A hold 1812",
          footprint="Fuse:Fuse_1812_4532Metric")
f1[1] += vin_raw
f1[2] += vin
# TVS unidirecional: pino 1 = catodo. Com a fonte invertida ele conduz e abre F1.
d1 = Part("Diode", "SMAJ18A", ref="D1", footprint="Diode_SMD:D_SMA")
d1[1] += vin
d1[2] += gnd
c_in_bulk = Part("Device", "C_Polarized", ref="C1", value="47uF 35V",
                 footprint="Capacitor_SMD:CP_Elec_8x10")
c_in_bulk[1] += vin
c_in_bulk[2] += gnd

# Presença de energia: divisor de VIN para IO1 (ADC). 18 V -> 2,35 V.
r_vs_top, r_vs_bot = R("100k"), R("15k")
v_sense = Net("VIN_SENSE")
vin & r_vs_top & v_sense & r_vs_bot & gnd
c_vs = C("100nF")
c_vs[1] += v_sense
c_vs[2] += gnd

# ============================================================ U2: buck 13,7 V
u2 = Part("Regulator_Switching", "TPS54202DDC", ref="U2")
u2["VIN"] += vin
u2["GND"] += gnd
c_u2_in1, c_u2_in2 = C("10uF 35V", FP_C1210), C("100nF 50V")
for c in (c_u2_in1, c_u2_in2):
    c[1] += vin
    c[2] += gnd
sw2 = Net("SW_BUCK")
u2["SW"] += sw2
c_boot2 = C("100nF")
c_boot2[1] += u2["BOOT"]
c_boot2[2] += sw2
l2 = Part("Device", "L", ref="L2", value="10uH 4A",
          footprint="Inductor_SMD:L_Bourns_SRN8040TA")
l2[1] += sw2
l2[2] += v_buck
# VOUT = 0,596 V x (1 + 220k/10k) = 13,71 V
r_fb_top, r_fb_bot = R("220k 1%"), R("10k 1%")
fb2 = Net("FB_BUCK")
v_buck & r_fb_top & fb2 & r_fb_bot & gnd
u2["FB"] += fb2
for _ in range(2):
    c = C("22uF 25V", FP_C1210)
    c[1] += v_buck
    c[2] += gnd
# EN: flutuando = ligado (pull-up interno). Q6 só desliga U2 no teste de autonomia.
en2 = Net("EN_BUCK")
u2["EN"] += en2
q6 = Part("Transistor_FET", "BSS138", footprint=FP_SOT23, ref="Q6")
q6["D"] += en2
q6["S"] += gnd
buck_off = Net("BUCK_OFF")    # IO10, alto = U2 desligado
q6["G"] += buck_off
r_q6 = R("100k")              # pull-down: ESP32 desligado -> U2 ligado
r_q6[1] += buck_off
r_q6[2] += gnd

# ============================================================ diodos ideais
def diodo_ideal(ref_u, ref_q, entrada, saida, ctl):
    u = Part("Power_Management", "LTC4412xS6", ref=ref_u)
    q = Part("Transistor_FET", "DMP3013SFV", ref=ref_q)
    u["VIN"] += entrada
    u["SENSE"] += saida
    u["GND"] += gnd
    u["CTL"] += ctl
    u["STAT"] += NC  # não usado (ver pendências)
    # PMOS de diodo ideal: dreno na entrada, fonte na saída (lado SENSE). Assim
    # o diodo de corpo conduz entrada -> saída e bloqueia o caminho inverso.
    q["D"] += entrada
    q["S"] += saida
    q["G"] += u["GATE"]
    c = C("100nF 50V")
    c[1] += entrada
    c[2] += gnd
    return u, q


# U4: fonte (buck) -> barramento. CTL em GND: sempre ativo.
u4, q1 = diodo_ideal("U4", "Q1", v_buck, v_bus, gnd)
# U6: bateria -> barramento. CTL alto (buck ligado) desliga o PMOS para a
# bateria não alimentar a carga nem segurar o carregador em CV com o buck
# presente. Na queda, V_BUCK cai, CTL vai a 0 e o PMOS conduz; até lá o diodo
# de corpo de Q2 conduz, então não há interrupção na saída.
ctl_bat = Net("CTL_BAT")
r_ctl_top, r_ctl_bot = R("100k"), R("47k")
v_buck & r_ctl_top & ctl_bat & r_ctl_bot & gnd
u6, q2 = diodo_ideal("U6", "Q2", vbat, v_bus, ctl_bat)
for _ in range(2):
    c = C("22uF 25V", FP_C1210)
    c[1] += v_bus
    c[2] += gnd

# ============================================================ Q3: chave de saída
# PMOS no lado alto. Q4 (NPN) puxa o gate para GND -> saída ligada.
# Q4 tem pull-up de base em VSYS (não no +3V3): ligado por padrão, mesmo com o
# regulador de 3,3 V ou o ESP32 em falha.
# Q5 (NPN) curto-circuita a base de Q4 -> saída desligada. Q5 só conduz
# enquanto a bomba de carga D7/D8 recebe PWM (~10 kHz) em IO3.
q3 = Part("Transistor_FET", "DMP3013SFV", ref="Q3")
q3["S"] += v_bus
q3["D"] += v_out
g3 = Net("GATE_OUT")
q3["G"] += g3
r_gs3 = R("100k")             # gate-source: desliga quando Q4 abre
r_gs3[1] += v_bus
r_gs3[2] += g3
r_g3 = R("10k")               # Vgs ~ -12,5 V com 13,7 V (DMP3013SFV: +/-25 V)
q4 = Part("Transistor_BJT", "MMBT3904", footprint=FP_SOT23, ref="Q4")
g3 & r_g3 & q4["C"]
q4["E"] += gnd
b4 = Net("Q4_BASE")
q4["B"] += b4
r_b4 = R("100k")              # ~0,14 mA de base com VSYS a 15 V
r_b4[1] += vsys
r_b4[2] += b4
q5 = Part("Transistor_BJT", "MMBT3904", footprint=FP_SOT23, ref="Q5")
q5["C"] += b4
q5["E"] += gnd
out_pwm = Net("OUT_OFF_PWM")  # IO3
pump_a, pump_b, b5 = Net("PUMP_A"), Net("PUMP_B"), Net("Q5_BASE")
c_pump = C("100nF")
c_pump[1] += out_pwm
c_pump[2] += pump_a
d7 = Part("Diode", "1N4148W", footprint="Diode_SMD:D_SOD-123", ref="D7")   # grampo: anodo em GND
d7["A"] += gnd
d7["K"] += pump_a
d8 = Part("Diode", "1N4148W", footprint="Diode_SMD:D_SOD-123", ref="D8")   # retificador
d8["A"] += pump_a
d8["K"] += pump_b
c_hold = C("1uF")
c_hold[1] += pump_b
c_hold[2] += gnd
r_hold = R("100k")             # descarga: PWM parado -> Q5 abre em ~0,1 s
r_hold[1] += pump_b
r_hold[2] += gnd
r_b5 = R("10k")
pump_b & r_b5 & b5
q5["B"] += b5
r_io3 = R("100k")             # pull-down em IO3 (spec)
r_io3[1] += out_pwm
r_io3[2] += gnd

j3 = Part("Connector", "Screw_Terminal_01x02", ref="J3", value="Saida 12V",
          footprint="TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal")
out_j3 = Net("OUT_J3")   # J3 depois do polyfuse
# Polyfuse 3 A de manutenção (1812, 16 V ou mais) na saída: curto no cabo da carga.
f3 = Part("Device", "Polyfuse", ref="F3", value="3A hold 1812 16V",
          footprint="Fuse:Fuse_1812_4532Metric")
f3[1] += v_out
f3[2] += out_j3
j3[1] += out_j3
j3[2] += gnd
c_out = C("10uF 25V", FP_C1210)
c_out[1] += v_out
c_out[2] += gnd

# ============================================================ bateria e shunt
j2 = Part("Connector", "Screw_Terminal_01x02", ref="J2", value="Pacote 4S2P (B+ B-)",
          footprint="TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal")
bat_j2 = Net("BAT_J2")   # J2 antes do fusível
j2[1] += bat_j2
j2[2] += gnd
# Fusível SMD 7,5 A (1812, ex.: Littelfuse 0451 7.5) junto ao J2: protege o
# cabo e a trilha contra curto no pacote ou na placa, além do BMS.
f2 = Part("Device", "Fuse", ref="F2", value="7.5A 32V 1812 SMD",
          footprint="Fuse:Fuse_1812_4532Metric")
f2[1] += bat_j2
f2[2] += vbat_pack
# Shunt Kelvin 4 terminais: 1 e 4 = força, 2 e 3 = sensores.
rs = Part("Device", "R_Shunt", ref="RS1", value="10m 1% 1W",
          footprint="Resistor_SMD:R_Shunt_Vishay_WSK2512_6332Metric_T1.19mm")
rs[1] += vbat
rs[4] += vbat_pack
sns_p, sns_n = Net("SHUNT_P"), Net("SHUNT_N")
rs[2] += sns_p        # lado da placa
rs[3] += sns_n        # lado do pacote

# INA226: corrente positiva = carga (placa -> pacote); negativa = descarga.
u5 = Part("Sensor_Energy", "INA226", ref="U5")
u5["Vin+"] += sns_p
u5["Vin-"] += sns_n
u5["Vbus"] += vbat
u5["VS"] += v3
u5["GND"] += gnd
u5["A0"] += gnd       # endereço 0x40
u5["A1"] += gnd
sda, scl, ina_alert = Net("I2C_SDA"), Net("I2C_SCL"), Net("INA_ALERT")
u5["SDA"] += sda
u5["SCL"] += scl
u5["~{Alert}"] += ina_alert
c_ina = C("100nF")
c_ina[1] += v3
c_ina[2] += gnd
c_ina_f = C("100nF")  # filtro diferencial do shunt
c_ina_f[1] += sns_p
c_ina_f[2] += sns_n
for net in (sda, scl, ina_alert):
    r = R("4k7" if net is not ina_alert else "10k")
    r[1] += v3
    r[2] += net

# ============================================================ U3: carregador BQ24650
# 4S LiFePO4: 14,4 V / 1 A. Valores de referência: datasheet TI SLUSA75B.
u3 = Part("Battery_Management", "BQ24650", ref="U3")
d_chg = Part("Diode", "SS34", footprint="Diode_SMD:D_SMA", ref="D2")      # bloqueio: bateria não volta para VIN
d_chg["A"] += vin
d_chg["K"] += vin_chg
c_chg_in = C("10uF 35V", FP_C1210)
c_chg_in[1] += vin_chg
c_chg_in[2] += gnd
vcc3 = Net("CHG_VCC")
vcc3.drive = POWER
r_vcc = R("10", FP_R1206)                   # 10 ohm + 1 uF no VCC (datasheet)
vin_chg & r_vcc & vcc3
u3["VCC"] += vcc3
c_vcc = C("1uF 35V", FP_C0805)
c_vcc[1] += vcc3
c_vcc[2] += gnd
u3["GND"] += gnd
regn, vref3 = Net("CHG_REGN"), Net("CHG_VREF")
u3["REGN"] += regn
u3["VREF"] += vref3
for net in (regn, vref3):
    c = C("1uF", FP_C0805)
    c[1] += net
    c[2] += gnd
# MPPSET: 1,2 V com VIN_CHG ~ 13,9 V (499k/47k). Abaixo disso a corrente cai.
mpp = Net("CHG_MPPSET")
r_mpp_top, r_mpp_bot = R("499k 1%"), R("47k 1%")
vin_chg & r_mpp_top & mpp & r_mpp_bot & gnd
u3["MPPSET"] += mpp
# Habilitação: Q7 puxa MPPSET abaixo de 75 mV -> carga desligada.
# Gate com pull-up em +3V3: ESP32 em reset -> carga desligada.
# IO4 = 0 habilita a carga.
q7 = Part("Transistor_FET", "BSS138", footprint=FP_SOT23, ref="Q7")
q7["D"] += mpp
q7["S"] += gnd
chg_dis = Net("CHG_DISABLE")   # IO4
q7["G"] += chg_dis
r_q7 = R("100k")
r_q7[1] += v3
r_q7[2] += chg_dis
# Chaves síncronas, indutor, sensor de corrente
ph, hidrv, lodrv, btst = Net("CHG_PH"), Net("CHG_HIDRV"), Net("CHG_LODRV"), Net("CHG_BTST")
u3["PH"] += ph
u3["HIDRV"] += hidrv
u3["LODRV"] += lodrv
u3["BTST"] += btst
q8 = Part("Transistor_FET", "AO3400A", footprint=FP_SOT23, ref="Q8")   # lado alto
q8["D"] += vin_chg
q8["S"] += ph
q8["G"] += hidrv
q9 = Part("Transistor_FET", "AO3400A", footprint=FP_SOT23, ref="Q9")   # lado baixo
q9["D"] += ph
q9["S"] += gnd
q9["G"] += lodrv
d_bst = Part("Diode", "BAT54W", ref="D3")
d_bst["A"] += regn
d_bst["K"] += btst
d_bst["NC"] += NC
c_bst = C("100nF", FP_C0805)
c_bst[1] += btst
c_bst[2] += ph
srp, srn = Net("CHG_SRP"), Net("CHG_SRN")
l3 = Part("Device", "L", ref="L3", value="15uH 2A",
          footprint="Inductor_SMD:L_Bourns_SRN6045TA")
l3[1] += ph
l3[2] += srp
r_sns = R("40m 1% 0,5W", FP_R1206)   # 40 mV / 40 mOhm = 1 A
r_sns[1] += srp
r_sns[2] += srn
srn += vbat
u3["SRP"] += srp
u3["SRN"] += srn
c_sr = C("100nF", FP_C0805)
c_sr[1] += srp
c_sr[2] += srn
c_srp = C("100nF", FP_C0805)
c_srp[1] += srp
c_srp[2] += gnd
c_chg_out = C("10uF 25V", FP_C1210)
c_chg_out[1] += vbat
c_chg_out[2] += gnd
# VFB: 2,1 V x (1 + 866k/150k) = 14,22 V (4 x 3,56 V). Resistores de 0,1 %:
# com VFB +-0,5 % o pior caso fica em ~14,31 V, abaixo de 3,65 V/célula (14,6 V).
vfb = Net("CHG_VFB")
r_vfb_top, r_vfb_bot = R("866k 0.1%"), R("150k 0.1%")
vbat & r_vfb_top & vfb & r_vfb_bot & gnd
u3["VFB"] += vfb
c_vfb = C("22pF")
c_vfb[1] += vbat
c_vfb[2] += vfb
# Terminação ligada (TERM_EN em VREF): STAT2 indica carga completa.
u3["TERM_EN"] += vref3
# TS: segundo NTC 103AT no pacote (J4 pino 2). Janela 0-45 C com
# RT1 5,23k / RT2 30,1k (tabela 3 do datasheet). Proteção de temperatura
# em hardware, independente do ESP32.
ts = Net("CHG_TS")
r_t1, r_t2 = R("5k23 1%"), R("30k1 1%")
vref3 & r_t1 & ts & r_t2 & gnd
u3["TS"] += ts
# LEDs de estado do carregador (pull-up em VREF, como no datasheet)
for ref_led, cor, pino in (("D4", "laranja: carregando", "STAT1"), ("D5", "verde: carga completa", "STAT2")):
    led = Part("Device", "LED", ref=ref_led, value=cor, footprint=FP_LED)
    r = R("1k")
    st = Net("CHG_" + pino)
    vref3 & r & led["A"]
    led["K"] += st
    u3[pino] += st

# ============================================================ NTC e J4
j4 = Part("Connector_Generic", "Conn_01x03", ref="J4", value="NTC pacote (ESP, BQ, GND)",
          footprint="Connector_JST:JST_XH_B3B-XH-A_1x03_P2.50mm_Vertical")
ntc_adc = Net("NTC_ADC")
j4[1] += ntc_adc
j4[2] += ts
j4[3] += gnd
# 20k (não 10k): mantém a faixa de -10 a 60 °C abaixo da saturação do ADC do
# C3 (~2,5 V), e o NTC aberto lê 3,3 V (fora de faixa = sensor inválido).
r_ntc = R("20k 1%")
r_ntc[1] += v3
r_ntc[2] += ntc_adc
c_ntc = C("100nF")
c_ntc[1] += ntc_adc
c_ntc[2] += gnd

# ============================================================ VSYS e 3,3 V
d_vs1 = Part("Diode", "SS34", footprint="Diode_SMD:D_SMA", ref="D9")
d_vs1["A"] += vin
d_vs1["K"] += vsys
d_vs2 = Part("Diode", "SS34", footprint="Diode_SMD:D_SMA", ref="D10")
d_vs2["A"] += vbat
d_vs2["K"] += vsys
u7 = Part("Regulator_Switching", "AP63203WU", ref="U7")
u7["IN"] += vsys
u7["GND"] += gnd
u7["EN"] += vsys
c_u7in = C("10uF 35V", FP_C1210)
c_u7in[1] += vsys
c_u7in[2] += gnd
sw7 = Net("SW_3V3")
u7["SW"] += sw7
c_bst7 = C("100nF")
c_bst7[1] += u7["BST"]
c_bst7[2] += sw7
l7 = Part("Device", "L", ref="L7", value="4.7uH 2A",
          footprint="Inductor_SMD:L_Bourns_SRN6045TA")
l7[1] += sw7
l7[2] += v3
u7["FB"] += v3    # AP63203: saída fixa, FB direto na saída
for _ in range(2):
    c = C("22uF 10V", FP_C0805)
    c[1] += v3
    c[2] += gnd

# ============================================================ U1: ESP32-C3-WROOM-02
u1 = Part("RF_Module", "ESP32-C3-WROOM-02", ref="U1")
u1["3V3"] += v3
u1["GND"] += gnd
for valor, fp in (("10uF", FP_C0805), ("100nF", FP_C0603)):
    c = C(valor, fp)
    c[1] += v3
    c[2] += gnd
en = Net("ESP_EN")
u1["EN"] += en
r_en, c_en = R("10k"), C("1uF")
r_en[1] += v3
r_en[2] += en
c_en[1] += en
c_en[2] += gnd
sw_rst = Part("Switch", "SW_Push", ref="SW2", value="RESET",
              footprint="Button_Switch_SMD:SW_SPST_TL3342")
sw_rst[1] += en
sw_rst[2] += gnd

u1["IO0"] += ntc_adc
u1["IO1"] += v_sense
u1["IO3"] += out_pwm
u1["IO4"] += chg_dis
u1["IO5"] += sda
u1["IO6"] += scl
u1["IO7"] += ina_alert
u1["IO10"] += buck_off

# Straps IO2 e IO8: pull-up. IO9: botão BOOT com pull-up.
for pino in ("IO2", "IO8"):
    r = R("10k")
    r[1] += v3
    r[2] += u1[pino]
io9 = Net("BOOT_BTN")
u1["IO9"] += io9
r9 = R("10k")
r9[1] += v3
r9[2] += io9
sw_boot = Part("Switch", "SW_Push", ref="SW1", value="BOOT",
               footprint="Button_Switch_SMD:SW_SPST_TL3342")
sw_boot[1] += io9
sw_boot[2] += gnd

# LEDs: IO20 verde (estado), IO21 vermelho (bateria/alerta)
for pino, ref_led, cor in (("IO20/RXD", "D11", "verde"), ("IO21/TXD", "D12", "vermelho")):
    led = Part("Device", "LED", ref=ref_led, value=cor, footprint=FP_LED)
    r = R("1k")
    u1[pino] & r & led["A"]
    led["K"] += gnd

# USB (gravação e monitor serial pelo USB-Serial-JTAG). VBUS não alimenta a placa.
j6 = Part("Connector", "USB_C_Receptacle_USB2.0_16P", ref="J6",
          footprint="Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12")
usb_dp, usb_dn = Net("USB_D+"), Net("USB_D-")
for p in ("A6", "B6"):
    j6[p] += usb_dp
for p in ("A7", "B7"):
    j6[p] += usb_dn
for p in ("A1", "B1", "A12", "B12", "SH"):
    j6[p] += gnd
usb_vbus = Net("USB_VBUS")
for p in ("A4", "A9", "B4", "B9"):
    j6[p] += usb_vbus
for p in ("A5", "B5"):
    r = R("5k1")
    r[1] += j6[p]
    r[2] += gnd
j6["A8"] += NC
j6["B8"] += NC
for pino, net in (("IO18", usb_dn), ("IO19", usb_dp)):
    r = R("0")
    u1[pino] & r & net

# Pontos de teste (sem componente: só ilhas no PCB, usar footprint TestPoint)
for i, (nome, net) in enumerate((("VIN", vin), ("VBUCK", v_buck), ("VBAT", vbat),
                                 ("VOUT", v_out), ("3V3", v3), ("GND", gnd)), start=1):
    tp = Part("Connector", "TestPoint", ref="TP%d" % i, value=nome,
              footprint="TestPoint:TestPoint_Pad_D1.5mm")
    tp[1] += net


# ============================================================ saída
def main():
    # tags fixas (= referência) para a netlist sair igual a cada execução
    for p in circuito.parts:
        p.tag = p.ref
    ERC()
    generate_netlist(file_=os.path.join(AQUI, "nobreak.net"))
    if "--sch" in sys.argv:
        # PWR_FLAG só no esquemático (a netlist já foi gerada sem eles): indica
        # ao ERC do KiCad as redes alimentadas por conectores, reguladores
        # com indutor externo ou diodos, que não têm pino "power output".
        for i, net in enumerate((gnd, v3, vin, vcc3, v_buck, vbat, vsys), start=1):
            flag = Part("power", "PWR_FLAG", ref="#FLG%02d" % i, footprint=":")
            flag[1] += net
        # mode="labels": cada pino recebe um rótulo com o nome da rede, sem fios.
        # A conectividade é exata; o desenho é só para leitura e ERC.
        generate_schematic(filepath=AQUI, top_name="nobreak",
                           title="Mini nobreak 12 V rev. A", mode="labels")


if __name__ == "__main__":
    main()
