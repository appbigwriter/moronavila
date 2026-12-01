# Guia de instalação: controlador de bombas (rev. A)

Rascunho para o instalador. Nada aqui foi testado com a placa montada (a rev. A ainda não foi fabricada); quando a bancada confirmar um passo, marque-o. Os números de entrada e as chaves de configuração vêm do firmware (`firmware/src/config.cpp`, `firmware/lib/logica/src/mapa.h`).

## Antes de começar

- A placa comanda só as **bobinas** dos contatores. Disjuntor motor ou relé térmico fica no quadro, e a placa não substitui nenhum dos dois.
- Mantenha o intertravamento por hardware: boia de nível mínimo do reservatório de origem em série com a bobina do contator (R para a B4, cisterna B para a B1, cisterna A para a B2). Ele protege a bomba mesmo com o firmware travado.
- Mexa na rede de 127/220 V com o disjuntor geral desligado. O lado da rede fica numa faixa separada da placa, com recortes; não ligue nada da lógica nessa faixa.
- Duas placas iguais: uma vira "cima" (3º andar, B4), a outra "baixo" (junto às cisternas, B1, B2, B3).

## Material por placa

| Placa | Sensores e bombas |
|---|---|
| Cima | até 19 sensores XKC-Y25 (2 por caixa de serviço, 3 na caixa R), boia mínima da R, pressostato da B4, 1 PZEM-016 para a B4, 1 relé de liga e 1 de bloqueio (B4) |
| Baixo | 2 transdutores 4-20 mA (cisternas A e B), boias mínimas das cisternas, pressostato da B1 (se houver), 3 PZEM-016 (B1, B2, B3), 3 relés de liga e 3 de bloqueio |

Ferramentas: cabo USB-C (só grava e configura; os relés e sensores não recebem 24 V pela USB), notebook com PlatformIO, multímetro, chave de fenda pequena para os bornes de 2,54 mm.

## 1. Gravar e configurar na bancada

1. Grave o firmware pela USB-C: `pio run -t upload` em `firmware/`.
2. Sem Wi-Fi configurado, a placa abre o ponto de acesso `caixas-nivel-<id>` (id = 6 últimos dígitos do MAC). A senha inicial é `moronavila`.
3. Conecte o notebook a esse ponto e abra o endereço da placa no navegador (a página local mostra o estado e a configuração).
4. Na primeira configuração, **troque a senha** definindo `pagina_senha`. Sem ela, a página em modo estação fica só de leitura. O usuário da página é `admin`.
5. Defina as chaves abaixo (uma por linha, `chave=valor`, na área de configuração da página). A placa grava e reinicia.

| Chave | Valor | Observação |
|---|---|---|
| `papel` | `cima` ou `baixo` | muda o mapa padrão das entradas |
| `wifi_ssid`, `wifi_senha` | rede da VLAN 40 | sem internet; o AP precisa ter **canal fixo** |
| `mqtt_host`, `mqtt_porta`, `mqtt_usuario`, `mqtt_senha` | broker do servidor local | porta padrão 1883, usuário e senha por placa |
| `canal` | mesmo canal do AP | o ESP-NOW usa o canal do Wi-Fi |
| `par_mac` | MAC da outra placa | sai do modo broadcast |
| `chave_par` | texto aleatório, 16 caracteres ou mais | igual nas duas placas; nunca reutilize a senha do Wi-Fi |
| `grupo` | número igual nas duas placas | identifica o par de placas |
| `mapa` | lista de 24 itens | só se for diferente do padrão (veja abaixo) |
| `litros_a`, `litros_b` | 30000 e 10000 | para a conversão da cisterna em litros |
| `b1_tempo_max_min` etc. | 1 a 600 | `b4_`, `b1_`, `b2_`, `b3_` com `tempo_max_min`, `i_parada`, `i_seca`, `i_max` |
| `reserva` | `nenhuma`, `b1`, `b2` ou `ambas` | só depois de saber a hidráulica da B3 |
| `exclusivas` | `sim` ou `nao` | B1 e B2 nunca juntas, enquanto o circuito não for confirmado |
| `pzem0`, `pzem1`, `pzem2` | endereço Modbus | padrão 1, 2 e 3 (B1, B2, B3); na placa de cima, B4 = 1 |

