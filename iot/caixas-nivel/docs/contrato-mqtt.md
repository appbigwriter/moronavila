# Contrato MQTT: controlador de bombas (rev. A)

Vale para as duas placas (cima e baixo). Broker: Mosquitto no servidor local de segurança, VLAN 40, porta 1883, usuário e senha por placa, sem TLS (ver `iot/CONSOLIDACAO-REDE-SISTEMA.md`, seção 2).

`<id>` são os 6 últimos dígitos hexadecimais do MAC da placa. O papel (`cima` ou `baixo`) vem no próprio JSON.

| Tópico | Sentido | QoS / retain | Conteúdo |
|---|---|---|---|
| `moronavila/caixas-nivel/<id>/estado` | placa → agente | 1, retain | `online` ao conectar; `offline` pelo last will |
| `moronavila/caixas-nivel/<id>/telemetria` | placa → agente | 0 | estado completo, a cada 60 s e a cada mudança |
| `moronavila/caixas-nivel/<id>/evento` | placa → agente | 0 | uma mensagem por partida, parada ou pedido recusado |
| `moronavila/caixas-nivel/<id>/cmd` | agente → placa | 1 | comandos (abaixo) |
| `moronavila/caixas-nivel/<id>/cmd/resposta` | placa → agente | 0 | `{"cmd":..., "ok":true}` ou `{"ok":false,"erro":"..."}` |

As bombas não dependem do MQTT. Se o broker ou a rede caírem, a lógica continua nas placas, e o elo entre elas é ESP-NOW.

## Telemetria, placa de cima

```json
{
  "papel": "cima", "fw": "A.1", "uptime_s": 3600, "rssi": -61,
  "canal": 6, "canal_configurado": 6,
  "entradas_validas": true, "expansores_ok": true, "entradas": "0x0A5555",
  "caixas": [ {"n": 1, "faixa": "normal"}, ... 8 itens ],
  "caixa_r": {"nivel": "60_95", "s15": true, "s60": true, "s95": false},
  "enlace_baixo": {"recebido": true, "idade_s": 12},
  "bombas": [ {"id": "B4", "ligada": false, "modo": "auto", "falha": "nenhuma",
               "motivo": "destino_cheio", "medidor_ok": true, "corrente_a": 0.000,
               "potencia_w": 0.0, "energia_wh": 1520, "tensao_v": 221.3,
               "rele_liga": false, "rele_bloqueio": false} ],
  "alertas": ["caixa_baixa"]
}
```

- `faixa` das caixas de serviço: `baixa` (sem água no sensor de 30%), `normal`, `cheia` (água no de 90%), `incoerente` (90% com água e 30% sem: par com defeito), `desconhecida` (entrada sem mapa ou logo depois do boot).
- `caixa_r.nivel`: `abaixo_15`, `15_60`, `60_95`, `cheia`, `incoerente`, `desconhecido`.
- `entradas`: as 24 entradas já filtradas (bit 0 = entrada 1; 1 = ativa).

## Telemetria, placa de baixo

```json
{
  "papel": "baixo", "fw": "A.1", "uptime_s": 3600, "rssi": -70, "canal": 6, "canal_configurado": 6,
  "entradas_validas": true, "expansores_ok": true, "entradas": "0x000003",
  "cisternas": [ {"id": "A", "valida": true, "mA": 14.20, "pct": 63.8, "litros": 19140},
                 {"id": "B", "valida": true, "mA": 9.10, "pct": 31.9, "litros": 3190} ],
  "enlace_cima": {"recebido": true, "idade_s": 40, "nivel_r": "15_60"},
  "funcao_b3": "parada",
  "bombas": [ {"id": "B1", ...}, {"id": "B2", ...}, {"id": "B3", ...} ],
  "alertas": []
}
```

- Cisterna com `valida: false`: laço abaixo de 3,6 mA (aberto, transdutor sem alimentação) ou acima de 21 mA (curto). Sem `pct` e `litros`.
- `funcao_b3`: `parada`, `como_b1` ou `como_b2` (troca para a reserva).

## Alertas

