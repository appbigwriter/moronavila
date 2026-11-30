# -*- coding: utf-8 -*-
"""
Controlador de bombas (rev. A) - projeto caixas-nivel, MoronaVila.

Circuito descrito em SKiDL a partir de docs/projeto-placa.md.
Gera controlador_bombas.net (netlist KiCad) e um relatorio de ERC do SKiDL.

Rodar (dentro de iot/caixas-nivel/hardware):
    py controlador_bombas.py

Todos os simbolos e footprints vem da biblioteca padrao do KiCad 10.0.8.
O script confere se cada footprint existe antes de gerar a netlist.

Regra de seguranca (nao quebrar): com a placa desligada, travada ou
reiniciando, todos os reles soltos. Por isso cada entrada do ULN2003A tem
pull-down de 10 k e a bobina so energiza com nivel alto vindo do ESP32.
"""
import os
import sys

KICAD_SHARE = r"C:\Users\OEM\AppData\Local\Programs\KiCad\10.0\share\kicad"
os.environ.setdefault("KICAD10_SYMBOL_DIR", os.path.join(KICAD_SHARE, "symbols"))
os.environ.setdefault("KICAD10_FOOTPRINT_DIR", os.path.join(KICAD_SHARE, "footprints"))

from skidl import *  # noqa: E402,F401,F403  (NC e POWER vem daqui)

set_default_tool(KICAD10)

AQUI = os.path.dirname(os.path.abspath(__file__))
FP_DIR = os.environ["KICAD10_FOOTPRINT_DIR"]

# ---------------------------------------------------------------------------
# Footprints usados (todos conferidos na biblioteca do KiCad 10)
# ---------------------------------------------------------------------------
FP = {
    "R0603": "Resistor_SMD:R_0603_1608Metric",
    "R2512": "Resistor_SMD:R_2512_6332Metric",
    "C0603": "Capacitor_SMD:C_0603_1608Metric",
    "C0805": "Capacitor_SMD:C_0805_2012Metric",
    "C1206": "Capacitor_SMD:C_1206_3216Metric",
    "CP6.3": "Capacitor_THT:CP_Radial_D6.3mm_P2.50mm",
    "LED0603": "LED_SMD:LED_0603_1608Metric",
    "SMA": "Diode_SMD:D_SMA",
    "SOD123": "Diode_SMD:D_SOD-123",
    "SOT23": "Package_TO_SOT_SMD:SOT-23",
    "SOT23-6": "Package_TO_SOT_SMD:SOT-23-6",
    "SOT665": "Package_TO_SOT_SMD:SOT-665",
    "TSOT23-6": "Package_TO_SOT_SMD:TSOT-23-6",
    "TSSOP10": "Package_SO:TSSOP-10_3x3mm_P0.5mm",
    "SOIC8": "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
    "SOIC16": "Package_SO:SOIC-16_3.9x9.9mm_P1.27mm",
    "SOIC28W": "Package_SO:SOIC-28W_7.5x17.9mm_P1.27mm",
    "ESP32": "RF_Module:ESP32-S2-MINI-1U",  # padrao do simbolo ESP32-S3-MINI-1U no KiCad (mesmo desenho de pads)
    "IRM10": "Converter_ACDC:Converter_ACDC_MeanWell_IRM-10-xx_THT",
    "G5LE": "Relay_THT:Relay_SPDT_Omron-G5LE-1",
    "IND": "Inductor_SMD:L_Bourns_SRN6045TA",
    "FUSE_TR5": "Fuse:Fuse_Littelfuse_395Series",
    "PTC1206": "Fuse:Fuse_1206_3216Metric",
    "MOV14": "Varistor:RV_Disc_D15.5mm_W4.2mm_P7.5mm",
    "SW": "Button_Switch_SMD:SW_SPST_PTS810",
    "JUMP": "Jumper:SolderJumper-2_P1.3mm_Open_RoundedPad1.0x1.5mm",
    "USBC": "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12",
    "TB_IN12": "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MPT-0,5-12-2.54_1x12_P2.54mm_Horizontal",
    "TB_3x3.5": "TerminalBlock_Phoenix:TerminalBlock_Phoenix_PT-1,5-3-3.5-H_1x03_P3.50mm_Horizontal",
    "TB_4x3.5": "TerminalBlock_Phoenix:TerminalBlock_Phoenix_PT-1,5-4-3.5-H_1x04_P3.50mm_Horizontal",
    "TB_2x5.08": "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal",
    "HOLE": "MountingHole:MountingHole_3.2mm_M3",
}


