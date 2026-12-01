# -*- coding: utf-8 -*-
"""
Medidor de consumo de agua MoronaVila, rev. A (SKiDL).

Gera a netlist KiCad 10 (agua.net) a partir de docs/projeto-placa.md.
Rodar a partir desta pasta:   py agua.py           (netlist)
                              py agua.py --sch     (tenta gerar o .kicad_sch)

ATENCAO: o --sch (schematizer 0.2.0) gera um esquematico com curtos entre
+5V, +3V3 e GND e entre HM3_EXT e HM7_EXT (conferido exportando a netlist
do .kicad_sch com o kicad-cli e comparando com agua.net). Nao usar esse
esquematico; a fonte de verdade e este arquivo e agua.net.

Sensor (decisao de 30/11/2026): hidrometro comum de 3/4" com um modulo
TCRT5000 + LM393 lendo a estrela do indicador de vazamento. Cada entrada tem
borne de 3 vias (3V3, GND, sinal); os sensores sao alimentados pelo +3V3 por
um polyfuse a cada 4 entradas. Regulador trocado por AP7361C-33E (1 A).

Desvios em relacao a projeto-placa.md (detalhes em docs/pendencias.md):
  - Q1 DMG2305UX nao existe na biblioteca do KiCad 10: usado o simbolo
    Transistor_FET:DMG2301L (mesmo fabricante, P-MOS SOT-23, G=1 S=2 D=3),
    com valor "DMG2305UX". Pinagem a confirmar no datasheet.
  - Simbolo do TVS: Power_Protection:PESD3V3L4UW (nao Diode:).
  - Deteccao de 5 V no GPIO8 (nao no GPIO2): GPIO8 so precisa estar alto
    no modo de gravacao, que so acontece com USB ligado (5 V presente).
    O GPIO2 fica com pull-up de 10 k (sempre alto no boot) e comanda o
    divisor da bateria.
  - Divisor da bateria chaveado no lado alto (Q3 P-MOS + Q2 2N7002): com o
    chaveamento so no lado baixo, o pino do ADC ficaria em VBAT (ate 4,2 V)
    com o divisor desligado.
"""

import os
import builtins
import sys

KICAD = r"C:\Users\OEM\AppData\Local\Programs\KiCad\10.0\share\kicad"
os.environ.setdefault("KICAD10_SYMBOL_DIR", os.path.join(KICAD, "symbols"))
os.environ.setdefault("KICAD10_FOOTPRINT_DIR", os.path.join(KICAD, "footprints"))

from skidl import (  # noqa: E402
    ERC,

    KICAD10,

    POWER,
    Net,
    Part,
    TEMPLATE,
    generate_netlist,
    generate_schematic,
    set_default_tool,
)

set_default_tool(KICAD10)
NC = builtins.NC  # rede "nao conectado" do circuito padrao

# Encapsulamentos usados mais de uma vez
FP_R = "Resistor_SMD:R_0603_1608Metric"
FP_C = "Capacitor_SMD:C_0603_1608Metric"
FP_C0805 = "Capacitor_SMD:C_0805_2012Metric"
FP_LED = "LED_SMD:LED_0603_1608Metric"
FP_SOT23 = "Package_TO_SOT_SMD:SOT-23"
FP_BORNE = "TerminalBlock_Phoenix:TerminalBlock_Phoenix_PT-1,5-2-3.5-H_1x02_P3.50mm_Horizontal"
FP_BORNE3 = "TerminalBlock_Phoenix:TerminalBlock_Phoenix_PT-1,5-3-3.5-H_1x03_P3.50mm_Horizontal"
FP_BOTAO ="Button_Switch_SMD:SW_Push_1P1T_XKB_TS-1187A"
FP_FURO = "MountingHole:MountingHole_3.2mm_M3"

r_t = Part("Device", "R", dest=TEMPLATE, footprint=FP_R)
c_t = Part("Device", "C", dest=TEMPLATE, footprint=FP_C)


def R(valor, mpn=""):
    p = r_t(value=valor)
    p.fields["MPN"] = mpn or f"0603 {valor} 1%"
    return p


def C(valor, fp=FP_C, mpn=""):
    p = c_t(value=valor, footprint=fp)
    tam = "0805" if fp == FP_C0805 else "0603"
    p.fields["MPN"] = mpn or f"{tam} {valor} >=10V X5R/X7R"
    return p


# ---------------------------------------------------------------- redes
gnd = Net("GND")
v5 = Net("+5V")        # USB-C VBUS + borne J1
vsys = Net("VSYS")     # entrada do regulador (5 V via D1 ou bateria via Q1)
vbat = Net("VBAT")
v33 = Net("+3V3")
for n in (gnd, v5, vsys, v33):
    n.drive = POWER

