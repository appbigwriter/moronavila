# Rede dos disjuntores Tuya (Aitek Alpha-705)

Status: proposta para decisão do usuário (30/11/2026).

## O problema

Os Alpha-705 são aparelhos Tuya. Dois passos só funcionam com a nuvem Tuya:
- **pareamento**: o app (Tuya / Smart Life / Aitek Smart) cadastra o aparelho na conta e passa a ele a rede Wi-Fi;
- **chave local (`local_key`)**: é gerada pela nuvem no pareamento. Sem ela não há leitura local. Ela é obtida pela conta de desenvolvedor da Tuya (iot.tuya.com) com o `python -m tinytuya wizard`, ligando o projeto de nuvem à conta do app.

A chave muda **toda vez que o aparelho é pareado de novo** (reset, troca de rede ou de conta). Aí é preciso buscar a chave nova.

Pelo projeto da rede, os aparelhos de IoT ficam na **VLAN 40, que não tem internet** (só o servidor local sai, e só para o domínio do sistema). Sem internet o aparelho não pareia, não recebe a chave e não aparece no app.

O que ainda não se sabe (teste de bancada): se o Alpha-705 continua medindo, protegendo e respondendo pela rede local quando perde a nuvem por dias, e se ele insiste em reconectar de um jeito que atrapalhe a leitura local.

## Opções

**A. Parear com internet liberada por pouco tempo, depois bloquear (proposta).**
1. Liberar no roteador a saída para a internet só para os MAC dos disjuntores (lista branca na VLAN 40), por algumas horas.
2. Parear cada aparelho no app, ajustar as proteções para 127 V, dar nome ao circuito.
3. Rodar o `tinytuya wizard` e guardar `dev_id` e `local_key` de cada um no `config.toml` do servidor local (arquivo fora do git).
4. Reservar IP fixo para cada disjuntor no DHCP.
5. Bloquear de novo a saída para a internet. O serviço `integracao-tuya` passa a ler tudo pela rede local.

Riscos: o app deixa de mostrar os aparelhos fora da casa (não faz falta: o sistema mostra o consumo); um reset ou troca de Wi-Fi exige repetir os passos 1 a 3 só para aquele aparelho; atualização de firmware pela nuvem deixa de acontecer (pode ser bom, porque uma atualização pode mudar o protocolo local).

**B. SSID separado com internet só para os disjuntores.**
Uma VLAN ou SSID próprio, com saída para a internet só para os servidores da Tuya e acesso do servidor local à porta 6668 dos aparelhos. O app continua funcionando e o reparo de chave é mais simples. Em troca, abre uma saída permanente para a nuvem de um fabricante, contra a regra da VLAN 40, e os aparelhos ficam sujeitos a atualizações remotas que podem quebrar a leitura local ou acionar o corte do disjuntor.

**C. Deixar na VLAN 40 com internet permanente.** Não recomendado: contraria a decisão da rede (VLAN 40 sem internet) e expõe aparelhos que cortam a energia dos quartos.

## Recomendação

Opção A, depois de testar com 1 aparelho na bancada que ele continua respondendo localmente sem internet por alguns dias. Se não continuar, a escolha fica entre a opção B e voltar para a placa própria (`../alternativa-placa-propria/`).

## Outras notas de rede
- Wi-Fi 2,4 GHz no quadro: o SSID de IoT (`CAMERAS`, VLAN 40) hoje só existe no AP Positivo 2. Ligar no AP 1 ou conferir a cobertura dentro do quadro metálico.
- O servidor local precisa alcançar a porta TCP 6668 de cada disjuntor (mesma VLAN 40).
- A conta Tuya usada no pareamento deve ser da administração da casa, não de um residente, e a conta de desenvolvedor só precisa existir enquanto as chaves são extraídas.
- O corte remoto pelo app continua possível para quem tem a conta. Não usar para suspender residente (ver `requisitos.md`), e guardar a senha da conta como as demais credenciais de administração.
