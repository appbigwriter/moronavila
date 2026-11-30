# Medidor de energia MoronaVila, rev. A: placa concentradora.
# ESP32-C3-WROOM-02U + RS485 (SP3485EN) para 1 a 8 PZEM-016, fonte HLK-PM01.
# Fonte: ../docs/projeto-placa.md. Gera energia.net (e tenta o esquemático).
#
# Uso:  py energia.py            -> netlist
#       py energia.py --sch      -> netlist + tentativa de .kicad_sch (schematizer)
#
# Todos os símbolos e footprints abaixo foram conferidos na biblioteca do
# KiCad 10.0.8 (share/kicad/symbols e share/kicad/footprints).

import os
import sys

KICAD = r"C:\Users\OEM\AppData\Local\Programs\KiCad\10.0\share\kicad"
os.environ.setdefault("KICAD10_SYMBOL_DIR", os.path.join(KICAD, "symbols"))
os.environ.setdefault("KICAD10_FOOTPRINT_DIR", os.path.join(KICAD, "footprints"))

from skidl import *  # noqa: E402,F403  (exporta Part, Net, NC, ERC, KICAD10...)

set_default_tool(KICAD10)

AQUI = os.path.dirname(os.path.abspath(__file__))

# Footprints (todos existem no KiCad 10.0.8)
FP_R = "Resistor_SMD:R_0603_1608Metric"
FP_C = "Capacitor_SMD:C_0603_1608Metric"
FP_C_BULK = "Capacitor_SMD:C_0805_2012Metric"
FP_LED = "LED_SMD:LED_0603_1608Metric"
FP_SMA = "Diode_SMD:D_SMA"
FP_SW = "Button_Switch_SMD:SW_SPST_B3U-1000P"


def R(valor, ref=None, fp=FP_R):
    return Part("Device", "R", value=valor, footprint=fp, ref=ref)


def C(valor, ref=None, fp=FP_C):
    return Part("Device", "C", value=valor, footprint=fp, ref=ref)


# ---------------------------------------------------------------- redes
L_IN = Net("AC_L")          # fase vinda do borne
L_F = Net("AC_L_FUS")       # fase depois do fusível
N_AC = Net("AC_N")          # neutro (ou 2ª fase no 220 V bifásico)
V5_AC = Net("+5V_PS")       # saída do HLK-PM01, antes do diodo
VBUS = Net("VBUS")          # USB-C de bancada, antes do diodo
V5 = Net("+5V")
V3 = Net("+3V3")
GND = Net("GND")
EN = Net("ESP_EN")
BOOT = Net("BOOT_IO9")
RS_A = Net("RS485_A")
RS_B = Net("RS485_B")
RS_DE = Net("RS485_DE_RE")
RS_RO = Net("RS485_RO")
RS_DI = Net("RS485_DI")
SDA = Net("I2C_SDA")
SCL = Net("I2C_SCL")
USB_DP = Net("USB_D+")
USB_DM = Net("USB_D-")
REDE_OK = Net("REDE_PRESENTE")

# Redes alimentadas só por componentes passivos (borne, fusível, diodo): marcadas
# como fonte para o ERC (equivale ao PWR_FLAG do esquemático, sem virar peça na PCB).
for rede in (L_F, N_AC, V5, VBUS):
    rede.drive = POWER  # noqa: F405
    # No esquemático (--sch) o ERC do KiCad precisa do símbolo PWR_FLAG; ele não tem
    # footprint, por isso só entra quando o esquemático é gerado, nunca na netlist da PCB.
    if "--sch" in sys.argv:
        Part("power", "PWR_FLAG")[1] += rede

# ---------------------------------------------------------------- área da rede (AC)
j1 = Part("Connector", "Screw_Terminal_01x02", ref="J1", value="N L 127/220V",
          footprint="TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal")
# pino 1 = N, pino 2 = L: com o borne girado 180° na placa, a fase fica à esquerda (junto
# do fusível) e o neutro à direita (junto do varistor), e as duas não se cruzam.
j1[1] += N_AC
j1[2] += L_IN

# Fusível rádio TR5 (fusível de PCB, previsto em projeto-placa.md); 500 mA lento.
f1 = Part("Device", "Fuse", ref="F1", value="500mA T 250V (TR5)",
          footprint="Fuse:Fuse_Littelfuse_372_D8.50mm")
f1[1] += L_IN
f1[2] += L_F

rv1 = Part("Device", "Varistor", ref="RV1", value="14D431K",
           footprint="Varistor:RV_Disc_D15.5mm_W5mm_P7.5mm")
rv1[1] += L_F
rv1[2] += N_AC

ps1 = Part("Converter_ACDC", "HLK-PM01", ref="PS1", value="HLK-PM01",
           footprint="Converter_ACDC:Converter_ACDC_Hi-Link_HLK-PMxx")
ps1[1] += L_F    # AC/L
ps1[2] += N_AC   # AC/N
ps1[3] += GND    # -Vout (isolado da rede; vira o GND da lógica)
ps1[4] += V5_AC  # +Vout

