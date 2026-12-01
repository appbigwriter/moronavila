# PRD: registro de entrada e saída por reconhecimento facial (rev. A)

Status: agente local, configuração de exemplo do Frigate e migration prontos e testados só com dados simulados; nada rodou contra um Frigate, um broker ou o sistema reais (01/12/2026). Este projeto não tem placa nem firmware. Este documento reúne o que já está em [requisitos.md](requisitos.md), [relatorio-rev-a.md](relatorio-rev-a.md) e [pendencias.md](pendencias.md). Quando houver divergência, vale o documento de origem. As pastas `firmware/` e `hardware/` são da versão descartada (placas ESP32-S3 próprias, guardada em `docs/descartado/`) e não são mais usadas.

## 1. Contexto

O acesso à casa é um corredor longo, que passa pelo jardim e pela lateral. A porta abre por tag de cada residente. O sistema MoronaVila precisa saber quem entrou e quem saiu, residente ou visitante, sem controlar a porta. A posição do projeto na rede (VLAN 40, servidor local de segurança, rack com PoE) e no sistema está em `iot/CONSOLIDACAO-REDE-SISTEMA.md` (na `main`) e não é repetida aqui.

## 2. Objetivo

Registrar cada passagem pelo corredor (quem, quando, em que sentido, residente ou visitante), confirmar a identidade com duas câmeras por sentido, e avisar o administrador de visitante fora do dia, ex-residente, bloqueado e pessoa não identificada.

## 3. Escopo e não-escopo

Dentro do escopo:
- 4 câmeras IP PoE externas de 4 MP, 2 por sentido, sem placa própria;
- agente local em Python (Docker) no servidor de segurança: biblioteca de rostos, regra de confirmação, sentido, classificação e envio com fila em disco;
- configuração de exemplo do Frigate e `docker-compose` do servidor;
- migration `access_events`.

Fora do escopo:
- abrir ou travar a porta (o sistema avisa e não impede; a regra "visitante só nos dias agendados" vira alerta e multa);
- envio da imagem de pessoa não identificada e sua política de guarda;
- agrupar a mesma pessoa não identificada entre câmeras;
- telas React ("quem está em casa agora", histórico, alertas);
- decisão jurídica da LGPD;
- placas ESP32-S3 próprias (descartadas).

## 4. Decisões

- Câmeras IP comuns no lugar de placas próprias; reconhecimento no servidor local (Frigate, com InsightFace à parte se a versão instalada não tiver reconhecimento facial).
- 4 câmeras: C2 e C4 viradas para o portão (entrada), C1 e C3 viradas para a casa (saída). Confirmada quando duas câmeras do mesmo sentido reconhecem a mesma pessoa na ordem certa em até 60 s (C2 antes de C4 = entrada; C3 antes de C1 = saída); uma só vira "provável", enviada quando os 60 s passam.
- Ordem invertida não confirma: cada câmera vira uma passagem provável.
- Classificação: residente ativo, visitante no dia, visitante fora do dia, ex-residente ou bloqueado, não identificado. Dia do visitante pelo horário de Brasília do primeiro instante em que foi visto.
- Alimentação por PoE+ do switch do rack, no banco de baterias da rede; nenhuma câmera com fonte no local.
- Nome do rosto na biblioteca: `residente_<id>` ou `visitante_<id>`; o agente só apaga nomes nesse padrão.
- Envio com fila em disco (um arquivo por evento, escrita atômica) e id fixo por evento (UUID derivado de pessoa, sentido, câmera e instante), para o reenvio não duplicar. 2xx ou 409 contam como entregue; 400, 404, 413 e 422 vão para `fila/rejeitados/`.
- Sem dependência no agente além do `paho-mqtt`; HTTP com a biblioteca padrão.
- Iluminação à noite: luz branca com sensor de presença ou câmera "full color", porque o infravermelho piora o reconhecimento.
- Biometria é dado sensível: aviso de câmera no corredor e prazo curto de guarda para não identificados (sugestão: 7 dias).

## 5. Modelo

### 5.1 Hardware
4 câmeras IP PoE externas, 4 MP, H.265, RTSP e ONVIF, IP66, rostos a 2 a 4 m, instaladas a 1,8 a 2,2 m, com DPS RJ45 junto do switch. Cerca de 5 a 7 W cada (até 30 W no total), no switch PoE+ gerenciável do rack (limite de 100 m por cabo). Sem placa, sem KiCad.