def conferir_footprints():
    faltando = []
    for fp in FP.values():
        lib, nome = fp.split(":")
        if not os.path.isfile(os.path.join(FP_DIR, lib + ".pretty", nome + ".kicad_mod")):
            faltando.append(fp)
    if faltando:
        sys.exit("Footprints que nao existem na biblioteca do KiCad 10: %s" % faltando)


conferir_footprints()

# ---------------------------------------------------------------------------
# Fabricas de componentes (tag fixa = referencia, para netlist estavel)
# ---------------------------------------------------------------------------
_cont = {}


def _ref(prefixo):
    _cont[prefixo] = _cont.get(prefixo, 0) + 1
    return "%s%d" % (prefixo, _cont[prefixo])


# Bloco funcional de cada peca (campo "Bloco" na netlist). O script da PCB
# usa esse campo para posicionar os componentes perto do bloco certo.
BLOCO = ["?"]


def bloco(nome):
    BLOCO[0] = nome


def peca(lib, nome, prefixo, valor, fp, ref=None, **campos):
    ref = ref or _ref(prefixo)
    p = Part(lib, nome, ref=ref, value=valor, footprint=FP[fp], tag=ref)
    p.fields["Bloco"] = BLOCO[0]
    for k, v in campos.items():
        p.fields[k] = v
    return p


def R(valor, fp="R0603", **c):
    return peca("Device", "R", "R", valor, fp, **c)


def C(valor, fp="C0603", **c):
    return peca("Device", "C", "C", valor, fp, **c)


# ---------------------------------------------------------------------------
# Redes de alimentacao
# ---------------------------------------------------------------------------
GND = Net("GND")
V24 = Net("+24V")
V3 = Net("+3V3")
VIN_BUCK = Net("VIN_BUCK")
VBUS = Net("VBUS")
AC_L_IN = Net("AC_L_IN")   # fase vinda do borne, antes do fusivel
AC_L = Net("AC_L")         # fase depois do fusivel
AC_N = Net("AC_N")
for n in (GND, V24, V3, VBUS, VIN_BUCK, AC_L, AC_N):
    n.drive = POWER

# ---------------------------------------------------------------------------
# 1. Entrada de rede e fonte isolada 24 V
# ---------------------------------------------------------------------------
bloco("REDE")
J_AC = peca("Connector", "Screw_Terminal_01x02", "J", "REDE 127/220V", "TB_2x5.08", ref="J10")
J_AC[1] += AC_L_IN
J_AC[2] += AC_N

F1 = peca("Device", "Fuse", "F", "500mA T 250V", "FUSE_TR5", ref="F1")
F1[1, 2] += AC_L_IN, AC_L

RV1 = peca("Device", "Varistor", "RV", "14D431K", "MOV14", ref="RV1")
RV1[1, 2] += AC_L, AC_N

PS1 = peca("Converter_ACDC", "IRM-10-24", "PS", "IRM-10-24", "IRM10", ref="PS1")
PS1["AC/L"] += AC_L
PS1["AC/N"] += AC_N
PS1["+Vo"] += V24
PS1["-Vo"] += GND

bloco("24V")
C_BULK = peca("Device", "C_Polarized", "C", "47uF 35V", "CP6.3")
C_BULK[1, 2] += V24, GND
C("100nF 50V")[1, 2] += V24, GND
D_TVS24 = peca("Device", "D_TVS", "D", "SMAJ26CA", "SMA")
D_TVS24[1, 2] += V24, GND

