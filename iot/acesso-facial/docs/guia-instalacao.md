# Guia de instalação e solução de problemas: acesso facial

Para quem sobe o servidor de segurança. Nada aqui foi testado com Frigate nem câmeras reais; os pontos marcados **A CONFIRMAR** dependem da versão instalada (ver [pendencias.md](pendencias.md)).

## Antes de começar

- Servidor local com Docker e Docker Compose, disco para as gravações e acesso à rede das câmeras.
- Mosquitto no mesmo servidor ([iot/infra/mosquitto](../../infra/mosquitto/README.md)), com usuário e senha (US-07).
- No sistema: as três rotas `/api/seguranca/*` publicadas e um token do agente (US-10).
- As 4 câmeras com IP fixo e o caminho RTSP anotado.

## Passo a passo

Atalho: `./setup.sh` (dentro de `servidor/`) faz os passos 1 e 2 que não pedem decisão sua: confere o Docker, cria `config/` e `gravacoes/`, copia os arquivos de exemplo que faltam (sem sobrescrever nada), valida o `docker-compose.yml` e lista o que ainda precisa ser preenchido. `./setup.sh --criar-rede` cria a rede só para testar isolado; `./setup.sh --subir` roda `docker compose up -d` quando tudo estiver preenchido. Ele nunca inventa senha nem token.

1. **Rede Docker.** Crie a rede que o compose espera e ligue o Mosquitto nela: `docker network create moronavila_iot`.
2. **Arquivos de configuração**, dentro de `servidor/`:
   - `cp frigate.env.exemplo frigate.env` e preencha IPs das câmeras e senhas;
   - `cp ../agente/agente.exemplo.env ../agente/agente.env` e preencha `SISTEMA_URL`, `SECURITY_AGENT_TOKEN` e as credenciais do MQTT;
   - `mkdir config && cp frigate.config.exemplo.yml config/config.yml`.
   Esses arquivos com valores reais ficam fora do git.
3. **Fixe a versão do Frigate** em `docker-compose.yml` (a tag `stable` muda sem aviso) e confirme que ela tem reconhecimento facial.
4. **Suba só o Frigate primeiro:** `docker compose up -d frigate`. Abra `http://127.0.0.1:5000` no servidor e confira as 4 câmeras com imagem.
5. **Descubra a API de rostos** em `http://127.0.0.1:5000/api/docs` e preencha no `agente.env`: `FRIGATE_ROSTOS_LISTAR`, `FRIGATE_ROSTOS_ADICIONAR` e `FRIGATE_ROSTOS_REMOVER` (com `{nome}` onde vai o nome). Se a remoção for `DELETE`, defina `FRIGATE_ROSTOS_REMOVER_METODO=DELETE`; se o campo da foto não se chamar `file`, defina `FRIGATE_ROSTOS_CAMPO_ARQUIVO`.
6. **Suba o agente:** `docker compose up -d agente` e acompanhe com `docker compose logs -f agente`.
7. **Teste de ponta a ponta:** passe diante de uma câmera e veja, nos logs, a linha `evento ... confirmado=...`. Depois confirme no sistema que o evento chegou.

Para testar o agente sem Frigate, use `GRAVADOR=arquivos` no `agente.env`: os rostos ficam em pastas em `/dados/rostos`.

## Testes de software (sem equipamento)

Em `agente/`: `py -m venv .venv`, `.venv\Scripts\pip install -r requirements-dev.txt`, `.venv\Scripts\python -m pytest`. Devem passar todos; o conjunto inclui servidores HTTP falsos locais para o sistema e para o Frigate.

## Solução de problemas

