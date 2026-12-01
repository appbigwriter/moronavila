# Relatório da rodada autônoma

Data: 01/12/2026. Branch: `sistema/stories-autonomas`, aberta a partir da `main`. Nada foi enviado nem integrado, e nenhuma migração foi aplicada.

Verificação: `tsc --noEmit` do front sem erros, `vite build` concluído, `mac-server.ts` compila e as rotas novas foram chamadas num servidor local (401 sem token, 503 sem configuração, 500 sem lista quando o banco não responde, 200 com `# fim` quando há dados). Nada foi testado contra o banco real, o Asaas ou o roteador.

## O que foi feito

| Story | Commit | Resumo |
|---|---|---|
| US-079 Remover o softphone | `e9b8897` | Módulo `src/modules/softphone`, as 8 rotas `/api/softphone/*`, o script de diagnóstico, a dependência `sip.js` e o chunk do Vite saíram. Os painéis de prontidão de `InternetView`, `DashboardView`, `ResidentsView` e `ProfileModal` também. |
| US-080 Tirar a chave PIX pessoal | `5588612` | Chave e favorecido saíram do painel do morador, da regra 4, do passo 1 do cadastro, da landing, das traduções e do prompt do chat. `src/lib/asaas.ts` (sem uso) foi apagado. |
| US-066 Tela de aceite lê o banco | `bd4ceb0` | Migração `20261202_01_regulamento_itens.sql`: coluna `rules.items` em três idiomas. `/api/rules/current` devolve os itens e a tela os usa, com o texto fixo de reserva. Rótulos de senha agora dizem 8 caracteres. |
| US-014 e US-015 (parte técnica) | `c509bbd` | Migração `20261202_02_cobranca_base.sql`: `residents.asaas_customer_id`, `invoices` e `invoice_items` com RLS. Rota `POST /api/asaas/customers/sync`. |
| US-036 Listas para o roteador | `4e692f7` | `GET /api/network/{liberados,suspensos,bloqueados,visitantes}.txt` com `NETWORK_SYNC_TOKEN` e `# fim` no final. |

O `docs/BACKLOG.md` desta branch traz o status atualizado e foi commitado junto com este relatório.

## O que já estava pronto antes (nada a fazer)

- A rota `/mac`, a exportação de aparelhos em CSV e a verificação de acentos já constavam no commit `486c913`. Procurei de novo por `Ã`, `â€` e `�` em `src/`, `mac-server.ts` e nos HTML: nenhum resultado.
- As tabelas `rules` e `rule_acceptances` e as rotas `/api/rules/current|status|accept` já existiam na migração da fase 1. Por isso a migração nova só acrescenta `items`, em vez de recriar as tabelas.
- A senha mínima de 8 já era exigida no servidor, no cadastro e no perfil. Só os rótulos e um campo de login estavam errados; o campo de login (`minLength={8}`) bloqueava o envio de quem tem senha antiga mais curta, e agora só vale no cadastro.

## Decisões que tomei e você deve confirmar

1. **Itens extras na fatura.** Você pediu `energia`, `agua`, `rateio_areas` e `limpeza`. Acrescentei `aluguel`, `caucao`, `ajuste` e `multa`, porque o backlog os cita nas stories seguintes. São só rótulos e podem ser tirados da restrição de `invoice_items.tipo`.
2. **Cliente do Asaas só para o principal.** A rota recusa quem não tem `unit_role = 'principal'`. Ela cria o cliente com `notificationDisabled`, para o Asaas não escrever ao morador, e procura antes pela `externalReference` para não duplicar.
3. **Estado de rede provisório.** `estadoDeRede` usa só `status` do aparelho, `habilitado` e `internet_active`. Sem carência e sem motivo de bloqueio, até P-2 e P-9. Se o mesmo MAC cair em dois estados, vale o mais restritivo. O MAC gravado no cadastro do morador entra como aparelho ativo enquanto `devices` não o tiver.
4. **Lista de visitantes vazia.** Não há tabela de visitas, então a rota devolve uma lista vazia válida (com `# fim`). Isso significa que nenhum visitante é liberado. Se o roteador tratar lista vazia como "liberar todos", ajuste o script antes de ligar.
5. **Ambiente do Asaas.** `ASAAS_API_URL` agora é configurável (padrão sandbox) e a chave aceita `ASAAS_API_KEY`, com `VITE_ASAAS_API_KEY` como reserva.

## Pendências novas

- **Rota `/api/payments/pix` continua errada** (US-016): usa o id do morador como `customer` do Asaas. Agora que existe `asaas_customer_id`, a correção é direta, mas mexe em cobrança e ficou fora do que você liberou.
- **Aprovação não cria o cliente sozinha.** A rota existe, mas ninguém a chama. Falta decidir se a aprovação do principal a aciona.
- **`webhook_events` e as colunas de PIX em `payments`** não entraram na migração de faturas (US-014), por dependerem do schema escolhido (P-1).
- **`localhost:4000` em `localApi.ts`** ficou, porque o `PixPaymentModal` ainda depende dele no desenvolvimento (US-081).
- **Formulário de digitar MAC** ficou. É o único jeito de o morador cadastrar aparelho hoje; sai com o autocadastro (US-037/US-043).
- **Colunas `softphone_*`** continuam no banco e em `database.ts`/`types.ts`. O ramal segue como dado de perfil. A migração que as remove é a US-084.
- **Textos antigos do regulamento** (`docs/softphone*.md`, `PRD_softphone.md`, `html_softphone.html`) continuam na pasta `docs/`. Não apaguei documentação.
- **`NETWORK_SYNC_TOKEN` e `ASAAS_API_KEY`** precisam ser criadas no ambiente de produção.
- **Ordem de aplicação das migrações:** `20261125_fase1_01`, depois `20261202_01` e `20261202_02`. As duas novas dependem das funções e tabelas da primeira.

## Stories que ficaram para outra rodada

Ficam bloqueadas por decisão (P-1 a P-10): US-022, US-025, US-026, US-046, US-060, US-064, US-069, US-076. Dependem de algo que ainda não existe: as demais de S-1 a S-8. De S-9 sobram US-082, US-083, US-084 e US-085, que dependem de US-025 e US-028, ou de configurar o runner de testes.
