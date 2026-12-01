# Guia de instalação e solução de problemas: medidor de água

Rascunho de 01/12/2026, escrito só com o que está em `integracao.md`, `requisitos.md` e `pendencias.md`. **Nada foi testado com a placa montada nem com um hidrômetro real.** Pontos que dependem de bancada estão marcados "a confirmar" e devem ser revistos depois dos itens 1 a 6 de `pendencias.md`.

## Antes de começar

- Teste do hidrômetro e do sensor feito (US-22): estrela, pulsos por litro, leitura através do vidro, luz ambiente, trimpot. Sem ele a placa não deve ser fabricada.
- Placa gravada e configurada (US-23): rede, broker, usuário e senha, NTP.
- Servidor local com broker MQTT e NTP respondendo (porta 123/UDP). Sem hora certa a placa conta, mas manda leituras sem `ts` e não detecta vazamento de madrugada.

## Roteiro na instalação

1. **Primeiro uso**: a placa abre o Wi-Fi `MoronaVila-medidor-XXXX` (senha igual à da página) com portal em `http://192.168.4.1/`. Para entrar nesse modo de novo, segure BOOT por 3 s com a placa ligada. Configure rede, broker, usuário, senha e NTP.
2. **Trocar a senha padrão** (`moronavila`). A página avisa enquanto não for trocada.
3. **Prender o sensor** sobre a estrela do mostrador, com o suporte que bloqueia a luz de fora. Sensor deslocado conta errado sem avisar.
4. **Ligar o sensor** no borne de 3 vias (3V3, GND, sinal). Cabo de 3 vias, de preferência blindado. Comprimento máximo testado: a confirmar (item 4 das pendências).
5. **Ajustar o trimpot** do módulo até os pulsos saírem limpos, de 0 a 30 L/min.
6. **Ativar o canal** na página e conferir na página que os pulsos sobem quando a água corre.
7. **Calibrar**: na página, `calibrar` > iniciar; passe um volume conhecido pelo hidrômetro (um balde de 10 L, por exemplo); informe os litros e conclua. A placa grava pulsos por litro = pulsos contados ÷ litros, com mínimo de 20 pulsos. Faça isso antes de a unidade estar ocupada: a água da calibração entra no total do canal.
8. **Comparar com o mostrador**: anotar a leitura mecânica e o acumulado da placa no mesmo momento, para a conferência do fechamento.
9. **Conferir o broker**: `mosquitto_sub -t 'moronavila/agua-consumo/+/#' -v` deve mostrar `estado online` e uma telemetria a cada 5 minutos.

Enquanto o canal não for calibrado, o fator padrão é 10 pulsos por litro e os litros saem errados. O sistema só deve usar o ponto depois de `calibrado_em` (decisão pendente, item 10).

## Problemas conhecidos

| Sintoma | Causa provável | O que fazer |
|---|---|---|
| Acumulado não sobe com a água correndo | Sensor deslocado, trimpot mal ajustado ou luz de fora | Rever a fixação e o trimpot; conferir o LED do módulo piscando com a estrela |
| Acumulado sobe com água parada | Ruído óptico ou luz variando | Cobrir melhor o sensor; filtro de 3 ms configurável de 1 a 20 ms na página |
| Litros muito diferentes do mostrador | Fator não calibrado ou calibração com poucos pulsos | Calibrar de novo, com volume maior |
| Sem telemetria, estado `offline` | Wi-Fi, broker ou senha errados | Abrir a página local (`/api/leituras` mostra `ultimo_envio` e `fila`) |
| Telemetria sem `ts` | NTP sem resposta | Conferir o servidor de hora; sem hora não há alerta de vazamento |
| Falta de energia | Esperado: a placa segue contando na bateria, sem Wi-Fi, e envia tudo quando a energia volta | No sistema aparece como intervalo sem leituras e depois uma leitura com o consumo do período |
| Bateria fraca (`bateria_fraca`) | Queda longa ou bateria velha | Conferir a leitura contra multímetro (item 6) |
| Alerta de vazamento | Seis intervalos de 10 min com pelo menos 3 pulsos, terminando entre 00:00 e 05:00 | Conferir torneira ou boia aberta. O alerta fecha sozinho no primeiro intervalo abaixo do mínimo |
| Placa reiniciando ao ligar sensores | Curto no cabo ou muitos sensores | Ver item 27a de `pendencias.md` (resistor de 10 Ω e polyfuse); desconectar o cabo suspeito |
| Acumulado voltou a zero (placa trocada ou memória apagada) | Esperado | O sistema trata como novo ponto de partida, sem consumo negativo |

## Mensagens de comando

Pelo tópico `moronavila/agua-consumo/<id>/cmd`: `{"acao":"publicar"}` envia a telemetria na hora, `{"acao":"reiniciar"}` reinicia a placa. A página local também reinicia (`POST /reiniciar`).
