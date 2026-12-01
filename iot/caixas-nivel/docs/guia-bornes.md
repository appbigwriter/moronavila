# Guia dos bornes (rev. A)

Desenhos para o instalador. Os nomes e a numeração vêm do circuito (`hardware/controlador_bombas.py`). A posição dos bornes na placa física ainda não foi conferida (a rev. A não foi fabricada): confira com a serigrafia antes de ligar. Os desenhos mostram a ordem dos pinos em cada borne, não o desenho da placa.

## Mapa geral

| Borne | Vias | Passo | Função |
|---|---|---|---|
| J1 a J6 | 12 | 3,5 mm | 24 entradas digitais, 4 por borne |
| J7 | 4 | 3,5 mm | 2 laços 4-20 mA (cisternas A e B) |
| J8 | 3 | 3,5 mm | RS485 para os PZEM-016 |
| J9 | USB-C | - | só gravação e configuração |
| J10 | 2 | 5,08 mm | rede 127/220 V (lado da rede) |
| J11 a J16 | 2 | 5,08 mm | contatos dos relés K1 a K6 (lado da rede) |

Só J10 e J11 a J16 ficam na faixa da rede. Nunca passe fio de sensor por essa faixa.

## Entradas digitais (J1 a J6)

Cada borne de 12 vias atende 4 entradas. Cada entrada usa 3 vias seguidas: `+24 V`, `GND`, `SINAL`.

```
        J1 (entradas 1 a 4)
 vias:  1    2    3  | 4    5    6  | 7    8    9  | 10   11   12
       +24  GND  SIN | +24  GND  SIN | +24  GND  SIN | +24  GND  SIN
       [ entrada 1 ] | [ entrada 2 ] | [ entrada 3 ] | [ entrada 4 ]
```

| Borne | Entradas |
|---|---|
| J1 | 1 a 4 |
| J2 | 5 a 8 |
| J3 | 9 a 12 |
| J4 | 13 a 16 |
| J5 | 17 a 20 |
| J6 | 21 a 24 |

O `+24 V` vem de um grupo de 8 entradas, cada grupo com polyfuse de 200 mA (entradas 1-8, 9-16 e 17-24). Um sensor em curto derruba o grupo inteiro e só esse.

### Sensor XKC-Y25 (NPN, 3 fios)

```
   XKC-Y25                    borne da entrada
   marrom  ───────────────►  +24
   azul    ───────────────►  GND
   amarelo ───────────────►  SIN
```

### Boia mínima ou pressostato (contato seco, 2 fios)

```
   contato seco ──┬── SIN
                  └── GND        (a via +24 fica sem uso)
```

Sentido: a entrada vai a GND quando o contato fecha ou o sensor detecta água. Se a sua boia fecha quando falta água, escreva `!` na frente do nome no `mapa` (veja o guia de instalação).

## Laços 4-20 mA (J7)

```
        J7
 vias:  1       2       3       4
       LAÇO A+ RET A   LAÇO B+ RET B
       [ cisterna A ]  [ cisterna B ]
```

Cada laço entrega 24 V pelo resistor de 300 Ω (limita a corrente). Ligue o transdutor de 2 fios em série entre `LAÇO +` e `RET`:

```
   LAÇO A+ (via 1) ──► (+) transdutor (-) ──► RET A (via 2)
```

Polaridade invertida não queima nada, mas o alerta `sensor_4_20_falha` aparece. Se o transdutor pedir mais de 24 V menos a queda do resistor, ele não liga (pendência 18 em `pendencias.md`).

## RS485 (J8)

```
        J8
 vias:  1    2    3
        A    B    GND
```

Ligue A com A e B com B em todos os PZEM-016, em paralelo, com GND comum. Feche o jumper JP1 (terminação de 120 Ω) só na placa na ponta do barramento.

## Relés (J11 a J16)

Cada borne tem 2 vias: `COM` e o contato usado (`NA` ou `NF`). Eles chaveiam só a bobina do contator.

```
        J11 a J16
 vias:  1     2
        COM   NA (K1, K3, K5)  ou  NF (K2, K4, K6)
```

| Borne | Relé | Função |
|---|---|---|
| J11 | K1 | liga B4 (placa de cima) ou B1 (placa de baixo), NA |
| J12 | K2 | bloqueio da B4/B1, NF |
| J13 | K3 | liga B2, NA |
| J14 | K4 | bloqueio da B2, NF |
| J15 | K5 | liga B3, NA |
| J16 | K6 | bloqueio da B3, NF |

Ligação de uma bomba (exemplo da B2, J13 e J14):

```
   fase ──► [boia mínima da origem] ──► J14 NF ─ COM ──► J13 COM ─ NA ──► bobina do contator ──► neutro
                                       (bloqueio)                 (liga)
```

Na prática: o bloqueio (NF) fica em série com a bobina. O contato de liga (NA) só fecha quando o firmware manda. Na rev. A, o NA da B1 fica em paralelo com a boia antiga durante a transição, para as duas poderem comandar.

Confira a ordem exata de série e paralelo com o projeto elétrico da bomba, e nunca ligue a placa direto na carga do motor: só na bobina.

## Rede (J10)

```
        J10
 vias:  1    2
        L    N
```

Entrada de 127/220 V, com fusível de 500 mA e varistor na própria placa. Disjuntor geral desligado para ligar.

## Placa de cima e placa de baixo: o que vai onde

| Placa | Usa |
|---|---|
| Cima | J1 a J5 (caixas e R), J6 (pressostato B4 na entrada 21; entradas 22 a 24 de reserva), J8 (1 PZEM), J11 e J12 (B4), J10 |
| Baixo | J1 (boias A e B, pressostato B1), J7 (cisternas), J8 (3 PZEM), J11 a J16 (B1, B2, B3), J10 |

Ver também [guia-instalacao.md](guia-instalacao.md) e [troubleshooting-faq.md](troubleshooting-faq.md).
