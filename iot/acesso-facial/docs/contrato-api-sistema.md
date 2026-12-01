# Contrato das rotas /api/seguranca/* (agente local e sistema principal)

Estado: **o contrato está conferido do lado do agente e da migration; as rotas ainda não existem no sistema** (nenhum arquivo do repositório as implementa). Quem implementar deve seguir este documento. A conferência é automática: `agente/agente/contrato.py` e `agente/tests/test_contrato.py` (inclui comparar os `CHECK` da migration `20261201_iot_acesso-facial.sql` com os valores do agente).

Autenticação em todas: `Authorization: Bearer <SECURITY_AGENT_TOKEN>`. O agente só faz conexões de saída (HTTPS) e tem timeout de 15 s.

## GET /api/seguranca/pessoas.json

Resposta 200: uma lista, ou `{"pessoas": [...]}`. Cada pessoa:

| Campo | Tipo | Obrigatório | Observação |
|---|---|---|---|
| `id` | uuid (texto) | sim | `residents.id` ou `visitors.id`; as duas são uuid |
| `tipo` | `residente` ou `visitante` | sim | |
| `nome` | texto | não | só para mensagens; não vai ao Frigate |
| `ativo` | booleano | não (padrão `true`) | residente com vaga e habilitado |
| `bloqueado` | booleano | não (padrão `false`) | ex-residente que ainda gera alerta com nome (item 4 de `pendencias.md`) |
| `foto_hash` | texto | não | muda quando a foto muda; vazio = sem foto, a pessoa não entra na biblioteca |
| `dias_agendados` | lista de `YYYY-MM-DD` | só visitante | dia no fuso de São Paulo |

O agente guarda a pessoa no Frigate com o nome `<tipo>_<id>` (por exemplo `residente_6f1c...`): só letras, números, `_` e `-`, no máximo 64 caracteres no id. Um uuid cabe.

## GET /api/seguranca/fotos/:id

Devolve os bytes da imagem (JPEG ou PNG) da pessoa de `:id`. Hoje o agente passa só o `id`, sem o tipo. Como `residents.id` e `visitors.id` são uuid gerados ao acaso, a chance de repetir é desprezível; a rota pode procurar nas duas tabelas. Se preferir blindar, aceitar `?tipo=residente|visitante` é compatível (o agente passaria a mandar). Decisão do item 3 de `pendencias.md`, ainda aberta.

## POST /api/seguranca/eventos

Cabeçalhos: `Content-Type: application/json` e `Idempotency-Key: <id do evento>`. Corpo, um objeto com exatamente estes campos:

| Campo | Tipo | Coluna em `access_events` |
|---|---|---|
| `id` | uuid | `id` (chave; `INSERT ... ON CONFLICT (id) DO NOTHING`) |
| `pessoa_tipo` | `residente`, `visitante` ou `null` | `pessoa_tipo` |
| `pessoa_id` | uuid ou `null` | `resident_id` se residente, `visitor_id` se visitante |
| `sentido` | `entrada` ou `saida` | `sentido` |
| `ocorrido_em` | ISO 8601 com fuso (UTC) | `ocorrido_em` |
| `camera` | `C1` a `C4` | `camera` (primeira que viu a pessoa) |
| `cameras` | lista de `C1` a `C4`, inclui `camera` | `cameras` |
| `confianca` | número de 0 a 1, 3 casas | `confianca` |
| `confirmado` | booleano | `confirmado` |
| `classificacao` | `residente_ativo`, `visitante_no_dia`, `visitante_fora_do_dia`, `ex_residente_bloqueado`, `nao_identificado` | `classificacao` |
| `alerta` | booleano | `alerta` |
| `observacao` | texto (pode ser vazio) | `observacao` |

`pessoa_tipo` e `pessoa_id` vêm juntos ou os dois nulos; nulos só em `nao_identificado`.

Respostas:

| Código | O que o agente faz |
|---|---|
| 200, 201, 204 | entregue; apaga da fila |
| 409 | duplicado, conta como entregue |
| 400, 404, 413, 422 | rejeitado em definitivo; move para `fila/rejeitados/` e registra erro |
| 401, 403, 429, 5xx, rede | tenta de novo com espera crescente (`ENVIO_RETRY_*`); a fila em disco guarda os eventos |

Use 404 só para "pessoa não existe". Se o sistema devolver 404 por rota não implementada, o agente descarta o evento: **suba a rota antes de ligar o agente em produção**.

## Pontos que o contrato ainda deixa em aberto

1. Foto sem o tipo (acima).
2. A imagem do não identificado (`imagem_path`): não há rota de envio; é a US-04.
3. Versão do contrato: não há campo `versao`. Se o corpo mudar, mude também o agente e os testes juntos.
4. `ts` do agente é o da primeira detecção; o relógio do servidor do Frigate precisa estar certo (NTP).
