# Requisitos: Medidor de consumo de energia

Status: rascunho (relato em 30/11/2026)

## Objetivo
Medir o consumo de energia (kWh) de cada unidade da propriedade (quartos, cozinha) para cobrar de cada residente o que ele gastou. O residente acompanha o consumo pelo aplicativo.

Integração com o sistema, cobrança e o que o residente vê: [../../_comum/medicao-por-unidade.md](../../_comum/medicao-por-unidade.md). Este arquivo trata só do que é específico da energia.

## Medição
- Um PZEM-016 por circuito medido. É a versão RS485 do PZEM-004T: mesmo circuito de medição, mas com barramento RS485 (Modbus), que aceita vários medidores no mesmo par de fios e cabos de dezenas de metros. Com o PZEM-004T (TTL), ligar vários em paralelo exige mexer nos resistores de cada módulo.
- Faixa de 0 a 100 A com TC de núcleo aberto (instala sem cortar fio), tensão de 80 a 260 V.
- Também envia tensão, corrente, potência e fator de potência, para o administrador ver picos e desligamentos.

## Rede elétrica
- Rev. A: 127 V monofásico (fase + neutro).
- Chuveiros podem ir para 220 V bifásico depois. O PZEM-016 aceita de 80 a 260 V; no bifásico a tensão é tirada entre as duas fases e o TC passa por uma delas. A placa já deve prever borne de tensão que aceite 220 V.
- O chuveiro de 127 V puxa até cerca de 45 A (5.500 W). O TC de 100 A cobre com folga.

## Pontos medidos
- Todos os quartos, um ponto por quarto (incluindo o chuveiro, se ele estiver no circuito do quarto).
- A unidade "Áreas compartilhadas" (cozinha, sala, áreas externas etc.), com 1 a 3 circuitos somados.
- Se o chuveiro de um quarto tiver circuito próprio no quadro, ele vira um segundo ponto do mesmo quarto.

## Condições de operação
- Local de instalação: quadro de distribuição (se central) ou caixa junto ao quarto. **a definir**
- Ambiente interno, invólucro fechado sem acesso do residente.
- Distância até o access point mais próximo: **a definir**

## Alimentação
Fonte isolada 5 V (HLK-PM01 ou similar) ligada na própria rede medida, com fusível na entrada.
- Consumo: menos de 1 W por placa, mais 0,2 W por PZEM.
- Queda de energia: o total acumulado fica no PZEM e na memória da placa; ao voltar, a placa retoma sem perder leitura. Durante a queda não há consumo a medir.

## Interfaces
- Sensores: PZEM-016 (RS485 Modbus, TC de núcleo aberto 100 A), 1 a 8 por placa.
- Atuadores: Nenhum.
- Comunicação: Wi-Fi 2,4 GHz + MQTT (`moronavila/energia/<id>/...`)
- Interface local (LED, botão, display):

## Exemplo de telemetria
```json
{"canais": [{"canal": 1, "acumulado": 1234.567, "v": 127.4, "a": 3.42, "w": 432.0, "fp": 0.98}], "ts": "2026-11-30T21:05:00-03:00"}
```

## Custo
- Custo-alvo por unidade:
- Quantidade de unidades:

## Critérios de aceite
- [ ]