# PWR_FLAG para o ERC do KiCad (redes alimentadas por pecas passivas).
# So entram no esquematico: na netlist da placa eles nao tem encapsulamento.
if "--sch" in sys.argv:
    for n in (gnd, v5, vsys):
        pf = Part("power", "PWR_FLAG")
        pf[1] += n

# ---------------------------------------------------------------- entrada 5 V
j1 = Part("Connector", "Screw_Terminal_01x02", ref="J1", value="5V_IN", footprint=FP_BORNE)
j1.fields["MPN"] = "Borne 3,5 mm 2 vias"
j1[1] += v5
j1[2] += gnd

j2 = Part("Connector", "USB_C_Receptacle_USB2.0_16P", ref="J2", value="USB-C",
          footprint="Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12")
j2.fields["MPN"] = "HRO TYPE-C-31-M-12"
usb_dp, usb_dn = Net("USB_DP"), Net("USB_DN")
j2["A4", "A9", "B4", "B9"] += v5
j2["A1", "A12", "B1", "B12", "SH"] += gnd
j2["A6", "B6"] += usb_dp
j2["A7", "B7"] += usb_dn
cc1, cc2 = Net("CC1"), Net("CC2")
j2["A5"] += cc1
j2["B5"] += cc2
for cc in (cc1, cc2):
    r = R("5.1k")
    r[1] += cc
    r[2] += gnd
# SBU1/SBU2 sem uso
j2["A8"] += NC
j2["B8"] += NC

d1 = Part("Diode", "SS14", ref="D1", value="SS14", footprint="Diode_SMD:D_SMA")
d1.fields["MPN"] = "SS14"
d1["A"] += v5
d1["K"] += vsys

c_v5 = C("4.7uF", FP_C0805)
c_v5[1, 2] += v5, gnd

# ---------------------------------------------------------------- carregador
u4 = Part("Battery_Management", "MCP73831-2-OT", ref="U4", value="MCP73831-2-OT",
          footprint="Package_TO_SOT_SMD:SOT-23-5")
u4.fields["MPN"] = "MCP73831T-2ACI/OT"
stat = Net("CHG_STAT")
prog = Net("CHG_PROG")
u4[4] += v5      # VDD
u4[2] += gnd     # VSS
u4[3] += vbat    # VBAT
u4[1] += stat
u4[5] += prog
r_prog = R("3.3k")   # Ireg = 1000 V / Rprog = 303 mA
r_prog[1, 2] += prog, gnd
c_bat = C("4.7uF", FP_C0805)
c_bat[1, 2] += vbat, gnd

led_chg = Part("Device", "LED", ref="LED2", value="CARGA", footprint=FP_LED)
led_chg.fields["MPN"] = "LED 0603 vermelho"
r_led_chg = R("1k")
v5 & r_led_chg & led_chg["A,K"] & stat

bt1 = Part("Device", "Battery_Cell", ref="BT1", value="18650",
           footprint="Battery:BatteryHolder_MPD_BH-18650-PC")
bt1.fields["MPN"] = "MPD BH-18650-PC"
bt1["+"] += vbat
bt1["-"] += gnd

# ---------------------------------------------------------------- caminho de energia
# Q1 P-MOS: S = VSYS, D = VBAT, G = +5V (pull-down 100 k).
# Sem 5 V: G vai a 0, Vgs = -VBAT, conduz. Com 5 V: Vgs ~ +0,4 V, corta.
q1 = Part("Transistor_FET", "DMG2301L", ref="Q1", value="DMG2305UX", footprint=FP_SOT23)
q1.fields["MPN"] = "DMG2305UX-7"
q1["G"] += v5
q1["S"] += vsys
q1["D"] += vbat
r_q1 = R("100k")
r_q1[1, 2] += v5, gnd
c_vsys = C("10uF", FP_C0805)
c_vsys[1, 2] += vsys, gnd

# ---------------------------------------------------------------- regulador 3,3 V
# AP7361C (1 A, SOT-223) no lugar do AP2112K (600 mA, SOT-23-5): com 8 sensores
# TCRT5000 (~20 mA cada, sempre acesos) a carga continua passa de ~240 mA e o pico
# com o Wi-Fi transmitindo chega a ~510 mA. Ver docs/projeto-placa.md, secao 2.
u3 = Part("Regulator_Linear", "AP7361C-33E", ref="U3", value="AP7361C-33E",
          footprint="Package_TO_SOT_SMD:SOT-223-3_TabPin2")
u3.fields["MPN"] = "AP7361C-33E-13"
u3["VI"] += vsys
u3["GND"] += gnd
u3["VO"] += v33
c_in3 = C("10uF", FP_C0805)
c_in3[1, 2] += vsys, gnd
c_out3 = C("10uF", FP_C0805)
c_out3[1, 2] += v33, gnd