# ---------------------------------------------------------------- 5 V: OR-ing HLK / USB
d1 = Part("Diode", "SS14", ref="D1", footprint=FP_SMA)
d1["A"] += V5_AC
d1["K"] += V5
d2 = Part("Diode", "SS14", ref="D2", footprint=FP_SMA)
d2["A"] += VBUS
d2["K"] += V5

c_5v = C("10uF", fp=FP_C_BULK)
c_5v[1, 2] += V5, GND

# Detecção de rede presente (GPIO10): divisor do 5 V do HLK, 22k/33k -> ~3,0 V
r_det_a = R("22k")
r_det_b = R("33k")
r_det_a[1, 2] += V5_AC, REDE_OK
r_det_b[1, 2] += REDE_OK, GND

# ---------------------------------------------------------------- USB-C de bancada
j2 = Part("Connector", "USB_C_Receptacle_USB2.0_16P", ref="J2", value="USB-C",
          footprint="Connector_USB:USB_C_Receptacle_HCTL_HC-TYPE-C-16P-01A")
for p in ("A4", "A9", "B4", "B9"):
    j2[p] += VBUS
for p in ("A1", "A12", "B1", "B12", "SH"):
    j2[p] += GND
j2["A6"] += USB_DP
j2["B6"] += USB_DP
j2["A7"] += USB_DM
j2["B7"] += USB_DM
j2["A8"] += NC
j2["B8"] += NC
r_cc1 = R("5.1k")
r_cc2 = R("5.1k")
j2["A5"] += Net("USB_CC1")
j2["B5"] += Net("USB_CC2")
r_cc1[1, 2] += j2["A5"], GND
r_cc2[1, 2] += j2["B5"], GND

# ---------------------------------------------------------------- regulador 3,3 V
u2 = Part("Regulator_Linear", "AP2112K-3.3", ref="U2", footprint="Package_TO_SOT_SMD:SOT-23-5")
u2["VIN"] += V5
u2["EN"] += V5
u2["GND"] += GND
u2["VOUT"] += V3
u2["NC"] += NC
c_in = C("1uF")
c_in[1, 2] += V5, GND
c_out = C("10uF", fp=FP_C_BULK)
c_out[1, 2] += V3, GND

# ---------------------------------------------------------------- ESP32-C3-WROOM-02U
u1 = Part("RF_Module", "ESP32-C3-WROOM-02U", ref="U1",
          footprint="RF_Module:ESP32-C3-WROOM-02U")
# Números dos pinos conforme o símbolo do KiCad 10.0.8
u1[1] += V3          # 3V3
u1[2] += EN          # EN
u1[9] += GND
u1[19] += GND
u1[3] += Net("LED_ERR")     # IO4
u1[4] += SDA         # IO5
u1[5] += SCL         # IO6
u1[6] += RS_DE       # IO7
u1[7] += Net("STRAP_IO8")   # IO8
u1[8] += BOOT        # IO9
u1[10] += REDE_OK    # IO10
u1[11] += RS_RO      # IO20 / U1RXD (UART1 RX remapeado no firmware)
u1[12] += RS_DI      # IO21 / U1TXD
u1[13] += USB_DM     # IO18 = USB D-
u1[14] += USB_DP     # IO19 = USB D+
u1[15] += Net("LED_OK")     # IO3
u1[16] += Net("STRAP_IO2")  # IO2
u1[17] += NC         # IO1 livre (expansão)
u1[18] += NC         # IO0 livre (expansão)

c_3v3_a = C("10uF", fp=FP_C_BULK)
c_3v3_b = C("100nF")
c_3v3_a[1, 2] += V3, GND
c_3v3_b[1, 2] += V3, GND

# EN: pull-up 10k + 1 uF, botão RESET
r_en = R("10k")
r_en[1, 2] += V3, EN
c_en = C("1uF")
c_en[1, 2] += EN, GND
sw2 = Part("Switch", "SW_Push", ref="SW2", value="RESET", footprint=FP_SW)
sw2[1, 2] += EN, GND

# IO9: botão BOOT / configuração Wi-Fi
r_boot = R("10k")
r_boot[1, 2] += V3, BOOT
sw1 = Part("Switch", "SW_Push", ref="SW1", value="BOOT", footprint=FP_SW)
sw1[1, 2] += BOOT, GND

# Straps IO2 e IO8: pull-up 10k
for pino in (16, 7):
    r = R("10k")
    r[1, 2] += V3, u1[pino]

# LEDs (IO3 verde, IO4 vermelho), 1k
for pino, cor, ref in ((15, "verde", "LED1"), (3, "vermelho", "LED2")):
    r = R("1k")
    led = Part("Device", "LED", ref=ref, value=cor, footprint=FP_LED)
    r[1] += u1[pino]
    r[2] += led["A"]
    led["A"] += Net(ref + "_A")
    led["K"] += GND

