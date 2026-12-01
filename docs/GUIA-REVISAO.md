# Guia de revisão — MoronaVila (02/12/2026, manhã)

Enquanto você dormiu, a execução autônoma avançou **muito**. Comece por este arquivo e siga a ordem.

## Resumo em 1 minuto

| Branch | Commits | Stories concluídas | Status |
|---|---|---|---|
| `sistema/stories-autonomas` | 25 | **64 de 85 (75%)** | esgotou; resto depende de decisões suas |
| `iot/energia-rev-a` | 22 | ~17 de 25 | esgotou; resto depende de bancada/sistema |
| `iot/agua-consumo-rev-a` | 20 | ~15 de 25 | esgotou; resto depende de bancada/sistema |
| `iot/caixas-nivel-rev-a` | 27 | **22 de 37** | ainda há stories executáveis |
| `iot/nobreak-ap-rev-a` | 31 | **25 de 39** | ainda há stories executáveis |
| `iot/acesso-facial-rev-a` | 20 | **16 de 28** | ainda há stories executáveis |
| `docs/sistema-prd-backlog` | 3 | — | só docs; seguro para merge |

**Totais:** cerca de 160 stories entregues de ~240. Nenhum push. Nenhuma migração aplicada. Nada juntado na `main`.

Mais de 500 testes automatizados passando (226 no acesso facial, 85 no caixas, 65 no nobreak, 28 no sistema, etc.).

## Ordem sugerida de leitura (90 min)

1. **Este arquivo** (5 min) + próximas seções.
2. **Sistema principal** (30 min):
   - `.claude/worktrees/agent-a98c1d7209373bb1a/docs/RELATORIO-SPRINT.md` — o que foi feito nos 3 batches.
   - `.claude/worktrees/agent-a98c1d7209373bb1a/docs/BACKLOG.md` — stories com SHA.
   - `git log --oneline main..sistema/stories-autonomas` para ver os 25 commits.
3. **5 subprojetos IoT** (10 min cada):
   - energia: `.claude/worktrees/agent-ad556a532200692f4/`
   - agua-consumo: `.claude/worktrees/agent-ac89637817e47c532/`
   - caixas-nivel: `.claude/worktrees/agent-a626cd3543ece3e4d/`
   - nobreak-ap: `.claude/worktrees/agent-a2b9843d04db6f181/`
   - acesso-facial: `.claude/worktrees/agent-a2cad1b7a9d870ac0/`

Em cada: abrir `docs/BACKLOG.md`, `docs/relatorio-rev-a.md` e `docs/pendencias.md`.

## Alertas que valem sua atenção

1. **Caixas-nivel: a lógica das bombas mudou.** Os testes acharam dois defeitos na rev. A anterior e já foram corrigidos:
   - B3 em reserva não parava sozinha depois que B1 era consertada (prendia B1 pelo intertravamento).
   - `nivelDeTensao` aceitava NaN como leitura válida.
   
   Como mexeu em lógica de segurança, vale rodar a revisão independente (US-26 no backlog deles) antes de fabricar.

2. **Lib comum `MoronaIoT`: buffer MQTT foi para 2 KB.** O nobreak precisou. As outras placas continuam compatíveis (testado), mas o commit da lib está na branch do nobreak e só aparece nas outras depois do merge.

3. **Suspeita de troca de conteúdo entre branches.** O agente notou que o worktree de energia não tem a pasta `iot/energia/firmware`, e o de água tem as duas. Vale conferir antes de merge.

4. **Coluna `data_entrada` foi corrigida.** O batch 2 do sistema criou `data_entrada`, que duplicava `entry_date`. Uma migração de correção (20261202_10) foi escrita e apaga a duplicada. Ordem de aplicação está no relatório do sistema.

5. **Variáveis de ambiente novas.** O sistema principal introduziu: `NETWORK_SYNC_TOKEN`, `NETWORK_PORTAL_KEY`, `SECURITY_AGENT_TOKEN`, `IOT_AGENT_TOKEN`, `SECURITY_ALERT_EMAIL`, `ROTINAS_AUTOMATICAS`, `FATURA_EMISSAO_AUTOMATICA`, `FERIADOS`. Antes de rodar em produção, preencher.

## 5 decisões suas que destravam o resto

As 8 stories bloqueadas do sistema principal (US-022, 025, 026, 046, 060, 064, 069, 076) e as bloqueadas dos IoT esperam estas respostas:

1. **Schema do banco** (`public` ou `custom_moronavila`). A fase 1 só protege um dos dois.
2. **Regulamento único.** Site, arquivo do repo e PRD divergem.
3. **Valores do regulamento** (juros/multa de atraso, prazo de contestação, dias de carência, limite de dB do silêncio).
4. **Freerouting barrado.** Água e mini nobreak continuam sem trilhas. Uma linha de `allow` em `~/.claude/settings.json` resolve, ou rodar o comando listado em `pendencias.md` de cada projeto.
5. **Teste em bancada** de um aparelho Aitek Alpha-705 (energia), um hidrômetro com TCRT5000 (água) e uma bomba real (nível). Esses testes destravam cerca de 20 stories no total.

## O que pode ir para a `main` sem decisão

- **`docs/sistema-prd-backlog`** (3 commits de docs): seguro, pode ser merge agora.
- **Subprojetos IoT:** podem ser merge, pois não tocam o sistema principal. Fabricar as placas só depois das trilhas (ou das decisões da bancada).
- **`sistema/stories-autonomas`:** precisa de revisão cuidadosa. 25 commits, várias migrações novas, muito código servidor novo. Vale conferir em staging antes de merge.

## Métricas gerais

- Noite de execução autônoma: cerca de 11 horas.
- Agentes spawnados: 15 (5 execuções originais + 1 consolidação + 1 PRD sistema + 5 fix de segurança + 3 batches).
- Testes totais passando: 500+.
- Linhas de código produzidas: aproximadamente 15-20 mil (estimativa).
- Nenhum push, nenhum merge, nenhum aparelho queimado.