# ---------------------------------------------------------------- ESP32-C3
u1 = Part("RF_Module", "ESP32-C3-WROOM-02U", ref="U1", value="ESP32-C3-WROOM-02U",
          footprint="RF_Module:ESP32-C3-WROOM-02U")
u1.fields["MPN"] = "ESP32-C3-WROOM-02U-N4"
u1[1] += v33
u1[9, 19] += gnd
c_esp1 = C("10uF", FP_C0805)
c_esp1[1, 2] += v33, gnd
c_esp2 = C("100nF")
c_esp2[1, 2] += v33, gnd

en = Net("EN")
u1[2] += en
r_en = R("10k")
r_en[1, 2] += v33, en
c_en = C("1uF")
c_en[1, 2] += en, gnd
sw_rst = Part("Switch", "SW_Push", ref="SW2", value="RESET", footprint=FP_BOTAO)
sw_rst.fields["MPN"] = "XKB TS-1187A-B-A-B"
sw_rst[1, 2] += en, gnd

boot = Net("BOOT")      # GPIO9
u1[8] += boot
r_boot = R("10k")
r_boot[1, 2] += v33, boot
sw_boot = Part("Switch", "SW_Push", ref="SW1", value="BOOT", footprint=FP_BOTAO)
sw_boot.fields["MPN"] = "XKB TS-1187A-B-A-B"
sw_boot[1, 2] += boot, gnd

u1[13] += usb_dn   # IO18
u1[14] += usb_dp   # IO19

# GPIO8: deteccao de 5 V (divisor 10 k / 15 k -> 3,0 V com 5 V)
det5v = Net("DET_5V")
u1[7] += det5v
r_det_a = R("10k")
r_det_b = R("15k")
r_det_a[1, 2] += v5, det5v
r_det_b[1, 2] += det5v, gnd

# GPIO21: LED de status
led_st = Part("Device", "LED", ref="LED1", value="STATUS", footprint=FP_LED)
led_st.fields["MPN"] = "LED 0603 verde"
r_led_st = R("1k")
st = Net("LED_ST")
u1[12] += st
st & r_led_st & led_st["A,K"] & gnd

# ---------------------------------------------------------------- tensao da bateria
# GPIO2 (strap, pull-up 10 k) liga Q2, que puxa o gate de Q3 e liga o divisor.
bat_en = Net("BAT_EN")
u1[16] += bat_en
r_baten = R("10k")
r_baten[1, 2] += v33, bat_en
q2 = Part("Transistor_FET", "2N7002", ref="Q2", value="2N7002", footprint=FP_SOT23)
q2.fields["MPN"] = "2N7002"
bat_g = Net("BAT_G")
q2["G"] += bat_en
q2["S"] += gnd
q2["D"] += bat_g
q3 = Part("Transistor_FET", "DMG2301L", ref="Q3", value="DMG2305UX", footprint=FP_SOT23)
q3.fields["MPN"] = "DMG2305UX-7"
vbat_sw = Net("VBAT_SW")
q3["S"] += vbat
q3["G"] += bat_g
q3["D"] += vbat_sw
r_q3 = R("100k")
r_q3[1, 2] += vbat, bat_g
adc_bat = Net("ADC_BAT")
u1[3] += adc_bat   # IO4 (ADC1_CH4)
r_div_a = R("100k")
r_div_b = R("100k")
r_div_a[1, 2] += vbat_sw, adc_bat
r_div_b[1, 2] += adc_bat, gnd
c_adc = C("100nF")
c_adc[1, 2] += adc_bat, gnd

# ---------------------------------------------------------------- entradas de pulso
# canal -> pino do modulo (GPIO)
GPIO_PINO = {1: 18, 2: 17, 3: 15, 4: 4, 5: 5, 6: 6, 7: 10, 8: 11}  # IO0 IO1 IO3 IO5 IO6 IO7 IO10 IO20

u5 = Part("74xx", "74HC14", ref="U5", value="74HC14", footprint="Package_SO:SOIC-14_3.9x8.7mm_P1.27mm")
u6 = Part("74xx", "74HC14", ref="U6", value="74HC14", footprint="Package_SO:SOIC-14_3.9x8.7mm_P1.27mm")
for u in (u5, u6):
    u.fields["MPN"] = "74HC14D"
    u[14] += v33
    u[7] += gnd
    c = C("100nF")
    c[1, 2] += v33, gnd
PORTAS = [(1, 2), (3, 4), (5, 6), (9, 8), (11, 10), (13, 12)]
SCHMITT = [(u5, p) for p in PORTAS] + [(u6, p) for p in PORTAS[:2]]
# portas sem uso do U6: entrada no GND, saida aberta
for ent, sai in PORTAS[2:]:
    u6[ent] += gnd
    u6[sai] += NC

u7 = Part("Power_Protection", "PESD3V3L4UW", ref="U7", value="PESD3V3L4UW",
          footprint="Package_TO_SOT_SMD:SOT-665")
