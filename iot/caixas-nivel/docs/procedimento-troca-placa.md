# Procedimento de troca de placa

Para quando uma placa (cima ou baixo) queima, falha ou é substituída por uma revisão nova. Rascunho: não foi testado com placa montada.

## Antes de tirar a placa velha

1. Anote o papel (`cima` ou `baixo`), o MAC, o `id`, o canal e o `par_mac` mostrados na página local. Se a placa não liga, procure no registro da entrega (guia de instalação, seção 6).
2. Copie a configuração: abra a página e salve o texto da área de configuração (chaves `chave=valor`), principalmente `chave_par`, `grupo`, `mapa`, `b<n>_i_seca`, `b<n>_i_max`, `pzem0` a `pzem2`.
3. Se a placa de baixo vai sair, avise o administrador: sem ela as bombas B1, B2 e B3 ficam só com a boia antiga e com o intertravamento por hardware. Sem a placa de cima, a B4 também.
4. Desligue o disjuntor geral da placa.

## Retirar

1. Fotografe a ligação dos bornes antes de soltar qualquer fio.
2. Etiquete os fios por borne (J1 a J16). A numeração está em [guia-bornes.md](guia-bornes.md).
3. Solte primeiro J10 e J11 a J16 (lado da rede), depois os sensores e o RS485.
4. Retire os 4 parafusos M3.

## Preparar a placa nova na bancada

1. Grave o firmware com `pio run -t upload` em `firmware/`.
2. Na primeira vez a placa abre o ponto de acesso `caixas-nivel-<id>`. Entre pela página e **troque a senha** (`pagina_senha`).
3. Aplique a configuração salva. Atenção ao que muda na placa nova:
   - O MAC e o `id` são novos. Atualize o `par_mac` na **outra** placa para o MAC novo. Sem isso o ESP-NOW não chega (`sem_noticia_cima` na placa de baixo).
   - Mantenha `chave_par`, `grupo` e `canal`.
   - O contador de boot da placa nova recomeça em 1, e a outra placa guarda na memória (RAM) o maior valor que aceitou. Mensagens da placa nova são descartadas como repetição até a outra placa **reiniciar**. Depois de ligar a placa nova, reinicie a outra (botão RESET ou desligar e ligar) e confira `enlace_cima` na página.
4. Sem a placa nos bornes ainda, confira na página `entradas_validas = true` e `expansores_ok = true`.

## Instalar

1. Fixe a placa e ligue os fios conforme as fotos e as etiquetas.
2. Antes de religar o disjuntor, repita a seção 4 do [guia de instalação](guia-instalacao.md): sensores, cisternas, comando de cada bomba com o contator sem carga, enlace entre as placas e corrente.
3. Se a placa nova for outra revisão, confira o mapa dos bornes da revisão (o `mapa` pode mudar).

## Depois da troca

- Deixe a boia antiga em paralelo por pelo menos alguns dias (se ainda estiver instalada).
- Atualize o MAC, o `id` e as correntes no registro de entrega.
- Confirme no servidor que as leituras da placa nova chegaram (contrato em [contrato-mqtt.md](contrato-mqtt.md)). Se o `id` mudou, o servidor vê um dispositivo novo.
- Guarde a placa velha com uma etiqueta do defeito, para análise.
