# Guia de revisão — MoronaVila (01/12/2026, noite)

Amanhã você vai revisar o que foi produzido nesta rodada. Comece por este arquivo. Tudo está em branches próprias, nada entrou na `main` ainda.

## Ordem sugerida de leitura (90–120 min)

1. **Sistema principal.** Branch `docs/sistema-prd-backlog` (este worktree).
   - [docs/ANALISE-SISTEMA.md](ANALISE-SISTEMA.md): o estado real do código vs o que o PRD antigo previa.
   - [docs/PRD.md](PRD.md): o PRD novo, unificado.
   - [docs/BACKLOG.md](BACKLOG.md): 85 stories em 10 sprints (S-0 a S-9). 13 `done`, 64 `todo`, 8 `blocked` (as 8 bloqueadas são as decisões que só você pode tomar).
   - [docs/PRD-geral.md](PRD-geral.md): índice que amarra o sistema aos subprojetos IoT.

2. **5 subprojetos IoT.** Cada um na sua branch, com PRD e BACKLOG próprios, fora deste worktree:

| Projeto | Branch | Worktree (abrir aqui) | Stories |
|---|---|---|---|
| energia | `iot/energia-rev-a` | `.claude/worktrees/agent-ad556a532200692f4` | 25 |
| agua-consumo | `iot/agua-consumo-rev-a` | `.claude/worktrees/agent-ac89637817e47c532` | 25 |
| caixas-nivel | `iot/caixas-nivel-rev-a` | `.claude/worktrees/agent-a626cd3543ece3e4d` | 26 |
| nobreak-ap | `iot/nobreak-ap-rev-a` | `.claude/worktrees/agent-a2b9843d04db6f181` | 27 |
| acesso-facial | `iot/acesso-facial-rev-a` | `.claude/worktrees/agent-a2cad1b7a9d870ac0` | 18 |

   Em cada worktree, abrir `iot/<projeto>/docs/PRD.md`, `BACKLOG.md`, `pendencias.md` e `relatorio-rev-a.md`.

## O que precisa da sua decisão antes de avançar

Os pontos abaixo bloqueiam entregas tanto do sistema quanto dos subprojetos. Decidir estes agora destrava o maior número de stories:

1. **Schema do banco** (`public` ou `custom_moronavila`). As políticas de segurança da fase 1 só valem num deles; o servidor ainda escreve em `custom_moronavila`. Bloqueia S-1 a S-7 do sistema.
2. **Regulamento único.** Site, arquivo do repo e PRD antigo divergem (11, 12 e 15 regras). Sem um texto único, S-7 não roda.
3. **Chave PIX pessoal → Asaas.** A mudança já foi decidida, mas o código e o site ainda citam a chave pessoal. Bloqueia S-1.
4. **Freerouting barrado.** Nas placas de água e mini nobreak, o controle de permissões do Claude Code barrou o traçado das trilhas. A liberação é uma linha na configuração de permissões do Claude Code, OU rodar o comando listado em `pendencias.md` de cada projeto.
5. **Decisões conflitantes de calendário de cobrança.** O usuário pediu vencimento no dia 30 do mês da leitura; o PRD gera fatura no dia 1 com vencimento no 5º dia útil; o fechamento da medição passou para o último dia do mês. A proposta na rev. A é "tudo na fatura do dia 1", mas falta sua confirmação definitiva.

## Os 3 achados mais graves da análise do sistema principal

1. **A cobrança não fecha o ciclo e não tem base no banco.** A rota `/api/payments/pix` manda o UUID interno como `customer` do Asaas (deveria ser `cus_...`), não há migração para as colunas de PIX de `payments`, o webhook não guarda id de evento (não é idempotente) e pagamento não liga a internet.
2. **A fase 1 de segurança talvez não esteja protegendo nada.** O RLS novo vale só para o schema `public`; o servidor escreve em `custom_moronavila`, que ainda tem políticas `USING (true)` abertas.
3. **O regulamento não tem fonte única.** Texto do site, do arquivo do repo e do PRD divergem; a tabela `rules` está sem seed, então `/api/rules/current` retorna 404.

Detalhes nas [8 pendências numeradas do PRD.md](PRD.md#pendências) e em [ANALISE-SISTEMA.md](ANALISE-SISTEMA.md).

## O que pode ser mergeado na `main` sem decisão de negócio

- **Documentação.** Esta branch (`docs/sistema-prd-backlog`) é 100% docs, segura para merge.
- **Subprojetos IoT.** Cada branch é documentação + código/hardware em rascunho, não afeta o sistema principal. Dá para mergear todas e deixar as pendências para resolver em cima da `main`.

## O que ainda NÃO pode ir para a `main`

- **Placas de água e mini nobreak** sem as trilhas. Mesmo mergeadas, não fabricar até rodar o Freerouting.
- **Qualquer migração SQL** (`supabase/migrations/20261201_iot_*.sql`). Elas foram escritas, nunca aplicadas.

## Contagem geral das stories (soma dos 5 subprojetos + sistema)

| Área | Stories |
|---|---|
| Sistema principal | 85 (13 done, 64 todo, 8 blocked) |
| energia | 25 |
| agua-consumo | 25 |
| caixas-nivel | 26 |
| nobreak-ap | 27 |
| acesso-facial | 18 |
| **Total** | **206** |