# ---------------------------------------------------------------------------
# 2. Buck 3,3 V (AP63203WU), alimentado pelo +24V ou pela USB (OU por diodos)
# ---------------------------------------------------------------------------
bloco("BUCK")
D_24 = peca("Device", "D_Schottky", "D", "SS34", "SMA")
D_24["A"] += V24
D_24["K"] += VIN_BUCK
D_USB = peca("Device", "D_Schottky", "D", "B5819W", "SOD123")
D_USB["A"] += VBUS
D_USB["K"] += VIN_BUCK

U2 = peca("Regulator_Switching", "AP63203WU", "U", "AP63203WU", "TSOT23-6", ref="U2")
SW_NET = Net("BUCK_SW")
BST_NET = Net("BUCK_BST")
U2["IN"] += VIN_BUCK
U2["EN"] += VIN_BUCK      # EN ligado direto na entrada: partida automatica
U2["GND"] += GND
U2["SW"] += SW_NET
U2["BST"] += BST_NET
U2["FB"] += V3            # versao de saida fixa: FB direto na saida
C("100nF")[1, 2] += BST_NET, SW_NET
C("10uF 50V", "C1206")[1, 2] += VIN_BUCK, GND
C("100nF 50V")[1, 2] += VIN_BUCK, GND
L1 = peca("Device", "L", "L", "6.8uH 2A", "IND", ref="L1")
L1[1, 2] += SW_NET, V3
C("22uF 10V", "C0805")[1, 2] += V3, GND
C("22uF 10V", "C0805")[1, 2] += V3, GND

# ---------------------------------------------------------------------------
# 3. ESP32-S3-MINI-1U (N8, antena externa pelo U.FL do proprio modulo)
# ---------------------------------------------------------------------------
bloco("ESP")
U1 = peca("RF_Module", "ESP32-S3-MINI-1U", "U", "ESP32-S3-MINI-1U-N8", "ESP32", ref="U1")
U1["3V3"] += V3
for p in U1.pins:
    if p.name == "GND":
        p += GND
C("10uF 10V", "C0805")[1, 2] += V3, GND
C("100nF")[1, 2] += V3, GND

EN = Net("ESP_EN")
U1["EN"] += EN
R("10k")[1, 2] += V3, EN
C("1uF")[1, 2] += EN, GND
SW_RST = peca("Switch", "SW_Push", "SW", "RESET", "SW", ref="SW1")
SW_RST[1, 2] += EN, GND

IO0 = Net("BOOT_IO0")
U1["IO0"] += IO0
R("10k")[1, 2] += V3, IO0
SW_BOOT = peca("Switch", "SW_Push", "SW", "BOOT/CONFIG", "SW", ref="SW2")
SW_BOOT[1, 2] += IO0, GND

bloco("REL_PD")
# Reles: GPIO 1, 2, 4, 5, 6, 7 -> ULN2003A I1..I6, cada um com pull-down 10 k
REL = [Net("REL%d" % i) for i in range(1, 7)]
for gpio, n in zip(("IO1", "IO2", "IO4", "IO5", "IO6", "IO7"), REL):
    U1[gpio] += n
    R("10k")[1, 2] += n, GND

bloco("I2C")
SDA, SCL = Net("I2C_SDA"), Net("I2C_SCL")
U1["IO8"] += SDA
U1["IO9"] += SCL
R("4.7k")[1, 2] += V3, SDA
R("4.7k")[1, 2] += V3, SCL

MCP_INT = Net("MCP_INT")       # INTA dos dois MCP23017 (configurados como dreno aberto)
U1["IO10"] += MCP_INT
R("10k")[1, 2] += V3, MCP_INT

ADS_ALERT = Net("ADS_ALERT")
U1["IO11"] += ADS_ALERT
R("10k")[1, 2] += V3, ADS_ALERT

bloco("LED")
for gpio, nome, cor in (("IO14", "LED_STATUS", "verde"), ("IO15", "LED_FALHA", "vermelho")):
    n = Net(nome)
    U1[gpio] += n
    a = Net(nome + "_A")
    R("1k")[1, 2] += n, a
    led = peca("Device", "LED", "D", "LED " + cor, "LED0603")
    led["A"] += a
    led["K"] += GND

