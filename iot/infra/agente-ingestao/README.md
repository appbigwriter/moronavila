# Agente de ingestão (esboço)

Roda no servidor local, junto do broker. Assina a telemetria, o estado e os alertas de energia e de água, converte para o formato da rota `POST /api/iot/leituras` e envia à VPS. Se a VPS estiver fora, guarda em disco e reenvia na ordem. Atende os dois projetos (`iot/energia` e `iot/agua-consumo`).

**Situação:** só a parte local está pronta e testada (26 testes). A rota na VPS e o banco ainda não existem: a migração não foi aplicada. Nada aqui foi rodado contra broker ou VPS reais.

## Módulos

| Arquivo | O que faz |
|---|---|
| `mensagens.py` | converte tópico e JSON em lote; descarta canal inválido; `ts` nulo ou sem fuso usa a hora de chegada |
| `fila.py` | fila em disco (JSON Lines), ordem preservada, para na primeira falha, ignora linha truncada |
| `contato.py` | placa sem contato por mais de 1 hora (avisa uma vez por queda) |
| `envio.py` | POST com `Authorization: Bearer <IOT_AGENT_TOKEN>`; 4xx (menos 408 e 429) tira o lote da fila |
| `backoff.py` | espera crescente (5 s até 5 min) entre tentativas de envio quando a VPS falha; zera no sucesso |
| `banco_memoria.py` | imita a gravação da rota (idempotência por ponto e instante, `numeric(14,3)`, lote inválido não grava nada) |
| `rota_local.py` | servidor HTTP em 127.0.0.1 só para teste, sobre o banco em memória |
| `__main__.py` | liga tudo ao MQTT (QoS 1, sessão persistente) |

## Formato enviado

```json
{"servico":"energia","codigo":"A1B2C3","ts_do_dispositivo":true,"reenvio":false,
 "dispositivo":{"bateria_v":4.08,"rssi":-61},
 "leituras":[{"canal":1,"lido_em":"2026-12-01T00:05:00+00:00","valor":1234.567,"extra":{"v":127.4}}]}
```

`dispositivo` só existe quando a telemetria traz campos de cabeçalho (água). Outras rotas, com o corpo que o código monta:

- `/api/iot/leituras` com `{"servico","codigo","estado":"online|offline"}` (estado) ou `{"servico","codigo","alerta":{...}}` (alerta de vazamento);
- `/api/iot/sem-contato` com `{"servico","codigo"}`.

A rota na VPS precisa distinguir os três corpos pelas chaves `leituras`, `estado` e `alerta`. Idempotência: o `insert ... on conflict (point_id, lido_em) do nothing` descrito em `iot/energia/docs/integracao.md`. O `lido_em` vai em UTC.

## Uso

```
pip install -r requirements.txt
python -m pytest -q
MQTT_HOST=... MQTT_USUARIO=... MQTT_SENHA=... IOT_API_URL=https://... IOT_AGENT_TOKEN=... python -m agente_ingestao
```

Teste de ponta a ponta sem a VPS:

```
IOT_AGENT_TOKEN=teste python -m agente_ingestao.rota_local --porta 8099 --ponto A1B2C3:1:ponto-1
IOT_API_URL=http://127.0.0.1:8099 IOT_AGENT_TOKEN=teste MQTT_HOST=... python -m agente_ingestao
```

`GET /estado` (com o token) mostra o que foi gravado. A rota de teste não substitui a de produção.

O token e as senhas ficam no ambiente, nunca no git.
