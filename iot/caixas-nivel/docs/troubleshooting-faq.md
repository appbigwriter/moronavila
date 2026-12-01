# Problemas comuns e perguntas frequentes (rev. A)

Rascunho: as causas vêm da lógica do firmware e do contrato MQTT, ainda sem teste na bancada. Os nomes de alertas, falhas e motivos são os de [contrato-mqtt.md](contrato-mqtt.md).

## Alertas

| Alerta | Causa provável | O que fazer |
|---|---|---|
| `sem_noticia_cima` | placa de baixo sem mensagem válida da de cima há mais de 10 min | confira se a placa de cima está ligada; canal do Wi-Fi igual nas duas, `par_mac`, `grupo` e `chave_par` iguais; distância e antena. A B1 não liga sozinha, mas o comando manual funciona |
| `sensor_incoerente` | par de sensores impossível (cheia sem precisa-de-água) ou R com 60 % sem 15 % | veja qual sensor está colado fora da altura ou com cabo solto; a caixa fica fora da decisão até o par voltar a fazer sentido |
| `sensor_4_20_falha` | laço abaixo de 3,6 mA (aberto, transdutor sem alimentação) ou acima de 21 mA (curto) | confira o fio, o borne e o +24 V do laço; a B1 e a B2 ficam bloqueadas enquanto o sensor estiver inválido |
| `falha_bomba` | bomba travada em falha | veja o campo `falha` da bomba na tabela abaixo |
| `reserva_indisponivel` | bomba em falha e a B3 não pode (ou não deve) assumir | confira `reserva`; só habilite depois de saber como a B3 se liga às linhas |
| `medidor_sem_comunicacao` | PZEM-016 sem resposta há mais de 5 s | endereço Modbus, A/B trocados, terminação no JP1, alimentação do PZEM. Sem medidor a bomba não é derrubada, mas perde a conferência pela corrente |
| `boia_minima` | boia do reservatório de origem sem água | a bomba não liga; encha a origem ou confira a boia |

## Falhas de bomba

| `falha` | Quando | O que conferir |
|---|---|---|
| `nao_partiu` | comando dado e a corrente não passou de `i_parada` (0,3 A) | contator, disjuntor motor, fusível, medidor |
| `seco` | corrente baixa demais por mais de 10 s | bomba sem água, sucção entrando ar |
| `sobrecorrente` | corrente acima de `i_max` por mais de 10 s | rotor travado, tensão baixa |
| `tempo_maximo_repetido` | duas paradas seguidas por tempo máximo | sensor de "cheia" do destino travado ou fora da altura; confira antes de resetar |

`seco` e `sobrecorrente` só funcionam depois de configurar `i_seca` e `i_max` (o padrão é 0, desligado). Para liberar uma bomba: comando `reset_falha` pela página ou pelo aplicativo, depois de conferir no local.

## Perguntas

**A B1 não liga, mas a R está baixa.** Veja, nesta ordem: a placa de baixo tem notícia da de cima? A cisterna B está acima de 15 %? Algum alerta de boia mínima? A B1 desligou há menos de 5 min (intervalo mínimo)? A B2 está ligada e `exclusivas=sim`? Alguma falha travada? Há 10 s de escalonamento entre partidas de bombas diferentes.

**A B4 não liga com a caixa baixa.** A caixa precisa ficar abaixo do sensor de 30 % por mais de 15 minutos. A R tem de estar acima de 15 %. Sensor incoerente tira a caixa da decisão.

**A bomba desligou sozinha antes de a caixa encher.** Motivos possíveis no evento: `protecao` (origem baixa ou boia mínima), `sem_permissao` (B1 sem notícia da placa de cima), `tempo_maximo` (B4 30 min, B1 20 min, B2 180 min por padrão).

**Mandei ligar pelo aplicativo e a bomba não ligou.** O evento mostra `recusado_protecao` (origem baixa) ou `recusado_intervalo` (a bomba desligou há menos de 5 min). Com outra bomba ligada, o pedido fica esperando o intertravamento até o tempo pedido acabar.

**Mandei "ligar" com 0 minutos.** Vale o tempo máximo da bomba, e a parada ao final conta como parada por tempo máximo. Duas seguidas travam a bomba em `tempo_maximo_repetido`; informe os minutos.

**Faltou luz.** Com a placa desligada, os relés soltam: o NA abre e o NF fecha, e a bomba só anda pela boia antiga. Quando a luz volta, cada bomba respeita o intervalo de 5 min antes da primeira partida.

**A página local pede senha e eu não sei qual é.** O usuário é `admin` e a senha é `pagina_senha`. Se ninguém a definiu, a página em modo estação é só de leitura. Para recuperar, abra o ponto de acesso da placa (sem Wi-Fi configurado) ou regrave a configuração pela USB-C.

**Mudei o canal do AP e o elo ESP-NOW caiu.** O rádio segue o canal do AP. Configure o mesmo `canal` nas duas placas e prenda o canal no roteador.

**O MQTT caiu. As bombas param?** Não. A lógica roda nas placas. Os eventos ficam numa fila de 16 na memória; com o MQTT fora por muito tempo, os mais antigos se perdem.

**Reiniciei a placa e a bomba não religou na hora.** É esperado: depois do boot a bomba conta como "acabou de desligar" e respeita os 5 min.

**Posso usar o USB-C para alimentar tudo?** Não. O USB só alimenta a lógica. Relés e sensores ficam sem 24 V.