# I2C de expansão, pull-up 4,7k
r_sda = R("4.7k")
r_scl = R("4.7k")
r_sda[1, 2] += V3, SDA
r_scl[1, 2] += V3, SCL
j4 = Part("Connector_Generic_MountingPin", "Conn_01x04_MountingPin", ref="J4", value="I2C",
          footprint="Connector_JST:JST_SH_SM04B-SRSS-TB_1x04-1MP_P1.00mm_Horizontal")
j4[1] += V3
j4[2] += GND
j4[3] += SDA
j4[4] += SCL
j4["MP"] += GND

# ---------------------------------------------------------------- RS485
u3 = Part("Interface_UART", "SP3485EN", ref="U3", footprint="Package_SO:SOIC-8_3.9x4.9mm_P1.27mm")
u3["RO"] += RS_RO
u3["~{RE}"] += RS_DE
u3["DE"] += RS_DE
u3["DI"] += RS_DI
u3["GND"] += GND
u3["VCC"] += V3
u3["A"] += RS_A
u3["B"] += RS_B
c_u3 = C("100nF")
c_u3[1, 2] += V3, GND

# DE/RE em nível baixo no boot (receptor ligado, transmissor desligado)
r_de = R("10k")
r_de[1, 2] += RS_DE, GND

# Polarização fail-safe 680R: A para 3V3, B para GND
r_pa = R("680")
r_pb = R("680")
r_pa[1, 2] += V3, RS_A
r_pb[1, 2] += RS_B, GND

# Terminação 120R, ligada por JP1 (fechar só se a placa estiver na ponta da linha)
r_term = R("120", fp="Resistor_SMD:R_0805_2012Metric")
jp1 = Part("Jumper", "SolderJumper_2_Open", ref="JP1", value="TERM 120R",
           footprint="Jumper:SolderJumper-2_P1.3mm_Open_RoundedPad1.0x1.5mm")
term_mid = Net("RS485_TERM")
r_term[1, 2] += RS_A, term_mid
jp1[1, 2] += term_mid, RS_B

# TVS bidirecional em cada linha para o GND (D3, D4)
for ref, linha in (("D3", RS_A), ("D4", RS_B)):
    d = Part("Diode", "SMAJ6.5CA", ref=ref, footprint=FP_SMA)
    d[1, 2] += linha, GND

j3 = Part("Connector", "Screw_Terminal_01x03", ref="J3", value="RS485 A B GND",
          footprint="TerminalBlock_Phoenix:TerminalBlock_Phoenix_PT-1,5-3-3.5-H_1x03_P3.50mm_Horizontal")
j3[1] += RS_A
j3[2] += RS_B
j3[3] += GND

# Sem furos de fixação: a placa de 60 x 45 mm vai em caixa de trilho DIN com guias
# (ver docs/pendencias.md).


# Tags fixas (= referência) para a netlist não mudar a cada execução
for _p in default_circuit.parts:  # noqa: F405
    _p.tag = _p.ref


if __name__ == "__main__":
    ERC()
    if "--sch" in sys.argv:
        # Esquemático só com rótulos de rede (sem fios desenhados): o modo com fios do
        # schematizer não terminou em 30 min nesta placa. Conectividade idêntica à netlist.
        generate_schematic(filepath=os.path.join(AQUI, "sch"), top_name="energia",
                           title="MoronaVila medidor de energia rev. A", mode="labels")
        # tabelas de bibliotecas do projeto do esquemático (bibliotecas padrão do KiCad 10)
        libs_sym = sorted({p.lib.filename for p in default_circuit.parts} | {"power"})  # noqa: F405
        libs_fp = sorted({p.footprint.split(":")[0] for p in default_circuit.parts if p.footprint})  # noqa: F405
        with open(os.path.join(AQUI, "sch", "sym-lib-table"), "w", encoding="utf8") as f:
            f.write("(sym_lib_table\n  (version 7)\n")
            for lib in libs_sym:
                f.write(f'  (lib (name "{lib}")(type "KiCad")(uri "${{KICAD10_SYMBOL_DIR}}/{lib}.kicad_sym")'
                        '(options "")(descr ""))\n')
            f.write(")\n")
        with open(os.path.join(AQUI, "sch", "fp-lib-table"), "w", encoding="utf8") as f:
            f.write("(fp_lib_table\n  (version 7)\n")
            for lib in libs_fp:
                f.write(f'  (lib (name "{lib}")(type "KiCad")(uri "${{KICAD10_FOOTPRINT_DIR}}/{lib}.pretty")'
                        '(options "")(descr ""))\n')
            f.write(")\n")
        # projeto mínimo: sem ele o kicad-cli não lê as tabelas acima
        with open(os.path.join(AQUI, "sch", "energia.kicad_pro"), "w", encoding="utf8") as f:
            f.write('{ "meta": { "filename": "energia.kicad_pro", "version": 3 } }\n')
    else:
        generate_netlist(file_=os.path.join(AQUI, "energia.net"))
