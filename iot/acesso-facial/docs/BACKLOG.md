# Backlog: registro de entrada e saída por reconhecimento facial (rev. A)

Base: [PRD.md](PRD.md) e [pendencias.md](pendencias.md) (a numeração entre parênteses é a de lá). Status: `todo`, `doing`, `done`, `blocked`. Nas stories concluídas, o commit está em `SHA`. Este projeto não tem placa nem firmware; as sprints são de software e instalação.

## S-1 Agente local

### US-01 Requisitos e decisão de câmeras IP no lugar de placas
- Descrição: requisitos com 4 câmeras PoE, 2 por sentido, confirmação por duas câmeras e tabela de alertas; versão com ESP32-S3 descartada.
- Aceite: `requisitos.md` e README coerentes com a solução.
- Dependências: nenhuma.
- Status: done. `730c484`

### US-02 Agente com confirmação, sentido e classificação
- Descrição: biblioteca de rostos, regra de confirmação (60 s, ordem das câmeras), classificação, fila em disco e envio com id fixo; Dockerfile.
- Aceite: 28 testes `pytest` passam (limite de 60 s, ordem invertida, repetição, fuso do dia do visitante, fila, sincronização, mensagens do Frigate).
- Dependências: US-01.
- Status: done. `406e745`

### US-03 Ajustar o agente ao Frigate real
- Descrição: confirmar o tópico e os campos MQTT (`sub_label`, confiança) e a API de rostos; reescrever `frigate_mqtt.py` e o adaptador `FrigateRostosAConfirmar` se for diferente (itens 1 e 2). Se a versão não tiver reconhecimento facial, escrever um adaptador InsightFace.
- Aceite: biblioteca é alimentada e uma detecção real vira passagem.
- Dependências: US-06.
- Status: blocked (depende de instalar o Frigate).

### US-04 Imagem de não identificado e agrupamento
- Descrição: rota de upload da imagem do alerta com política de guarda; agrupar o mesmo desconhecido entre câmeras.
- Aceite: imagem chega ao sistema e é apagada no prazo; um desconhecido gera um evento.
- Dependências: US-03, US-10.
- Status: todo.

## S-2 Configuração do Frigate

### US-05 Configuração de exemplo e docker-compose
- Descrição: `docker-compose.yml` (Frigate e agente) e `frigate.config.exemplo.yml` para as 4 câmeras, com detecção de pessoa e reconhecimento facial; IPs e senha em variáveis.
- Aceite: YAML válido; pontos a conferir comentados.
- Dependências: US-02.
- Status: done. `41a82aa`

### US-06 Instalar o Frigate no servidor de segurança
- Descrição: subir `docker compose` com Frigate e agente; criar a rede `moronavila_iot`; ajustar o caminho RTSP e a resolução do stream de detecção ao modelo das câmeras (item 6).
- Aceite: `docker build` e `docker compose up` rodam; as 4 câmeras aparecem no Frigate.
- Dependências: US-12, US-13.
- Status: todo.

### US-07 Usuário e senha no Mosquitto
- Descrição: tirar o Mosquitto de `iot/infra/mosquitto` do modo anônimo e criar usuário e senha para o Frigate e para o agente (item 7).
- Aceite: Frigate e agente conectam só com credencial.
- Dependências: nenhuma.
- Status: todo.

## S-3 Integração com sistema

### US-08 Migration `access_events`
- Descrição: tabela com `confianca`, `camera`, `cameras` e `confirmado`, índices e políticas por função da fase 1; checagens `to_regclass`.
- Aceite: SQL escrito e revisado; roda sem erro em banco de teste.
- Dependências: US-02.
- Status: done (não aplicada em banco). `8eb03a3`

### US-09 Relatório da rev. A e pendências
- Descrição: o que foi feito, verificações, o que ficou incerto e o que precisa de decisão.
- Aceite: relatório e `pendencias.md` coerentes com o código.
- Dependências: US-08.
- Status: done. `b00d9d1`

### US-10 Rotas do sistema e contrato
- Descrição: implementar `GET /api/seguranca/pessoas.json`, `GET /api/seguranca/fotos/:id` e `POST /api/seguranca/eventos` no formato esperado pelo agente (ou ajustar `sistema.py`, `modelos.py` e `evento.py`); definir se os ids de residente e visitante podem coincidir (item 3).
- Aceite: agente sincroniza a biblioteca e envia um evento de ponta a ponta.
- Dependências: nenhuma.
- Status: todo.

