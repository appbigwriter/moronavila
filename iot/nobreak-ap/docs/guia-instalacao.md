# Guia de instalação: mini nobreak 12 V (rev. A)

Rascunho para o instalador. A placa ainda não foi roteada nem montada, então nada aqui foi conferido na bancada. Os conectores e os limites vêm de `projeto-placa.md` e do firmware.

## Antes de começar

- O nobreak entra entre a fonte do equipamento e o equipamento. Não há relé: na queda, a bateria assume sem reiniciar câmera ou AP.
- Confira a tensão máxima do equipamento. A saída acompanha a bateria, de 12 a 14,4 V. Se algum aparelho não aceitar 14,4 V, o nobreak não serve para ele sem um regulador de 12 V na saída.
- Um nobreak por equipamento (ou por dois equipamentos próximos). Soma de carga acima de uns 11 W já reduz a autonomia para menos de 3 h.
- Não ligue câmeras PoE nem os APs que já estão no banco de baterias do rack: eles não usam este nobreak.

## O que vem na caixa

| Peça | Observação |
|---|---|
| Placa do nobreak | 80 x 60 mm |
| Fonte 15 V / 2 A | substitui a fonte de 12 V original do equipamento |
| Pacote 4S2P LiFePO4 com BMS 4S | cerca de 38 Wh; dois NTC 10k no pacote (um ligado ao carregador) |
| Cabos | P4 fêmea (entrada), P4 macho (saída), conector do pacote (B+, B-, NTC) |

## Conectores da placa

| Conector | Função |
|---|---|
| J1 | entrada 15 V (P4 fêmea + borne) |
| J2 | pacote: B+, B- e as duas vias do NTC |
| J3 | saída 12 V (12 a 14,4 V), P4 macho + borne |

Proteções no caminho: polyfuse de 3 A na entrada (F1), fusível de 7,5 A no pacote (F2), polyfuse de 3 A na saída (F3).

## Montagem

1. Desligue a fonte da tomada.
2. Ligue o pacote ao J2 por último, depois de conferir a polaridade com o multímetro. Pacote invertido queima o carregador.
3. Ligue a saída J3 ao equipamento (confira o diâmetro e a polaridade do plug do equipamento).
4. Ligue a fonte de 15 V ao J1 e só depois à tomada.
5. Feche a caixa IP65. Deixe o módulo Wi-Fi no canto da caixa que fica mais perto do AP e mantenha o NTC do pacote encostado nas células.

## Primeira configuração

1. Antes de gravar, copie `firmware/include/credenciais.h` do modelo em `_comum/credenciais.exemplo.h` (o PlatformIO copia sozinho na primeira compilação) e preencha rede IoT, endereço do broker, usuário e senha. O arquivo não vai para o git.
2. Se precisar mudar algum limite (tensão de corte, temperatura de carga, capacidade do pacote), copie `firmware/include/calibracao.exemplo.json` para `calibracao.json`, deixe só as chaves que mudam e rode `python scripts/gerar_calibracao.py` dentro de `firmware/`. O script recusa valores que machucam a bateria. Sem o arquivo, valem os padrões.
3. Grave a placa pela USB-C: `pio run -t upload`.
4. Confira no broker: `moronavila/nobreak-ap/<id>/estado` deve mostrar `online` e a telemetria deve chegar a cada minuto. Para conferir os campos, salve uma mensagem e rode `python scripts/validar_telemetria.py arquivo.json`.
5. Abra a página local da placa (endereço do Wi-Fi) e veja bateria, corrente e temperatura.

## LEDs

| LED | Significado |
|---|---|
| Verde aceso | rede presente |
| Verde piscando | funcionando na bateria |
| Vermelho aceso | alerta: bateria baixa, temperatura alta, saída cortada, trocar células, NTC com defeito ou INA226 sem resposta |

## Testes depois de instalar

1. Retire a fonte da tomada por alguns segundos: o equipamento não pode reiniciar. A telemetria deve registrar `queda` e depois `volta`.
2. No sistema, peça o teste de autonomia (`teste_autonomia`, 30 minutos). A placa só aceita com a rede presente e a bateria em 80 % ou mais; ela desliga o buck, mede a descarga e para sozinha se a bateria baixar demais ou se a rede cair de verdade.
3. Anote a potência medida da carga. Se a autonomia projetada ficar abaixo de 2 h, avise o projeto: pode ser preciso o pacote 4S3P.

## Entrega

- Anote o `id` (6 últimos dígitos do MAC), o equipamento atendido e a data.
- Anote a potência medida no teste de autonomia.
- Pacote LiFePO4 troca-se pelo alerta `trocar_celulas` (capacidade medida abaixo de 70 % da nominal), não por data.
- Ver [troubleshooting-faq.md](troubleshooting-faq.md).