u8 = Part("Power_Protection", "PESD3V3L4UW", ref="U8", value="PESD3V3L4UW",
          footprint="Package_TO_SOT_SMD:SOT-665")
for u in (u7, u8):
    u.fields["MPN"] = "PESD3V3L4UW"
    u["A"] += gnd
TVS = [(u7, "K1"), (u7, "K2"), (u7, "K3"), (u7, "K4"),
       (u8, "K1"), (u8, "K2"), (u8, "K3"), (u8, "K4")]

# Alimentacao dos sensores TCRT5000: 3,3 V do mesmo regulador, um polyfuse por
# grupo de 4 entradas (4 x 20 mA = 80 mA; fusivel de 200 mA de manutencao).
# Em serie com cada polyfuse vai um resistor de 10 ohm / 1 W que limita a
# corrente de um curto no cabo a ~0,3 A (3,3 V / ~11 ohm) enquanto o polyfuse
# nao desarma; sem ele o curto puxava mais que o regulador de 1 A e o ESP32
# reiniciava. Queda normal com 80 mA: ~0,9 V (sensor com ~2,4 V; o LM393 e o
# LED do modulo funcionam, a confirmar na bancada). TVS em cada trilho.
SENS = []
LIM = []
for g, (ref_f, ref_r, ref_d, nome) in enumerate((("F1", "R41", "D2", "+3V3_SENS_A"),
                                                 ("F2", "R42", "D3", "+3V3_SENS_B"))):
    rail = Net(nome)
    pos_f = Net(f"+3V3_F{'AB'[g]}")   # saida do polyfuse, antes do resistor
    f = Part("Device", "Polyfuse", ref=ref_f, value="200mA", footprint="Fuse:Fuse_1206_3216Metric")
    f.fields["MPN"] = "PTC 1206 0,2 A manutencao, 6 V"
    f[1, 2] += v33, pos_f
    LIM.append((ref_r, pos_f, rail))
    c = C("10uF", FP_C0805)
    c[1, 2] += rail, gnd
    d = Part("Device", "D_TVS", ref=ref_d, value="PESD3V3L1BA", footprint="Diode_SMD:D_SOD-323")
    d.fields["MPN"] = "PESD3V3L1BA (TVS SOD-323, 3,3 V)"
    d[1, 2] += rail, gnd
    SENS.append(rail)

for ch in range(1, 9):
    ext = Net(f"HM{ch}_EXT")     # no borne (DO do modulo TCRT5000/LM393)
    rc = Net(f"HM{ch}_RC")       # apos o filtro RC
    gpio = Net(f"HM{ch}")        # saida do Schmitt -> GPIO
    j = Part("Connector", "Screw_Terminal_01x03", ref=f"J{ch + 2}", value=f"SENSOR_{ch}",
             footprint=FP_BORNE3)
    j.fields["MPN"] = "Borne 3,5 mm 3 vias"
    j[1] += SENS[0 if ch <= 4 else 1]   # 3V3 do sensor
    j[2] += gnd
    j[3] += ext                         # sinal
    r_pu = R("10k")
    r_pu[1, 2] += v33, ext
    tvs, k = TVS[ch - 1]
    tvs[k] += ext
    r_s = R("1k")
    r_s[1, 2] += ext, rc
    c_f = C("100nF")
    c_f[1, 2] += rc, gnd
    u, (ent, sai) = SCHMITT[ch - 1]
    u[ent] += rc
    u[sai] += gpio
    u1[GPIO_PINO[ch]] += gpio

# Resistores limitadores criados depois dos canais: o SKiDL numera as pecas
# sem ref pelo contador e os de referencia fixa criados antes deslocavam R15..R30.
for ref_r, pos_f, rail in LIM:
    rl = Part("Device", "R", ref=ref_r, value="10R", footprint="Resistor_SMD:R_2512_6332Metric")
    rl.fields["MPN"] = "2512 10R 1 W 5%"
    rl[1, 2] += pos_f, rail

# ---------------------------------------------------------------- furos de fixacao
for i in range(1, 5):
    h = Part("Mechanical", "MountingHole", ref=f"H{i}", value="M3", footprint=FP_FURO)
    h.fields["MPN"] = ""

if __name__ == "__main__":
    aqui = os.path.dirname(os.path.abspath(__file__))

    for p in builtins.default_circuit.parts:
        p.tag = p.ref   # etiqueta fixa: netlist reprodutivel entre execucoes
    ERC()
    if "--sch" not in sys.argv:
        generate_netlist(file_=os.path.join(aqui, "agua.net"))
    else:
        generate_schematic(filepath=os.path.join(aqui, "esquematico"), top_name="agua",
                           title="Medidor de agua MoronaVila rev. A",
                           auto_stub=True, use_push_pull=False, allow_routing_failure=True)