RS_DE, RS_TX, RS_RX = Net("RS485_DE"), Net("RS485_TX"), Net("RS485_RX")
U1["IO16"] += RS_DE
U1["IO17"] += RS_TX
U1["IO18"] += RS_RX

USB_DM, USB_DP = Net("USB_DM"), Net("USB_DP")
U1["USB_D-"] += USB_DM
U1["USB_D+"] += USB_DP

# Pinos sem uso (inclui os de strap 3, 45, 46, que ficam soltos de proposito)
for nome in ("IO3", "IO12", "IO13", "IO21", "IO26", "IO47", "IO33", "IO34", "IO48", "IO35",
             "IO36", "IO37", "IO38", "IO39", "IO40", "IO41", "IO42", "TXD0", "RXD0", "IO45", "IO46"):
    U1[nome] += NC

# ---------------------------------------------------------------------------
# 4. USB-C (gravacao e console; so alimenta a logica, os reles ficam sem 24 V)
# ---------------------------------------------------------------------------
bloco("USB")
J_USB = peca("Connector", "USB_C_Receptacle_USB2.0_16P", "J", "USB-C", "USBC", ref="J9")
for p in ("A4", "A9", "B4", "B9"):
    J_USB[p] += VBUS
for p in ("A1", "A12", "B1", "B12", "SH"):
    J_USB[p] += GND
J_USB["A6"] += USB_DP
J_USB["B6"] += USB_DP
J_USB["A7"] += USB_DM
J_USB["B7"] += USB_DM
J_USB["A8"] += NC
J_USB["B8"] += NC
for cc in ("A5", "B5"):
    n = Net("USB_" + ("CC1" if cc == "A5" else "CC2"))
    J_USB[cc] += n
    R("5.1k")[1, 2] += n, GND
U_ESD = peca("Power_Protection", "USBLC6-2SC6", "U", "USBLC6-2SC6", "SOT23-6", ref="U8")
U_ESD[1] += USB_DP
U_ESD[6] += USB_DP
U_ESD[3] += USB_DM
U_ESD[4] += USB_DM
U_ESD[2] += GND
U_ESD[5] += VBUS

# ---------------------------------------------------------------------------
# 5. Reles K1..K6 (G5LE-1, bobina 24 V) pelo ULN2003A
#    K1/K3/K5: contato NA = liga a bomba. K2/K4/K6: contato NF = bloqueia (em serie).
#    Pinos do G5LE-1: 1 COM, 2 e 5 bobina, 3 NA, 4 NF.
# ---------------------------------------------------------------------------
bloco("ULN")
U4 = peca("Transistor_Array", "ULN2003A", "U", "ULN2003A", "SOIC16", ref="U4")
U4["GND"] += GND
U4["COM"] += V24              # diodos de roda-livre das bobinas
C("100nF 50V")[1, 2] += V24, GND
for i in range(6):
    U4["I%d" % (i + 1)] += REL[i]
U4["I7"] += GND
U4["O7"] += NC

FUNCAO = {1: "B4/B1 LIGA (NA)", 2: "B4/B1 BLOQUEIO (NF)", 3: "B2 LIGA (NA)",
          4: "B2 BLOQUEIO (NF)", 5: "B3 LIGA (NA)", 6: "B3 BLOQUEIO (NF)"}
HV_NETS = []
for i in range(1, 7):
    bloco("RELE%d" % i)
    k = peca("Relay", "G5LE-1", "K", "G5LE-1 24VDC", "G5LE", ref="K%d" % i)
    bobina = Net("K%d_BOBINA" % i)
    U4["O%d" % i] += bobina
    k[2] += bobina
    k[5] += V24
    com, saida = Net("K%d_COM" % i), Net("K%d_%s" % (i, "NA" if i % 2 else "NF"))
    HV_NETS += [com, saida]
    k[1] += com
    if i % 2:      # NA usado
        k[3] += saida
        k[4] += NC
    else:          # NF usado
        k[4] += saida
        k[3] += NC
    j = peca("Connector", "Screw_Terminal_01x02", "J", "K%d %s" % (i, FUNCAO[i]), "TB_2x5.08",
             ref="J%d" % (10 + i))
    j[1] += com
    j[2] += saida

