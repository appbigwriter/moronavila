# PRD geral: MoronaVila

01/12/2026. Índice dos documentos de requisitos. Cada um responde por uma parte; nenhum repete o outro.

A MoronaVila é uma casa com 12 quartos individuais para profissionais, com um residente principal por unidade. O sistema decide quem mora, quem pagou, quem entra e quem usa a rede. A rede, os dispositivos e a casa física têm projetos próprios.

## Onde está cada coisa

| Parte | Documento | Quando ler |
|---|---|---|
| Sistema principal (app, servidor, banco, cobrança, visitantes, regulamento) | `docs/PRD.md` | Mexer em `src/`, `mac-server.ts` ou `supabase/` |
| Backlog do sistema principal | `docs/BACKLOG.md` | Escolher a próxima tarefa |
| Estado atual do código e inconsistências | `docs/ANALISE-SISTEMA.md` | Antes de qualquer migração |
| Rede e sistema integrados (consolidação) | `iot/CONSOLIDACAO-REDE-SISTEMA.md` | Decidir como dispositivos, rede e sistema se falam |
| Medição de energia e água por unidade | `iot/_comum/medicao-por-unidade.md` | Fechamento de consumo e itens da fatura |
| Projeto da rede (fibra + Starlink, OpenWrt) | Claude Doc: https://claude.ai/artifact/1WmzFEMQBDGRLVt3JcvVsg | VLANs, roteador, regulamento proposto |
| PRD do sistema integrado à rede (origem do PRD do sistema principal) | Claude Doc: https://claude.ai/artifact/9Pp2seDR39VHpSkzbnvsEU | Histórico; onde divergir, vale `docs/PRD.md` |

## Subprojetos de `iot/`

Os requisitos de cada um estão em `docs/requisitos.md`. Cada um também tem `docs/PRD.md` e `docs/BACKLOG.md` próprios, criados em 01/12/2026 nas branches `iot/<projeto>-rev-a`. Para ler, faça checkout da branch ou abra o worktree correspondente (ver [GUIA-REVISAO.md](GUIA-REVISAO.md)).

| Projeto | Requisitos |
|---|---|
| Energia por unidade | `iot/energia/docs/PRD.md` + `BACKLOG.md` (branch `iot/energia-rev-a`) |
| Água por unidade | `iot/agua-consumo/docs/PRD.md` + `BACKLOG.md` (branch `iot/agua-consumo-rev-a`) |
| Caixas e bombas | `iot/caixas-nivel/docs/PRD.md` + `BACKLOG.md` (branch `iot/caixas-nivel-rev-a`) |
| No-break dos APs | `iot/nobreak-ap/docs/PRD.md` + `BACKLOG.md` (branch `iot/nobreak-ap-rev-a`) |
| Acesso facial (câmeras no corredor) | `iot/acesso-facial/docs/PRD.md` + `BACKLOG.md` (branch `iot/acesso-facial-rev-a`) |
| Irrigação | `iot/irrigacao/docs/requisitos.md` (adiado: jardim em reforma) |

Os projetos de `iot/` têm branches de revisão próprias (`iot/*-rev-a`); esses links valem para o conteúdo que está na `main`.

## Regras que valem para todos

- Quem paga e responde pela unidade é o residente principal (`residents.unit_role`). A unidade é um registro de `rooms`.
- Consumo e multa entram como itens (`invoice_items`) da fatura mensal da unidade, no Asaas, em nome do principal.
- Dispositivos IoT ficam na VLAN 40, sem internet; só o servidor local de segurança sai, e só para o sistema.
- Quando dois documentos divergem, vale o mais recente e o que está no código; a divergência é registrada em `docs/ANALISE-SISTEMA.md`.
