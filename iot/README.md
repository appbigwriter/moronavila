# MoronaVila IoT

Dispositivos eletrônicos integrados ao sistema de gestão MoronaVila. Todos usam ESP32, ficam na VLAN 40 da rede da casa e falam MQTT com o broker do servidor local de segurança; o agente local repassa as leituras ao sistema na VPS. Antes de mexer em qualquer projeto, ler `CONSOLIDACAO-REDE-SISTEMA.md`, que junta estes projetos com o projeto da rede e o PRD do sistema.

| Pasta | Dispositivo | Placa |
|---|---|---|
| `energia/` | Medidor de consumo de energia | ESP32-C3-WROOM-02U |
| `agua-consumo/` | Medidor de consumo de água | ESP32-C3-WROOM-02U |
| `caixas-nivel/` | Gestor de nível das caixas d'água | ESP32-S3-MINI-1U (controlador de bombas) |
| `irrigacao/` | Controlador de irrigação do jardim | ESP32 |
| `acesso-facial/` | Registro de entrada e saída por reconhecimento facial | câmeras IP PoE + servidor local (sem placa própria) |
| `nobreak-ap/` | Mini nobreak para APs, switches e câmeras externas | ESP32-C3-WROOM-02 (monitoramento) |

Cada projeto tem a mesma estrutura:

```
<projeto>/
├── README.md
├── docs/          requisitos.md, diagrama de blocos, datasheets/LINKS.md
├── hardware/      projeto KiCad; fabricacao/ com Gerber, BOM e posicionamento
└── firmware/      projeto PlatformIO (src/, include/, test/)
```

`_comum/` guarda o que é compartilhado: a biblioteca de firmware `MoronaIoT` (Wi-Fi, MQTT, tópicos), o modelo de credenciais e a biblioteca KiCad com símbolos e footprints próprios.

## Tópicos MQTT

```
moronavila/<dispositivo>/<id>/telemetria   dispositivo → sistema, JSON
moronavila/<dispositivo>/<id>/estado       "online" / "offline" (retain, last will)
moronavila/<dispositivo>/<id>/cmd          sistema → dispositivo, JSON
```

`<dispositivo>` é o nome da pasta (ex.: `caixas-nivel`) e `<id>` são os 6 últimos dígitos hexadecimais do MAC.

## Comandos do dia a dia

Dentro de `<projeto>/firmware/`:

```powershell
pio run
```
```powershell
pio run -t upload
```
```powershell
pio device monitor
```
```powershell
pio test -e native
```

Antes de compilar pela primeira vez, copie `_comum/credenciais.exemplo.h` para `firmware/include/credenciais.h` e preencha. Esse arquivo não vai para o git.

Hardware (dentro de `<projeto>/hardware/`):

```powershell
kicad-cli sch erc <projeto>.kicad_sch
```
```powershell
kicad-cli pcb drc <projeto>.kicad_pcb
```
```powershell
kicad-cli pcb export gerbers -o fabricacao/ <projeto>.kicad_pcb
```