# ---------------------------------------------------------------------------
# 6. 24 entradas digitais (XKC-Y25 NPN, boias, pressostatos)
#    Borne: +24V (grupo), GND, SINAL. Sinal -> 1 k -> no da MCP com
#    pull-up 10 k para 3,3 V, 100 nF e TVS 3,3 V (PESD3V3L4UW, 4 por CI).
#    MCP23017: GPA7/GPB7 sao so saida nas revisoes atuais do CI, entao
#    cada MCP usa GPA0-6 e GPB0-6.
# ---------------------------------------------------------------------------
bloco("PTC")
V24_S = []
for g in range(3):
    n = Net("+24V_S%d" % (g + 1))
    V24_S.append(n)
    f = peca("Device", "Polyfuse", "F", "PTC 200mA 30V", "PTC1206", ref="F%d" % (g + 2))
    f[1, 2] += V24, n

bloco("MCP")
U6 = peca("Interface_Expansion", "MCP23017x-x-SO", "U", "MCP23017-E/SO 0x20", "SOIC28W", ref="U6")
U7 = peca("Interface_Expansion", "MCP23017x-x-SO", "U", "MCP23017-E/SO 0x21", "SOIC28W", ref="U7")
MCP_RST = Net("MCP_RST")
R("10k")[1, 2] += V3, MCP_RST
for u, a0 in ((U6, GND), (U7, V3)):
    u[9] += V3          # VDD
    u[10] += GND        # VSS
    u[12] += SCL
    u[13] += SDA
    u[15] += a0         # A0
    u[16] += GND        # A1
    u[17] += GND        # A2
    u[18] += MCP_RST
    u[20] += MCP_INT    # INTA (espelhado, dreno aberto)
    u[19] += NC         # INTB
    u[11] += NC
    u[14] += NC
    u[28] += NC         # GPA7 (so saida)
    u[8] += NC          # GPB7 (so saida)
    C("100nF")[1, 2] += V3, GND

# pino do MCP por porta: GPA0..6 = 21..27, GPB0..6 = 1..7
PORTAS = [(U6, 21 + b) for b in range(7)] + [(U6, 1 + b) for b in range(7)] + \
         [(U7, 21 + b) for b in range(7)] + [(U7, 1 + b) for b in range(3)]
for u, pin in [(U7, 4), (U7, 5), (U7, 6), (U7, 7)]:
    u[pin] += NC        # GPB3..6 do U7 sobram (pull-up interno no firmware)

bloco("BORNES_IN")
BORNES_IN = []
for b in range(6):
    j = peca("Connector", "Screw_Terminal_01x12", "J", "ENTRADAS %d-%d" % (4 * b + 1, 4 * b + 4),
             "TB_IN12", ref="J%d" % (b + 1))
    BORNES_IN.append(j)