| Nome | Quando |
|---|---|
| `caixa_baixa` | alguma caixa de serviço sem água no sensor de 30% |
| `sensor_incoerente` | par ou trio de sensores impossível (caixa ou R) |
| `r_minimo` | caixa R sem água no sensor de 15% |
| `cisterna_a_baixa`, `cisterna_b_baixa` | abaixo de 25% |
| `sensor_4_20_falha` | transdutor de cisterna fora de 3,6–21 mA |
| `sem_noticia_cima` | placa de baixo sem mensagem válida da de cima há mais de 10 min (B1 não liga sozinha) |
| `falha_bomba` | alguma bomba travada em falha (`nao_partiu`, `seco`, `sobrecorrente`, `tempo_maximo_repetido`: duas paradas seguidas por tempo máximo, sensor de cheia provavelmente travado) |
| `tempo_maximo` | alguma bomba parou pelo tempo máximo |
| `troca_reserva` | B3 assumiu a função de B1 ou B2 |
| `reserva_indisponivel` | bomba em falha e a B3 não pode assumir (configuração `reserva`) |
| `medidor_sem_comunicacao` | PZEM-016 sem resposta há mais de 5 s |
| `pressostato` | pressostato da B4 atuou com a bomba ligada |
| `boia_minima` | boia de nível mínimo da origem sem água |

Alertas derivados que ficam para o sistema (não saem da placa): falta d'água da concessionária (cisterna A caindo sem recuperar), B4 ligando muito mais vezes que o normal (vazamento), placa sem telemetria (`estado` = `offline`).

## Eventos

```json
{"bomba": "B1", "acao": "desliga", "motivo": "destino_cheio",
 "duracao_s": 412, "corrente_media_a": 4.12, "kwh": 0.381, "uptime_s": 7201}
```

- `acao`: `liga`, `desliga` ou `recusado` (pedido manual recusado).
- `motivo`: `partida_auto`, `partida_manual`, `destino_cheio`, `protecao` (origem baixa, sensor inválido, boia mínima), `sem_permissao` (sem notícia da placa de cima ou nível da R incoerente), `tempo_maximo`, `manual_desliga`, `manual_fim`, `falha_nao_partiu`, `falha_seco`, `falha_sobrecorrente`, `recusado_protecao`, `recusado_intervalo`.
- `kwh` vem da diferença do contador de energia do PZEM entre a partida e a parada.
- A placa não tem relógio de parede confiável: o agente usa a hora em que recebeu a mensagem como `registrado_em`.
- Eventos ficam numa fila de 16 na memória; com o MQTT fora por muito tempo, os mais antigos se perdem (ver pendências).

## Comandos (`cmd`) que o agente local pode publicar

O agente consulta `GET /api/iot/comandos` a cada ~30 s e publica no `cmd` da placa certa (B4 na placa de cima; B1, B2 e B3 na de baixo). Comando para bomba que não existe na placa volta com erro.

| Comando | Efeito |
|---|---|
| `{"cmd":"bomba","bomba":"B1","acao":"liga","minutos":10}` | liga manualmente por até `minutos` (limitado ao tempo máximo da bomba), com as mesmas proteções. Recusado (`recusado_protecao` ou `recusado_intervalo`) se a origem estiver baixa ou se a bomba desligou há menos de 5 min. Na B1 o comando manual funciona mesmo sem notícia da placa de cima, mas só pelo tempo pedido |
| `{"cmd":"bomba","bomba":"B1","acao":"desliga"}` | desliga e mantém desligada (relé de bloqueio acionado) até `auto` |
| `{"cmd":"bomba","bomba":"B1","acao":"auto"}` | volta ao automático |
| `{"cmd":"reset_falha","bomba":"B1"}` | libera bomba travada por `nao_partiu`, `seco`, `sobrecorrente` ou `tempo_maximo_repetido`, depois de conferida no local |
| `{"cmd":"publicar"}` | telemetria imediata |
| `{"cmd":"reiniciar"}` | reinicia a placa (relés soltam durante o reinício) |
| `{"cmd":"config","valores":{"chave":"valor"}}` | grava configuração na NVS e reinicia. Chaves como na página local (`papel`, `mapa`, `canal`, `b1_tempo_max_min`, `b4_i_parada`, `reserva`...). Recomendado só para o administrador |

## Mapeamento para o banco (`supabase/migrations/20261201_iot_caixas-nivel.sql`)

| MQTT | Tabela |
|---|---|
| telemetria `caixas[n].faixa` | `iot_nivel_leituras` (`reservatorio_id` = `CX<n>`, `faixa`) — gravar só quando mudar e uma vez por hora |
| telemetria `caixa_r.nivel` | `iot_nivel_leituras` (`R`, `faixa` = `abaixo_15`/`15_60`/`60_95`/`cheia`/`incoerente`) |
| telemetria `cisternas[]` | `iot_nivel_leituras` (`CA`/`CB`, `nivel_pct`, `litros`, `corrente_ma`, `valida`) — a cada 5 min |
| telemetria `bombas[]` | `iot_bombas` (`ligada`, `modo`, `falha`, `estado_em`) |
| `evento` | `iot_bomba_eventos` |
| `alertas` | notificações do administrador (a definir no PRD) |
