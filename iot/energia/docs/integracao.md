# Integração do medidor de energia com o sistema (rev. A)

O contrato MQTT abaixo vale para as duas soluções. Com os disjuntores Aitek Alpha-705 (caminho principal), quem publica é o serviço `../integracao-tuya/`, no servidor local; com a placa própria (`../alternativa-placa-propria/`), é o firmware da placa.

Banco: `supabase/migrations/20261201_iot_energia.sql` (escrita, **não aplicada**). Regras de cobrança: [../../_comum/medicao-por-unidade.md](../../_comum/medicao-por-unidade.md).

## Contrato MQTT (broker local, VLAN 40, porta 1883, usuário e senha por placa)

| Tópico | Direção | Conteúdo |
|---|---|---|
| `moronavila/energia/<id>/telemetria` | placa → broker | JSON abaixo, a cada 5 min, ao ligar e ao reconectar |
| `moronavila/energia/<id>/estado` | placa → broker | `online` / `offline` (retain; `offline` é o testamento) |
| `moronavila/energia/<id>/cmd` | agente → placa | `{"cmd":"reiniciar"}` ou `{"cmd":"publicar"}` |

`<id>` são os 6 dígitos hexadecimais finais do MAC (o mesmo critério da `MoronaIoT`); vai para `iot_devices.codigo`.

```json
{"canais":[{"canal":1,"acumulado":1234.567,"v":127.4,"a":3.420,"w":432.0,"fp":0.98},
           {"canal":2,"acumulado":88.120}],
 "ts":"2026-11-30T21:05:00-03:00"}
```

- `acumulado`: kWh desde a instalação daquele canal, com 3 casas. Nunca diminui na mesma placa (o serviço Tuya e a placa tratam reset e troca de aparelho; ver `../integracao-tuya/leitor_tuya/acumulado.py`).
- `v`, `a`, `w`, `fp`: só na mensagem mais recente e só para canais lidos com sucesso.
- `ts`: `null` se a placa ainda não tem hora (NTP sem resposta). Nesse caso o agente usa a hora de chegada.
- `"reenvio": true` (só a placa própria): mensagem que ficou na fila (até 7 dias) e está sendo enviada depois. O serviço Tuya também guarda 7 dias em disco, sem esse campo.

## Agente local (esboço do serviço de ingestão)

Roda no servidor local de segurança, junto do broker (ver `CONSOLIDACAO-REDE-SISTEMA.md`, seção 2).

1. Assina `moronavila/energia/+/telemetria` e `moronavila/energia/+/estado` com sessão persistente e QoS 1; guarda em fila própria em disco enquanto a VPS estiver fora.
2. Para cada mensagem de telemetria, monta um item por canal e envia em lote para `POST /api/iot/leituras` (cabeçalho com `IOT_AGENT_TOKEN`):
   `{"servico":"energia","codigo":"A1B2C3","leituras":[{"canal":1,"lido_em":"...","valor":1234.567,"extra":{"v":127.4,...}}]}`
3. Na VPS, a rota (com a chave de serviço do Supabase):
   - acha `iot_devices` por `codigo` (desconhecida: registra como pendente para o administrador e não grava leitura);
   - atualiza `ultimo_contato` e `firmware`;
   - para cada canal, acha o ponto ativo (`iot_meter_points` com `ativo_ate is null`) e faz
     `insert into iot_readings (point_id, lido_em, valor_acumulado, extra) ... on conflict (point_id, lido_em) do nothing`
     (o reenvio da fila não duplica).
4. Placa sem `estado = online` e sem leitura há mais de 1 hora: alerta ao administrador (regra de `medicao-por-unidade.md`).
5. Comandos: o agente consulta `GET /api/iot/comandos` a cada ~30 s e publica no tópico `cmd` da placa.

## Fechamento do mês

- `select mv_fechar_mes();` no dia 1 às 00:15 (Brasília), com a chave de serviço ou por um administrador. Fecha o mês anterior: um registro por ponto em `utility_closings` e o rateio das áreas compartilhadas em `utility_shared_allocations`. Pode rodar de novo; só não mexe no que já estiver `faturado`.
- Leitura no fim do mês: interpolada entre a última leitura antes e a primeira depois da meia-noite. Fica **estimada** quando a placa ficou mais de 15 min sem enviar em volta da meia-noite.
- Total que diminui (placa trocada): o valor novo é tratado como novo ponto de partida; nunca há consumo negativo.
- `utility_invoice_preview` mostra, por unidade, o que vai para a fatura (energia, água, rateio, limpeza por pessoa) para o administrador revisar. A criação dos `invoice_items` fica para a fase 2 do PRD.

## Testes feitos na migração

Num Postgres 16 descartável (container Docker local, sem relação com o Supabase do sistema), com um esboço mínimo das tabelas e funções da fase 1:
- a migração roda duas vezes seguidas sem erro (idempotente), com e sem `invoice_items`;
- cenário de novembro/2026: quarto com leitura interpolada nas duas pontas (150,030 kWh, não estimado); quarto com troca de placa no meio do mês (60 kWh, sem consumo negativo); áreas compartilhadas sem leitura depois da meia-noite (300 kWh, estimado); rateio 200/100 kWh entre um quarto ocupado o mês todo e outro ocupado a partir do dia 16;
- `CHECK` de `invoice_items.tipo` refeito com os valores antigos mais `energia`, `agua`, `rateio_areas` e `limpeza`.