Antes de gravar, confira o texto ou o `config.json` da placa no PC: `python scripts/validar_config.py config.json --papel baixo`. Ele recusa canal fora de 1 a 13, `par_mac` que não é um MAC (a placa cairia em broadcast sem avisar), `chave_par` com menos de 16 caracteres, correntes fora de ordem (`i_parada` < `i_seca` < `i_max`), endereços Modbus repetidos e mapa que não combina com o papel.

## 2. Mapa das entradas

São 24 entradas, na ordem dos bornes. Padrão da placa de cima:

`c1_30, c1_90, c2_30, c2_90, ... c8_30, c8_90, r15, r60, r95, boia_r, press_b4, -, -, -`

Padrão da placa de baixo:

`boia_a, boia_b, press_b1, -, -, ...` (as demais livres)

Um `-` é entrada sem uso. Um `!` na frente inverte o sentido (`!boia_a`), para boia que fecha quando falta água. Se alguma caixa de serviço não existir, deixe o par dela como `-`: a placa ignora a caixa.

## 3. Ligação no local

1. Desligue o disjuntor geral e meça a tensão das bobinas dos contatores: a placa tem relés de contato seco, mas a bobina define o circuito (127, 220 V ou 24 V).
2. Fixe a placa na caixa IP65, longe da condensação. A caixa tem de comportar a placa de 170 x 120 mm.
3. Sensores XKC-Y25: cole por fora da caixa, na altura de 30 % e 90 % (R: 15 %, 60 % e 95 %), com a parede entre 5 e 10 mm de plástico. Cabo de 3 vias dentro de eletroduto com proteção UV. Teste cada um com a caixa em duas situações antes de fechar o eletroduto.
4. Cisternas: transdutor 4-20 mA com fio curto até a placa de baixo. A placa aceita de 3,6 a 21 mA. Fora disso o alerta `sensor_4_20_falha` aparece.
5. PZEM-016: A e B do RS485 em paralelo, GND comum. Feche o jumper JP1 (terminação de 120 Ω) só na placa que fica na ponta do barramento. Grave o endereço de cada PZEM antes de ligá-los juntos no mesmo barramento.
6. Relés: o par de cada bomba tem um relé de liga (contato normalmente aberto) e um de bloqueio (normalmente fechado, em série com a bobina). Com a placa desligada, o NF fica fechado e o NA aberto: a bomba só anda pela boia antiga, como hoje.
7. Energia: 127/220 V no fusível da entrada. O USB-C é só para gravar.

## 4. Conferir antes de religar o disjuntor

1. Com os contatores desconectados das bombas, ligue a placa e confira a página: todas as entradas válidas, `entradas_validas = true`, `expansores_ok = true`.
2. Passe a mão (ou um objeto com água) em cada sensor e veja a faixa da caixa mudar na página. Nenhum par pode ficar `incoerente`.
3. Nas cisternas, confira o percentual com a medição real (vara ou régua).
4. Comande cada bomba pela página (`liga`, 1 minuto) com o contator sem carga e escute o contator. Depois `desliga` e `auto`.
5. Cima e baixo: veja `enlace_cima` na placa de baixo. `recebido = true` e `idade_s` abaixo de 60. Se aparecer `sem_noticia_cima`, confira canal, `par_mac`, `grupo` e `chave_par` nas duas placas.
6. Ligue as bombas de verdade, uma por vez, e confira a corrente na página. Anote a corrente normal de cada motor e grave `b<n>_i_seca` perto de 70 % e `b<n>_i_max` perto de 130 % dela.

## 5. Transição pela boia antiga

Na caixa mais alta a boia atual ainda comanda a B1 pelo fio longo. Deixe-a ligada por semanas junto com o sistema novo. A placa não aciona o bloqueio por falta de notícia da placa de cima, justamente para a boia continuar enchendo a R se o rádio falhar. Só retire o fio depois de semanas sem falha.

## 6. Entrega

- Anote o MAC, o `id` e o endereço de cada placa.
- Deixe o `chave_par` e as senhas com o administrador, em lugar seguro, não na caixa.
- Registre as correntes medidas e o canal do AP.
- Ver [troubleshooting-faq.md](troubleshooting-faq.md) para os problemas mais comuns.
