# Problemas comuns e perguntas frequentes (mini nobreak, rev. A)

Rascunho: as causas vêm da lógica do firmware e do contrato MQTT, sem teste na bancada. Os nomes dos alertas e eventos são os de [contrato-mqtt.md](contrato-mqtt.md).

## Alertas

| Alerta | Quando | O que fazer |
|---|---|---|
| `bateria_baixa` | pacote abaixo de 30 % (volta a 35 %) | confira se houve queda longa; se a rede está presente e a bateria não sobe, veja o carregador e a temperatura |
| `temperatura_alta` | NTC acima de 50 °C | ventilação e sol na caixa; a carga só funciona entre 0 e 45 °C |
| `saida_cortada` | saída desligada a 11,6 V | normal depois de uma queda longa; a saída volta sozinha quando a rede está presente e a bateria passa de 12,8 V |
| `trocar_celulas` | capacidade medida abaixo de 70 % da nominal | o pacote envelheceu; troque as células |
| `sensor_temperatura` | NTC aberto ou em curto | confira o cabo e o conector do NTC; sem NTC válido a carga fica bloqueada |
| `medidor` | INA226 sem resposta | barramento I2C, solda do INA226; sem medidor não há teste de autonomia, mas o buck e a saída não ficam presos |
| `sobrecorrente` | o pino de alerta do INA226 foi acionado (corrente acima do limite) | carga com defeito ou curto na saída |

## Perguntas

**A fonte voltou e a saída continua desligada.** Depois do corte a 11,6 V a saída só religa com rede presente e bateria acima de 12,8 V. Com a rede presente a bateria carrega com 1 A; deixe carregar. Se a bateria não carregar (temperatura fora de 0 a 45 °C, NTC ausente, carregador com defeito), a saída continua cortada mesmo com a rede de volta, e o equipamento fica sem energia: resolva a causa da carga. Há uma pendência aberta sobre religar sempre que houver rede (item 50 de `pendencias.md`).

**A bateria não carrega.** Veja `carregador` na telemetria. Ele fica falso quando a temperatura está fora de 0 a 45 °C, durante o teste de autonomia, ou se o NTC está com defeito. O carregador BQ24650 também para sozinho com a bateria cheia.

**Faltou luz e a saída cortou antes de eu esperar.** Confira a carga real: a autonomia estimada usa a média de descarga dos últimos 5 minutos. Câmeras com infravermelho gastam mais à noite. Rode o teste de autonomia com a carga ligada.

**O percentual da bateria parece errado.** Antes da primeira carga completa o valor vem da tensão em repouso, que é pouco precisa em LiFePO4 (`calibrado: false`). Depois de uma carga completa, o contador se recalibra em 100 % e passa a contar a energia que entra e sai. Deixe o nobreak carregar até o fim uma vez.

**O teste de autonomia foi recusado.** O campo `teste_recusado` diz o motivo: `sem_rede`, `bateria_insuficiente` (abaixo de 80 %), `duracao_invalida` (de 1 a 240 min) ou `teste_em_andamento`.

**O teste parou antes do fim.** Veja `resultado_teste.motivo_fim`: `queda_real` (a rede caiu de verdade), `tensao_minima` (12,4 V), `carga_minima` (50 %), `medidor_falhou` ou `cancelado`. Um teste com menos de 1 minuto de carga mensurável sai com `valido: false`.

**A placa travou.** O estado do contador sobrevive ao reinício. Se o ESP32 travar, a saída continua como estava: ligada se não havia corte, cortada se o PWM do corte estava ativo (o hardware religa a saída se o PWM parar, e o BMS protege o pacote nesse caso). Um comando `reiniciar` não desliga a saída.

**Sem Wi-Fi depois do corte.** É esperado. Com a saída cortada e sem rede, a placa desliga o Wi-Fi para poupar o pacote. Ela volta quando a rede volta.

**Os dados do intervalo sem Wi-Fi sumiram.** Os eventos (queda, volta, corte, religamento) ficam guardados e vão na primeira mensagem depois da reconexão. As leituras comuns daquele intervalo não são guardadas nesta revisão.

**Quero mudar o limite de corte ou a temperatura de carga.** Use `firmware/include/calibracao.json` e `scripts/gerar_calibracao.py`. O gerador e o compilador recusam valores fora da faixa segura de 4S LiFePO4. Depois, grave a placa de novo.

## Perguntas sobre a página local e a telemetria

**O gráfico da página só tem alguns minutos.** O histórico (24 horas, um ponto por minuto) fica só na memória da placa. Quando ela reinicia (`reiniciar`, watchdog ou falta total de energia), recomeça do zero. As faixas cinza do fundo são os minutos sem rede.

**A página não abre ou demora.** A página só responde com o Wi-Fi ligado. Depois do corte a 11,6 V, sem rede, a placa desliga o Wi-Fi de propósito. Veja `rssi_dbm` na telemetria: abaixo de -80 dBm o sinal é fraco, e mudar o AP ou o módulo de lugar ajuda.

**Para que servem `uptime_s` e `heap_livre_b`.** `uptime_s` mostra há quanto tempo a placa não reinicia: valores baixos e repetidos indicam travamento ou queda de energia. `heap_livre_b` é a memória livre; se cai a cada hora sem voltar, há vazamento e vale abrir um chamado.

**`bateria_w` e `carga_w` são diferentes?** `carga_w` é só o que o equipamento tira da bateria (0 com a rede presente). `bateria_w` é a potência no pacote, com sinal: negativa descarregando, positiva carregando.

**Quando trocar a bateria?** Veja [procedimento-troca-bateria.md](procedimento-troca-bateria.md). O gatilho é o alerta `trocar_celulas`, não uma data.

**Troquei a bateria e o alerta `trocar_celulas` não apagou.** O contador guarda a capacidade medida do pacote velho na flash. Mande `{"cmd":"zerar_contador"}` (sem rede, apague a flash e grave de novo com `pio run -t erase` e `pio run -t upload`), como no procedimento de troca.

