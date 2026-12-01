# Procedimentos: calibração, troca de placa e perguntas do instalador

Rascunho de 01/12/2026, escrito só com o que o firmware e `integracao.md` já fazem. Nada foi testado com placa montada nem hidrômetro real; itens de bancada estão marcados "a confirmar".

## Calibração passo a passo

Faça antes de a unidade estar ocupada: a água usada na calibração entra no total do canal.

1. Confira que o canal está ativo na página local (`http://<ip>/`, usuário `admin`) e que os pulsos sobem quando a água corre.
2. Feche todas as torneiras da unidade, para só a água do teste passar pelo hidrômetro.
3. Na linha do canal, clique em **Calibrar** (ação `iniciar`). A página passa a mostrar os pulsos contados desde o início.
4. Encha um recipiente de volume conhecido (balde de 10 L, medido com jarra graduada). Use pelo menos 10 L: a placa exige no mínimo 20 pulsos e abaixo disso o erro passa de 5 %.
5. Informe os litros reais e clique em concluir. A placa grava pulsos por litro = pulsos contados ÷ litros (valor decimal) e responde com a conta.
6. Mensagens de erro: "so N pulsos" (passe mais água e conclua de novo, sem reiniciar), "informe o volume", "fator fora da faixa" (confira sensor e trimpot). Para desistir, use cancelar.
7. Repita com outro volume (por exemplo 20 L) e compare os fatores. Diferença acima de uns 3 % (a confirmar na bancada) indica sensor mal fixado ou trimpot ruim.
8. Anote o fator, a data, o volume e a leitura do mostrador. Os próximos envios trazem `pulsos_por_litro` na telemetria, e é assim que o sistema sabe que houve calibração.
9. Se a placa reiniciar no meio, a calibração em andamento se perde (o contador dela é de memória); comece de novo.

## Troca de placa

A placa é identificada pelos 6 últimos hex do MAC (tópico `moronavila/agua-consumo/<id>/...`). Placa nova = código novo e acumulado recomeçando de zero.

1. Anote o acumulado da placa velha e a leitura do mostrador no mesmo momento.
2. Grave e configure a placa nova (rede, broker, usuário, senha, NTP). Troque a senha padrão.
3. Passe o sensor para a placa nova nos mesmos canais. O fator de calibração não vem junto: repita a calibração, ou digite o fator anotado na página (campo de pulsos por litro, aceito se estiver na faixa válida), se o sensor e a posição forem os mesmos.
4. Confira no broker: `mosquitto_sub -t 'moronavila/agua-consumo/+/#' -v` mostra `estado online` e telemetria com o código novo.
5. No sistema (administrador): cadastrar a placa em `iot_devices` e, em `iot_meter_points`, fechar o ponto antigo (`ativo_ate`) e abrir o novo para a mesma unidade e grandeza. Só um ponto ativo por canal.
6. Registrar a leitura manual do mostrador na troca, para a conferência do fechamento. O total que diminui é tratado como novo ponto de partida, sem consumo negativo.
7. Guardar a placa velha com a etiqueta do código antigo até o fechamento do mês passar.

## Perguntas do instalador

- **A placa abre um Wi-Fi sozinha?** Só no primeiro uso. Para voltar ao modo de configuração, segure BOOT por 3 s com a placa ligada.
- **Qual a senha padrão?** `moronavila`. Troque na instalação; a página avisa enquanto não trocar.
- **O sensor conta com a torneira fechada.** Luz de fora ou trimpot muito sensível. Cubra o sensor, ajuste o trimpot e confira o filtro (1 a 20 ms, padrão 3 ms).
- **O sensor não conta.** Veja se o LED do módulo pisca ao passar a estrela; se não, reposicione o sensor sobre ela.
- **Faltou energia, perdi leitura?** Não: a placa segue contando na bateria e envia tudo quando voltar. O sistema vê um intervalo e depois o consumo do período.
- **Quanto tempo até aparecer no sistema?** Telemetria a cada 5 minutos. Depois de calibrar, use `{"acao":"publicar"}` no tópico `cmd` ou espere o próximo envio.
- **Posso calibrar com a unidade ocupada?** Evite: o volume do teste entra no consumo do morador.
- **A placa reinicia quando ligo o cabo do sensor.** Possível curto no cabo; desconecte e veja o item 27a de `pendencias.md`.
- **Cabo de sensor de quantos metros?** Máximo testado: a confirmar (item 4 de `pendencias.md`).