| Sintoma | Causa provável | O que fazer |
|---|---|---|
| Agente sai logo ao subir com "Variável X não definida" | falta valor no `agente.env` | preencher a variável citada |
| `AdaptadorNaoConfigurado` | rotas de rostos vazias | passo 5 |
| Log "sincronização falhou" | sistema fora do ar, token errado ou rota ainda não publicada | testar `curl -H "Authorization: Bearer $TOKEN" $SISTEMA_URL/api/seguranca/pessoas.json` |
| "pessoa ... ignorada: id fora do padrão" | id com caractere que não seja letra, número, `_` ou `-` | corrigir o id no sistema; o agente não envia esse rosto |
| Erro HTTP 404/405 ao adicionar ou remover rosto | rota ou método diferentes na versão do Frigate | conferir `/api/docs` e ajustar as variáveis do passo 5 |
| `ValueError: resposta de rostos não reconhecida` | a lista de rostos vem num formato novo | ver `nomes_da_resposta` em `gravador.py` e acrescentar a forma |
| Nenhum evento, sem erro no log | o Frigate não publica `sub_label` como o agente espera, ou o prefixo do MQTT é outro | assinar o tópico (`mosquitto_sub -t 'frigate/events'`) e comparar com `frigate_mqtt.py`; conferir `FRIGATE_MQTT_PREFIXO` |
| Só eventos "não confirmados" | uma das duas câmeras do sentido não detecta | conferir nomes das câmeras (`CAMERA_C1..C4`), ângulo e luz |
| Eventos acumulam em `/dados/fila` | sistema recusa com 5xx, 401, 403 ou 429 | resolver no sistema; o agente repete sozinho e o id evita duplicar |
| Eventos em `/dados/fila/rejeitados` | o sistema respondeu 400, 404, 413 ou 422 | contrato das rotas diferente; abrir o arquivo e comparar com o esperado |
| Mosquitto recusa a conexão | usuário ou senha errados | conferir `MQTT_USUARIO` e `MQTT_SENHA` nos dois `.env` |

## Onde olhar

- Logs: `docker compose logs agente` e `docker compose logs frigate`. O agente escreve uma linha JSON por registro (`LOG_FORMATO=texto` volta ao texto simples; `LOG_NIVEL` muda o nível). Cada evento traz `evento_id`, `classificacao`, `sentido`, `camera`, `confirmado` e `alerta`.
- Métricas: com `METRICAS_PORTA` diferente de 0, o agente serve `/metricas` (texto Prometheus: mensagens do Frigate, eventos criados, envios ok, rejeitados e adiados, fila, sincronização) e `/saude`. Só escuta em `127.0.0.1`; dentro do Docker use `METRICAS_HOST=0.0.0.0` e publique a porta só em `127.0.0.1` no compose.
- Antes de subir: `python -m agente.configuracao agente.env` (dentro de `agente/`) confere o `.env` e recusa token e senha de exemplo, token com menos de 16 caracteres, `SISTEMA_URL` em http fora da máquina e métricas fora do loopback sem `METRICAS_TOKEN`. O agente faz a mesma conferência ao iniciar e não sobe se houver erro.
- Defesa da entrada: `FRIGATE_MSG_POR_S` (padrão 50), `FRIGATE_MSG_RAJADA` (200) e `FRIGATE_MSG_MAX_BYTES` (64 KB) descartam o excesso de mensagens do Frigate e contam em `mensagens_frigate_limitadas_total` e `mensagens_frigate_grandes_total`; `FILA_MAX` (20000) limita a fila em disco (`eventos_descartados_total`). Não existe webhook do Frigate: a entrada é só MQTT, protegido por usuário e senha do broker.
- `/metricas` com `METRICAS_TOKEN` exige `Authorization: Bearer <token>`. `/saude` devolve 503 com o motivo se o MQTT está fora há mais de 2 min ou se a biblioteca de rostos não sincroniza há mais de três ciclos mais 15 min; serve de `healthcheck`. Também há `mqtt_conectado`, `fila_mais_antiga_s` e o tempo dos envios nas métricas. Tokens e senhas saem como `***` nos logs.
- Nova tentativa: sem resposta do sistema, o envio e a sincronização esperam 5 s, 10 s, 20 s... até 5 min (envio) ou 15 min (sincronização). Ajuste com `ENVIO_RETRY_*` e `SYNC_RETRY_*` (ver `agente.exemplo.env`). Os eventos ficam na fila em disco o tempo todo.
- Contrato das rotas do sistema: [contrato-api-sistema.md](contrato-api-sistema.md).
- Estado do agente: volume `agente-dados` (`biblioteca.json`, `fila/`, `fila/rejeitados/`).
- Pendências conhecidas: [pendencias.md](pendencias.md).
