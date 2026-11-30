# Requisitos: medidor de consumo de energia

Status: revisto em 30/11/2026. A medição passa a ser feita por disjuntores inteligentes prontos (Aitek Alpha-705), um por circuito. A placa própria com PZEM-016 ficou guardada em `../alternativa-placa-propria/`.

Integração com o sistema, cobrança e o que o residente vê: [../../_comum/medicao-por-unidade.md](../../_comum/medicao-por-unidade.md). Este arquivo trata só do que é específico da energia.

## Objetivo
Medir o consumo de energia (kWh) de cada unidade (12 quartos e a unidade "Áreas compartilhadas") para cobrar do residente principal o que a unidade gastou. O residente acompanha o consumo pelo aplicativo.

## Aparelho: Aitek Alpha-705

Dados dos anúncios e do site do fabricante (https://aitekbrasil.com/disjuntor-wi-fi-alpha-705/), **não conferidos em bancada**:
- disjuntor de trilho DIN, 63 A, com medição de consumo e Wi-Fi 2,4 GHz;
- tensão de operação 100 a 240 V (um anúncio diz 85 a 265 V);
- ligação obrigatória fase + neutro (L+N); fase + fase (L+L) não é aceita;
- vem com as proteções de tensão ajustadas para 220 V;
- configurado pelos apps Tuya / Smart Life / Aitek Smart (nuvem Tuya);
- precisão da medição: desconhecida. Um revendedor diz que não é compatível com Home Assistant.

## Pontos medidos
- Um Alpha-705 por circuito, no quadro de distribuição.
- 12 quartos, cada um com 1 ou 2 circuitos (2 quando o chuveiro tem circuito próprio; a medir no local). Os circuitos do mesmo quarto são somados na mesma unidade.
- Áreas compartilhadas (cozinha, sala, áreas externas etc.): 1 a 3 circuitos, somados na mesma unidade.
- Total previsto: de 13 a 27 aparelhos, conforme o levantamento do quadro.

## Rede elétrica
- 127 V monofásico (fase + neutro). **Antes de ligar a carga**, ajustar no app as proteções de subtensão e sobretensão de cada aparelho para 127 V; com o ajuste de fábrica (220 V) ele desarma.
- Chuveiro em 220 V bifásico (fase + fase) **não é suportado** pelo Alpha-705. Se algum circuito passar para 220 V bifásico, ele precisa de outro medidor (a placa própria com PZEM-016 aceita).
- O chuveiro de 127 V puxa até cerca de 45 A (5.500 W), dentro dos 63 A do disjuntor. A curva de disparo e a coordenação com os disjuntores existentes precisam ser conferidas por um eletricista.

## Relé interno
O Alpha-705 pode desligar o circuito pelo app. **Não usar o corte remoto para suspender residente** (inadimplência, bloqueio): o aparelho é medidor e proteção. O serviço de leitura do sistema só lê, nunca manda desligar.

## Comunicação
- Wi-Fi 2,4 GHz no quadro elétrico (caixa metálica pode atrapalhar o sinal; testar o alcance com 1 aparelho).
- O sistema não depende da nuvem Tuya para cobrar: um serviço no servidor local lê cada disjuntor pela rede local (protocolo local Tuya, biblioteca `tinytuya`) e publica no contrato MQTT do sistema. Ver `../integracao-tuya/` e `rede-tuya.md`.
- Mensagem publicada: `moronavila/energia/<id>/telemetria` com `canais[].acumulado` em kWh (mesmo formato de `medicao-por-unidade.md`).

## Exemplo de telemetria
```json
{"canais": [{"canal": 1, "acumulado": 1234.567, "v": 127.4, "a": 3.42, "w": 432.0}], "ts": "2026-11-30T21:05:00-03:00"}
```

## Queda de energia
O total acumulado fica no aparelho (a confirmar se sobrevive à falta de energia e ao reset). O serviço trata total que diminui como novo ponto de partida, nunca como consumo negativo.

## Critérios de aceite (bancada com 1 aparelho, antes de comprar os demais)
- [ ] Erro de medição de kWh dentro do aceitável contra uma referência (medidor da concessionária ou alicate wattímetro), com carga resistiva e com o chuveiro.
- [ ] Leitura local com `tinytuya` funcionando: identificar os DPs de energia, potência, corrente e tensão e a escala de cada um.
- [ ] Sem internet: o aparelho continua medindo, protegendo e respondendo na rede local; o acumulado não se perde.
- [ ] Proteções ajustadas para 127 V sem desarme indevido.
- [ ] Sinal Wi-Fi suficiente dentro do quadro.