### US-11 Aplicar a migration e criar a tabela de visitantes
- Descrição: revisar, ajustar o `search_path` conforme a fase 1, criar `visitors` e aplicar (itens 8 e 9).
- Aceite: `access_events` com chave para `visitors` e políticas ativas.
- Dependências: fase 1 do banco (`mv_is_admin()`).
- Status: todo.

### US-12 Regra de ex-residente e RF-54
- Descrição: decidir como alertar com nome sem manter o rosto: o sistema mantém o ex-residente na lista com `bloqueado: true` por um prazo (item 4).
- Aceite: decisão registrada; agente e sistema ajustados.
- Dependências: nenhuma.
- Status: todo.

### US-13 Prazos de guarda e aviso de câmera
- Descrição: definir a guarda de gravações e imagens de não identificados (sugestão: 7 dias) e o aviso no corredor; parte jurídica com o usuário (item 5).
- Aceite: prazos configurados no Frigate; aviso instalado.
- Dependências: nenhuma.
- Status: todo.

### US-14 Telas de quem está em casa, histórico e alertas
- Descrição: tela do último sentido de cada pessoa (com regra de desempate para "provável"), histórico por pessoa e por dia, alertas ao administrador e ao residente principal.
- Aceite: administrador vê passagens e alertas; morador vê as próprias.
- Dependências: US-10, US-11.
- Status: todo.

## S-4 Instalação e bancada

### US-15 Escolher câmeras e switch, medir o corredor
- Descrição: modelo das câmeras e do switch PoE+, comprimento do corredor, distância do rack, iluminação à noite (perguntas de `requisitos.md`; item 6).
- Aceite: lista de equipamentos e pontos de instalação registrada.
- Dependências: nenhuma.
- Status: todo.

### US-16 Instalar câmeras e cabeamento
- Descrição: 4 câmeras a 1,8 a 2,2 m de altura, cabo externo Cat6 com DPS RJ45, extensor PoE se passar de 100 m, luz branca com presença.
- Aceite: 4 câmeras no Frigate com imagem estável de dia e de noite.
- Dependências: US-15, US-06.
- Status: todo.

### US-17 Teste no corredor com luz real
- Descrição: contraluz, boné, noite, janela de 60 s com o ritmo real de caminhada, entradas e saídas simultâneas.
- Aceite: confirmação correta nos cenários do dia a dia; ajustes de ângulo e luz registrados.
- Dependências: US-16, US-03, US-10.
- Status: todo.

### US-18 Revisão e limpeza das pastas não usadas
- Descrição: revisão independente do agente e da migration; o usuário decide apagar `firmware/`, `hardware/` e `servico-reconhecimento/`.
- Aceite: relatório de revisão sem itens críticos; pastas removidas ou mantidas por decisão registrada.
- Dependências: US-17.
- Status: todo.

## S-5 Testes e documentação sem equipamento

### US-19 Testes do adaptador do Frigate e validação de nomes
- Descrição: servidor HTTP falso local para o adaptador de rostos (listar, adicionar, remover, erros), validação do nome do rosto (sem `/`, `..`, aspas ou quebra de linha) e ajustes por variável (`FRIGATE_ROSTOS_REMOVER_METODO`, `FRIGATE_ROSTOS_CAMPO_ARQUIVO`).
- Aceite: `pytest` passa; nome perigoso nunca chega ao Frigate nem vira pasta.
- Dependências: US-02.
- Status: done. `4cd759b`

### US-20 Teste de ponta a ponta do agente
- Descrição: mensagem do Frigate, passagem, evento, fila e POST contra servidores falsos do sistema e do gravador, incluindo sistema fora do ar, reinício e duplicado (409).
- Aceite: `tests/test_ponta_a_ponta.py` passa.
- Dependências: US-19.
- Status: done. `9cf6c66`

### US-21 Guia de instalação e solução de problemas
- Descrição: passo a passo do servidor e tabela de sintomas.
- Aceite: `docs/guia-instalacao.md` coerente com `docker-compose.yml` e `agente.exemplo.env`.
- Dependências: US-05.
- Status: done. `b4434ae`

