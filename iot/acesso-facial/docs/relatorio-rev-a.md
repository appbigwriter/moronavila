# Relatório da rev. A: acesso facial

Branch: `iot/acesso-facial-rev-a`. Este projeto não tem placa nem firmware; a rev. A cobre só a integração: o agente local, a configuração do gravador e a migração.

## O que foi feito

**1. Agente local (`agente/`).** Serviço Python em Docker. Faz três coisas:
- Mantém a biblioteca de rostos do gravador igual à lista de pessoas do sistema (baixa a foto de quem entrou ou trocou de foto, apaga quem saiu da lista). A conversa com o gravador passa por uma interface (`GravadorRostos`). O adaptador do Frigate está marcado "a confirmar" e não tem rotas embutidas, porque não pude verificar a API da versão que será instalada.
- Junta as detecções das 4 câmeras (vindas do MQTT do Frigate). Duas câmeras do mesmo sentido, na ordem certa (C2 depois de C4 = entrada; C3 depois de C1 = saída) e em até 60 s, dão passagem confirmada. Uma só dá passagem provável, enviada quando os 60 s passam. Depois classifica: residente ativo, visitante no dia, visitante fora do dia, ex-residente ou bloqueado, não identificado.
- Envia `POST /api/seguranca/eventos` com fila em disco (um arquivo por evento, escrita atômica, sobrevive a reinício e a queda da internet) e id fixo por evento, para o reenvio não duplicar.

**2. Servidor (`servidor/`).** `docker-compose.yml` (Frigate e agente) e uma configuração de exemplo do Frigate para as 4 câmeras, com detecção de pessoa e reconhecimento facial ligados. IPs e senha são variáveis, sem valores reais. Os pontos a conferir na versão instalada estão comentados no arquivo.

**3. Migração** `supabase/migrations/20261201_iot_acesso-facial.sql`: tabela `access_events` com `confianca`, `camera`, `cameras` e `confirmado`, índices, e políticas de acesso (administrador lê tudo, morador lê as próprias passagens) criadas só se as funções da fase 1 existirem. Checa `residents` e `visitors` com `to_regclass`. Não foi aplicada.

## Verificações

| Verificação | Resultado |
|---|---|
| `pytest` (venv dentro de `agente/`, Python 3.14.3) | 110 passaram, 0 falharam (inclui adaptador do Frigate e ponta a ponta contra servidores HTTP falsos) |
| Importar `agente.main` e `paho-mqtt` 2.x | sem erro |
| `docker-compose.yml` e `frigate.config.exemplo.yml` lidos por parser YAML | válidos |
| `docker build` / `docker compose up` | **não executado** |
| Migração SQL num Postgres | **não executada** (sem cliente instalado) |
| Frigate, Mosquitto e sistema reais | **nunca contatados** |

O que os testes cobrem: entrada e saída confirmadas, limite de 60 s (60 confirma, 61 não), um sensor só vira provável, ordem invertida não confirma, sentidos e pessoas diferentes não se misturam, repetição não duplica, cada classificação (incluindo o fuso para o dia do visitante), id estável do evento, fila (falha, reinício, ordem, rejeição), sincronização da biblioteca e leitura das mensagens do Frigate.

Para rodar os testes: dentro de `agente/`, `py -m venv .venv`, `.venv\Scripts\pip install -r requirements-dev.txt`, `.venv\Scripts\python -m pytest`.

## O que não funcionou ou ficou incerto

- Os testes das mensagens do Frigate usam o formato que eu **assumi**, não um exemplo real. Se a versão instalada publicar o reconhecimento de outro jeito, o agente não vê nada até ajustar `frigate_mqtt.py`.
- O PRD não estava no repositório, então o formato das três rotas do sistema é suposição minha (descrito em `pendencias.md`).
- Sem Docker não consegui construir a imagem.
- O brief mandava terminar os commits com "Claude Opus 5.5", e usei essa linha como pedido, embora o modelo que executou seja outro.

## O que precisa de você ou de bancada

Está em [pendencias.md](pendencias.md). Em resumo: confirmar a API de rostos e o MQTT do Frigate, definir o contrato das rotas no sistema, decidir como ex-residente é tratado (RF-54 contra alerta), prazos de guarda, escolher câmeras e switch, revisar e aplicar a migração, e testar no corredor com luz real.

## Continuação (retomada)

Adaptador do Frigate com testes e validação de nomes (US-19), teste de ponta a ponta do agente (US-20) e [guia de instalação](guia-instalacao.md) (US-21). Continua valendo: nada foi testado contra Frigate, MQTT ou sistema reais.

### Segunda retomada

- Agente com logs estruturados em JSON (US-22), métricas básicas com `/metricas` e `/saude` opcionais (US-23) e política de retry configurável com backoff exponencial para o envio e a sincronização (US-24). 159 testes do agente passam (eram 110).
- `servidor/setup.sh` (US-25): confere Docker, cria pastas, copia exemplos sem sobrescrever e valida o compose. Testado com um `docker` falso e uma vez com o Docker real desta máquina (o compose é válido; a rede `moronavila_iot` não existe aqui, e o script avisa).
- Contrato das rotas `/api/seguranca/*` conferido contra a migration (US-26): `agente/agente/contrato.py` e testes que comparam os `CHECK` do SQL com o agente. Achado: `residents.id` é uuid, e os testes de ponta a ponta usavam ids `1` e `2`; o contrato exige uuid em `pessoa_id`. As rotas continuam sem existir no sistema (US-10).
- Continua parado por depender do Frigate instalado, de decisão sua ou de equipamento: US-03, US-04, US-06, US-07 a US-18.

### Terceira retomada

- Agente endurecido (US-27 a US-29): limite de taxa e de tamanho das mensagens do Frigate e teto da fila; configuração conferida na partida (token e senha de exemplo, http fora da máquina, métricas expostas sem token); `METRICAS_TOKEN`; tokens e senhas mascarados nos logs; `/saude` com 503 e motivo; métricas de MQTT, idade da fila e duração dos envios. 226 testes do agente passam (eram 168).
- Pedido de autenticar o webhook do Frigate: o agente não tem webhook, ele assina o MQTT do Frigate. A proteção dessa entrada é o usuário e a senha do Mosquitto (US-07, ainda `todo`) mais o limite de taxa novo.
- A migração das rotas `/api/seguranca/*` no sistema principal continua inexistente e a US-10 segue `todo`, como combinado.
