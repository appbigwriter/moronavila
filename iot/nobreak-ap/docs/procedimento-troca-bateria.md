# Procedimento de troca da bateria

Para trocar o pacote 4S2P LiFePO4 quando o alerta `trocar_celulas` acende (capacidade medida abaixo de 70 % da nominal) ou quando uma célula inchar, vazar ou esquentar. Rascunho: não foi testado com a placa montada.

## Segurança

- Bateria de lítio em curto pega fogo. Use ferramenta isolada, tire anéis e pulseiras, trabalhe sem pressa e longe de material inflamável.
- Substitua o pacote inteiro (as 8 células e o BMS). Não misture células novas com velhas.
- O pacote novo precisa ser LiFePO4 4S2P com BMS 4S de 10 A e balanceamento, o mesmo do projeto. Lítio comum (NMC) não serve: o carregador regula em 14,22 V e o corte é a 11,6 V.
- Célula inchada, com cheiro ou quente: não carregue, não perfure. Leve a um ponto de descarte de baterias.

## Antes

1. Se for possível, peça ao sistema `{"cmd":"publicar"}` e anote `capacidade_medida_wh`, `wh_carregados` e `wh_descarregados`: servem de histórico do pacote velho.
2. Avise quem usa o equipamento: a troca exige desligar a fonte e o pacote, então câmera ou AP ligados na saída ficam sem energia durante o serviço. Escolha um horário de pouco uso.
3. Confirme com o multímetro que a polaridade do conector do pacote novo é a do J2 (B+, B-).

## Troca

1. Desligue a fonte de 15 V (J1). Com a fonte desligada e o pacote fora, a saída fica sem energia.
2. Solte o pacote do J2. Desencaixe primeiro o B-, depois o B+, e anote ou fotografe as duas vias do NTC.
3. Retire o pacote e o NTC antigo (ele fica colado nas células).
4. Cole o NTC novo (ou o mesmo, se estiver bom) encostado nas células do pacote novo, como no antigo. O NTC precisa medir a célula, não o ar.
5. Confira, antes de ligar, que o fusível F2 (7,5 A) está inteiro.
6. Ligue o pacote novo ao J2 **por último**, depois de conferir a polaridade com o multímetro. Pacote invertido queima o carregador.
7. Religue a fonte de 15 V.

## Zerar a memória do contador de carga

O contador guarda na flash (NVS) a energia, se já foi calibrado e a capacidade medida. Com o pacote novo esses valores são do pacote velho: o alerta `trocar_celulas` continuaria aceso até a próxima descarga completa medida, e o percentual ficaria errado até a primeira carga completa.

Com a placa ligada e online, depois de ligar o pacote novo, mande pelo MQTT (`moronavila/nobreak-ap/<id>/cmd`):

```json
{"cmd":"zerar_contador"}
```

A placa apaga a energia, o `calibrado`, a capacidade medida e os totais de Wh na memória e na flash, sem reiniciar e sem mexer na saída. Ela estima a carga pela tensão em repouso (`calibrado: false`) e publica o estado novo: o alerta `trocar_celulas` apaga. Se a placa estiver em teste de autonomia, o comando usa 0 % como ponto de partida; deixe a recalibração em 100 % acertar o valor.

Sem rede, o caminho antigo continua valendo, pela USB-C, em `firmware/`: `pio run -t erase`, depois `pio run -t upload`. Wi-Fi e senha do broker ficam no `credenciais.h` e entram na compilação, assim como o `calibracao.json`, se existir.

## Depois

1. Confira na página local: bateria perto de 13 V em repouso, corrente de carga positiva, temperatura coerente com o ambiente.
2. `calibrado: false` é esperado. Deixe o nobreak carregar até o fim (alerta `carga_completa` na telemetria): a partir daí o contador recalibra em 100 %.
3. Com o pacote cheio e a rede presente, rode o teste de autonomia de 30 min (`teste_autonomia`) e anote a autonomia projetada.
4. Em uma queda longa de verdade, ou em um teste até o corte, o firmware mede a capacidade real. Confira que `capacidade_medida_wh` fica perto de 38 Wh.
5. Registre a data da troca e o lote das células. Descarte o pacote velho em ponto de coleta.