### US-22 Logs estruturados do agente
- Descrição: `agente/logs.py` com formatador JSON (uma linha por registro, campos extras, exceção em campo próprio), `LOG_FORMATO` e `LOG_NIVEL`; o log de evento do `main.py` leva `evento_id`, `classificacao`, `sentido`, `camera`, `confirmado` e `alerta`.
- Aceite: 7 testes; agente importa e a suíte inteira passa.
- Dependências: US-02.
- Status: done. `7a53f43`

### US-23 Métricas básicas do agente
- Descrição: `agente/metricas.py` com contadores (mensagens do Frigate, eventos, envios ok/rejeitados/adiados, sincronizações) e medidores (fila, último envio, última sincronização) em texto Prometheus; `/metricas` e `/saude` em `METRICAS_PORTA` (0 = desligado, só `127.0.0.1` por padrão).
- Aceite: 5 testes, inclusive incremento concorrente e servidor HTTP.
- Dependências: US-22.
- Status: done. `a1cfa35`

### US-24 Política de retry configurável
- Descrição: `agente/retry.py` (espera base x fator^falhas, teto e jitter) usada no envio de eventos (`ENVIO_RETRY_*`) e na sincronização da biblioteca (`SYNC_RETRY_*`, padrão de 30 s a 15 min), no lugar do 30 s fixo e do ciclo de 5 s.
- Aceite: 12 testes; valores inválidos fazem o agente sair com mensagem clara.
- Dependências: US-02.
- Status: done. `72bcc7a`

### US-25 Script de setup do Docker
- Descrição: `servidor/setup.sh` (`--criar-rede`, `--subir`): confere Docker e compose, cria `config/` e `gravacoes/`, copia exemplos sem sobrescrever, aponta valores de exemplo ainda não trocados (sem imprimi-los) e valida o `docker-compose.yml`.
- Aceite: 9 testes com `docker` falso; execução real aponta o que falta e valida o compose.
- Dependências: US-05.
- Status: done. `afbd59f`

### US-26 Contrato das rotas /api/seguranca/* conferido
- Descrição: `docs/contrato-api-sistema.md` e `agente/contrato.py` com testes que comparam o agente com os `CHECK` da migration `access_events`. Não cria as rotas (US-10).
- Aceite: eventos do agente cumprem o contrato; enums e colunas batem com o SQL.
- Dependências: US-08.
- Status: done. `b0ab6b3`

### US-27 Limite de taxa e de tamanho das mensagens do Frigate
- Descrição: `agente/entrada.py` com balde de fichas (`FRIGATE_MSG_POR_S`, `FRIGATE_MSG_RAJADA`), tamanho máximo (`FRIGATE_MSG_MAX_BYTES`) e teto da fila em disco (`FILA_MAX`). O excesso é descartado, contado em `/metricas` e avisado no log no máximo uma vez por minuto. Não há webhook do Frigate neste projeto (a entrada é MQTT), então não há autenticação de webhook a fazer.
- Aceite: 19 testes novos; rajada, taxa, relógio que volta, concorrência, fila cheia e valores inválidos cobertos.
- Dependências: US-23.
- Status: done. `91c40f2`

### US-28 Endurecimento: configuração recusada na partida, token nas métricas, segredos mascarados
- Descrição: `agente/configuracao.py` (também como `python -m agente.configuracao .env`) recusa segredo de exemplo, token curto, `SISTEMA_URL` em http fora da máquina e métricas expostas sem token; `METRICAS_TOKEN` (Bearer, comparação em tempo constante) e só GET em `/metricas`; `Mascarador` troca tokens, senhas e `Bearer xxx` por `***` em mensagem, campos extras e traceback.
- Aceite: 32 testes novos; o `agente.exemplo.env` não passa na conferência (tem de ser preenchido).
- Dependências: US-22, US-23.
- Status: done. `31dbd3a`

### US-29 Observabilidade: saúde real e métricas de MQTT, fila e envio
- Descrição: `/saude` devolve 503 com o motivo (MQTT fora por mais de 2 min ou sincronização atrasada); métricas `mqtt_conectado`, `mqtt_desconexoes_total`, `fila_mais_antiga_s`, `envio_duracao_segundos_soma` e `_contagem`; queda do MQTT vai para o log.
- Aceite: 10 testes novos; 226 de 226 testes do agente passam.
- Dependências: US-23.
- Status: done. `17ccc22`

