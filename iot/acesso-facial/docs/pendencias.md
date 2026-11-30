# Pendências: acesso facial (rev. A)

## Precisam de você (decisão ou instalação)

1. **Confirmar a API de rostos do Frigate na versão instalada.** O agente não tem caminho embutido: o adaptador `FrigateRostosAConfirmar` (`agente/agente/gravador.py`) lê as três rotas (listar, adicionar, remover) de variáveis de ambiente, e o formato de envio da foto (multipart, campo `file`) é uma suposição. Sem isso, a biblioteca de rostos não é alimentada. Se a versão instalada não tiver reconhecimento facial, a alternativa prevista nos requisitos é um serviço à parte (InsightFace); basta escrever outro adaptador que cumpra `GravadorRostos`.
2. **Confirmar o que o Frigate publica no MQTT ao reconhecer um rosto.** O agente assume o tópico `frigate/events` com `sub_label` (texto, ou nome e confiança). O nome do campo da confiança (`sub_label_score`) também é suposição. Só `agente/agente/frigate_mqtt.py` muda se for diferente.
3. **Contrato das três rotas do sistema.** O PRD não estava no repositório; só os nomes das rotas foram dados. O formato abaixo é o que o agente espera e o que a rota `POST` deve aceitar. Se o sistema for escrito de outro jeito, ajustar `sistema.py`, `modelos.py` (`Pessoa.de_json`) e `evento.py`.
   - `GET /api/seguranca/pessoas.json` com `Authorization: Bearer <SECURITY_AGENT_TOKEN>`: lista (ou `{"pessoas": [...]}`) com `id`, `tipo` (`residente` ou `visitante`), `nome`, `ativo`, `bloqueado`, `foto_hash` (muda quando a foto muda; vazio = sem foto) e, para visitante, `dias_agendados` (`YYYY-MM-DD`).
   - `GET /api/seguranca/fotos/:id` devolve a imagem (o `:id` é o `id` da pessoa). Residente e visitante podem ter ids iguais? Se puderem, a rota precisa do tipo (hoje o agente passa só o id).
   - `POST /api/seguranca/eventos` com cabeçalho `Idempotency-Key` e corpo com `id`, `pessoa_tipo`, `pessoa_id`, `sentido`, `ocorrido_em`, `camera`, `cameras`, `confianca`, `confirmado`, `classificacao`, `alerta`, `observacao`. Responder 2xx ou 409 para duplicado (ambos contam como entregue); 400/404/413/422 o agente trata como definitivo e guarda em `fila/rejeitados/`; qualquer outro erro é tentado de novo.
4. **Ex-residente e RF-54.** O requisito diz que o rosto de quem sai é apagado da biblioteca, e também que ex-residente ou bloqueado gera alerta. As duas coisas não cabem juntas: sem o rosto, a pessoa vira "não identificado" (que também alerta, mas sem dizer quem é). O agente segue a lista do sistema (quem não está nela é apagado). Para alertar com nome, o sistema precisa manter o ex-residente na lista, com `bloqueado: true`, por um prazo que você define.
5. **Prazos de guarda (LGPD):** gravações e imagens de não identificados. O exemplo usa 7 dias, só como ponto de partida. A parte jurídica é sua.
6. **Câmeras e rede:** modelo das câmeras (define o caminho RTSP e a resolução do stream de detecção), IPs, senha, modelo do switch PoE+ e comprimento do corredor, como já listado em `requisitos.md`.
7. **Rede Docker e broker:** o `docker-compose.yml` espera uma rede externa `moronavila_iot` onde esteja o Mosquitto, com usuário e senha para o Frigate e para o agente. O Mosquitto de `iot/infra/mosquitto` ainda está em modo anônimo de desenvolvimento.
8. **Aplicar a migração** `supabase/migrations/20261201_iot_acesso-facial.sql` depois de revisar. Ajustar o `search_path` conforme o diagnóstico da fase 1. Não foi aplicada nem testada em um Postgres (não há cliente instalado).
9. **Tabela de visitantes:** não existe no schema atual (`schemaatual.sql`). A migração cria `visitor_id` sem chave estrangeira e só liga a chave se `visitors` existir na hora de rodar.

## Escolhas que fiz sem poder perguntar

- **Ordem invertida não confirma.** C4 antes de C2 (ou C1 antes de C3) dentro dos 60 s não vira passagem confirmada; cada câmera vira uma passagem "provável". Motivo: a ordem é o que define o sentido.
- **Pessoa vista sem rosto reconhecido** vira evento "não identificado" ao fim do objeto no Frigate, um por câmera (não são agrupados, então o mesmo desconhecido pode gerar até dois eventos). Agrupar exigiria adivinhar quem é quem.
- **Prováveis** são enviados quando a janela de 60 s vence sem a segunda câmera. Passagens confirmadas saem na hora.
- **Repetições:** depois de emitir uma passagem de uma pessoa num sentido, detecções dela nesse sentido nos 60 s seguintes são ignoradas (o Frigate manda várias atualizações por objeto).
- **Dia do visitante** conta pelo horário de Brasília do primeiro instante em que foi visto. Quem chega às 23h50 e é confirmado à 0h05 continua no dia anterior.
- **Nome do rosto na biblioteca:** `residente_<id>` ou `visitante_<id>`. O agente só apaga nomes nesse padrão, para não mexer em rostos cadastrados à mão.
- **Id do evento:** UUID derivado da pessoa, sentido, câmera e instante. Reenviar o mesmo evento usa o mesmo id.
- **Sem dependências no agente além do `paho-mqtt`.** HTTP com a biblioteca padrão.
- A foto não é guardada no agente, e `imagem_path` da tabela fica vazio: enviar a imagem do alerta de não identificado é trabalho da próxima revisão (precisa de rota de upload e do prazo de guarda).

## Não testado

- Nada rodou contra um Frigate, um Mosquitto ou o sistema real. Só as regras, a fila, a sincronização (com gravador em pastas) e a leitura de mensagens do Frigate foram testadas com dados simulados (28 testes).
- O `docker build` e o `docker compose` não foram executados (não usei Docker). Os dois YAML foram lidos por um parser e o código importa sem erro.
- A migração SQL não foi executada.
- Detecção em condições reais (contraluz, boné, noite) e a janela de 60 s com o ritmo real de caminhada só se avaliam no local.

## Candidatos para depois

- Rota de upload da imagem de não identificado e política de guarda.
- Agrupar não identificados entre câmeras.
- Tela de "quem está em casa agora" a partir do último sentido de cada pessoa (nota: eventos "prováveis" podem pedir uma regra de desempate).