### 5.2 Software (agente e servidor)
`agente/` (Python 3.14, Docker): `biblioteca.py` (mantém a biblioteca de rostos igual à lista do sistema), `frigate_mqtt.py` (lê as detecções do MQTT do Frigate), `passagem.py` (confirmação e sentido), `classificacao.py`, `evento.py`, `fila.py`, `sistema.py` (rotas do sistema) e `gravador.py` (interface `GravadorRostos` e adaptador do Frigate marcado "a confirmar"). `servidor/`: `docker-compose.yml` (Frigate e agente), `frigate.config.exemplo.yml` (4 câmeras, detecção de pessoa e reconhecimento facial) e `frigate.env.exemplo`. 28 testes `pytest`.

### 5.3 MQTT e rotas
O agente assina o MQTT do Frigate (hoje assumido o tópico `frigate/events` com `sub_label`). Rotas do sistema, com `SECURITY_AGENT_TOKEN`: `GET /api/seguranca/pessoas.json`, `GET /api/seguranca/fotos/:id` e `POST /api/seguranca/eventos` (cabeçalho `Idempotency-Key`). O formato das três rotas é suposição do agente (o PRD do sistema não estava no repositório); está descrito em `pendencias.md`, item 3. O agente não publica no MQTT.

### 5.4 Migração (banco)
`supabase/migrations/20261201_iot_acesso-facial.sql`: tabela `access_events` com `confianca`, `camera`, `cameras` e `confirmado`, índices e políticas (administrador lê tudo, morador lê as próprias passagens) criadas só se as funções da fase 1 existirem; `residents` e `visitors` verificadas com `to_regclass`; `visitor_id` sem chave estrangeira até a tabela existir. Escrita, não aplicada.

### 5.5 Integrações
Sistema (fotos de residentes `residents.foto_rosto_path`, visitantes e agenda, RF-40, RF-44, RF-50, RF-51, RF-54 do PRD do sistema), broker Mosquitto da VLAN 40, Frigate no servidor local.

## 6. Critérios de aceite

1. Entrada e saída confirmadas por duas câmeras em até 60 s, com sentido correto; uma câmera só gera "provável"; 61 s não confirma.
2. Residente ativo, visitante no dia, visitante fora do dia, ex-residente ou bloqueado e não identificado são classificados e alertam como na tabela de `requisitos.md`.
3. A biblioteca de rostos do gravador acompanha a lista do sistema (entra e sai quem entrou ou saiu da lista, troca de foto atualiza).
4. Evento reenviado não duplica; queda da internet ou reinício do agente não perde evento.
5. Reconhecimento à noite e em contraluz aceitável no corredor real, com a iluminação definida.
6. `pytest` do agente sem falhas (hoje: 28 passam); `docker compose up` sobe Frigate e agente; migration aplicada em banco de teste.
7. Prazo de guarda das imagens e aviso de câmera definidos.

## 7. Dependências

- Servidor local de segurança com Docker, Frigate e Mosquitto na rede `moronavila_iot` (o Mosquitto de `iot/infra/mosquitto` ainda está anônimo, em modo de desenvolvimento).
- Rack com switch PoE+ gerenciável e banco de baterias da rede (projeto da rede).
- Sistema: rotas `/api/seguranca/*`, `SECURITY_AGENT_TOKEN`, fotos de residentes e visitantes, tabela de visitantes (não existe no schema atual) e fase 1 do banco (`mv_is_admin()`).
- Modelo das câmeras e do switch, comprimento do corredor e iluminação (perguntas de `requisitos.md`).
- Decisão do usuário sobre ex-residente e RF-54 e sobre prazos de guarda.

## 8. Pendências abertas

Resumo; o texto completo e a numeração estão em `pendencias.md`.
- API de rostos do Frigate na versão instalada (1) e formato das mensagens MQTT (2).
- Contrato das três rotas do sistema (3).
- Ex-residente contra RF-54: o rosto apagado vira "não identificado" (4).
- Prazos de guarda (5); câmeras, IPs e switch (6); rede Docker e broker com usuário e senha (7).
- Aplicar a migration (8) e criar a tabela de visitantes (9).
- Não testado: Frigate, Mosquitto e sistema reais, `docker build` e `docker compose`, migration em Postgres, detecção real (contraluz, boné, noite) e janela de 60 s com o ritmo real de caminhada.
- Candidatos para depois: upload da imagem de não identificado, agrupamento entre câmeras, tela "quem está em casa".