tvs = None
for i in range(24):
    n = i + 1
    j = BORNES_IN[i // 4]
    base = 3 * (i % 4)
    bloco("IN%d" % n)
    bruto, sinal = Net("IN%d_BORNE" % n), Net("IN%d" % n)
    j[base + 1] += V24_S[i // 8]
    j[base + 2] += GND
    j[base + 3] += bruto
    R("1k")[1, 2] += bruto, sinal
    R("10k")[1, 2] += V3, sinal
    C("100nF")[1, 2] += sinal, GND
    if i % 4 == 0:
        tvs = peca("Power_Protection", "PESD3V3L4UW", "D", "PESD3V3L4UW", "SOT665")
        tvs["A"] += GND
    tvs["K%d" % (i % 4 + 1)] += sinal
    u, pin = PORTAS[i]
    u[pin] += sinal

# ---------------------------------------------------------------------------
# 7. Duas entradas 4-20 mA (transdutores das cisternas) no ADS1115 (0x48)
#    +24V -> 300 R (limita curto) -> borne + ; borne - -> shunt 150 R -> GND
#    20 mA * 150 R = 3,0 V. Entrada do ADC: 1 k + 100 nF + BAT54S (grampo).
# ---------------------------------------------------------------------------
bloco("AI")
U3 = peca("Analog_ADC", "ADS1115IDGS", "U", "ADS1115IDGS", "TSSOP10", ref="U3")
U3["VDD"] += V3
U3["GND"] += GND
U3["ADDR"] += GND
U3["SDA"] += SDA
U3["SCL"] += SCL
U3["ALERT/RDY"] += ADS_ALERT
U3["AIN2"] += GND
U3["AIN3"] += GND
C("100nF")[1, 2] += V3, GND

J_AI = peca("Connector", "Screw_Terminal_01x04", "J", "4-20mA CIST A | CIST B", "TB_4x3.5", ref="J7")
for ch in range(2):
    laco_p, laco_r, ain = Net("AI%d_LACO_P" % (ch + 1)), Net("AI%d_RET" % (ch + 1)), Net("AI%d" % (ch + 1))
    R("300R 1W", "R2512")[1, 2] += V24, laco_p
    J_AI[2 * ch + 1] += laco_p
    J_AI[2 * ch + 2] += laco_r
    R("150R 1% 1W", "R2512")[1, 2] += laco_r, GND
    R("1k")[1, 2] += laco_r, ain
    C("100nF")[1, 2] += ain, GND
    cl = peca("Diode", "BAT54S", "D", "BAT54S", "SOT23")
    cl["A"] += GND
    cl["K"] += V3
    cl["COM"] += ain
    U3["AIN%d" % ch] += ain

# ---------------------------------------------------------------------------
# 8. RS485 (SP3485) para os PZEM-016
# ---------------------------------------------------------------------------
bloco("RS485")
U5 = peca("Interface_UART", "SP3485EN", "U", "SP3485EN", "SOIC8", ref="U5")
RS_A, RS_B = Net("RS485_A"), Net("RS485_B")
U5["VCC"] += V3
U5["GND"] += GND
U5["RO"] += RS_RX
U5["DI"] += RS_TX
U5["DE"] += RS_DE
U5["~{RE}"] += RS_DE
U5["A"] += RS_A
U5["B"] += RS_B
R("10k")[1, 2] += RS_DE, GND          # receptor ligado e transmissor desligado no boot
C("100nF")[1, 2] += V3, GND
R("680R")[1, 2] += V3, RS_A            # polarizacao de linha ociosa
R("680R")[1, 2] += RS_B, GND
TERM = Net("RS485_TERM")
JP1 = peca("Jumper", "SolderJumper_2_Open", "JP", "TERM 120R", "JUMP", ref="JP1")
JP1[1, 2] += RS_A, TERM
R("120R")[1, 2] += TERM, RS_B
D485 = peca("Diode", "SM712_SOT23", "D", "SM712", "SOT23")
D485["A1"] += RS_A
D485["A2"] += RS_B
D485["common"] += GND
J_485 = peca("Connector", "Screw_Terminal_01x03", "J", "RS485 A B GND", "TB_3x3.5", ref="J8")
J_485[1, 2, 3] += RS_A, RS_B, GND

# ---------------------------------------------------------------------------
# 9. Furos de fixacao
# ---------------------------------------------------------------------------
bloco("FURO")
for _ in range(4):
    peca("Mechanical", "MountingHole", "H", "M3", "HOLE")

# ---------------------------------------------------------------------------
# Saida
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    ERC()
    generate_netlist(file_=os.path.join(AQUI, "controlador_bombas.net"))
    with open(os.path.join(AQUI, "redes_alta_tensao.txt"), "w", encoding="utf-8") as f:
        f.write("# Redes de alta tensao (rede eletrica). Usadas pelo script da PCB para a classe HV.\n")
        for n in [AC_L_IN, AC_L, AC_N] + HV_NETS:
            f.write(n.name + "\n")
