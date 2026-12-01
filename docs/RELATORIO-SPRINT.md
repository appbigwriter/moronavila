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

## Rodada 2 (01/12/2026, retomada)

Nada foi enviado e nenhuma migração foi aplicada. `tsc --noEmit`, `vite build` e `mac-server.ts` (compilado pelo `tsc`) passam. As rotas novas não foram chamadas contra banco, Asaas ou roteador. Cada commit cobre um bloco de stories ligadas, não uma story só, porque as rotas dividem o mesmo arquivo e a mesma migração.

| Commit | Stories | Resumo |
|---|---|---|
| `02c94dd` | US-015, US-016, US-020, US-081 (US-021 em parte) | Aprovação do principal cria o cliente no Asaas; `/api/payments/pix` cobra o `cus_...` do principal; webhook com segredo em tempo constante e idempotência por `event_id`; fatura paga reativa a internet; proxy do Vite no lugar de `localhost:4000`. Migração `20261202_03`. |
| `08329f2` | US-034, US-037, US-038, US-039, US-041, US-042 | Autocadastro de MAC por link HMAC (`NETWORK_PORTAL_KEY`, 10 min), limite de 3 aparelhos no banco, chave `autocadastro_rede`, telemetria e alerta por e-mail. Migração `20261202_04`. |
| `4cf7f22` | US-030, US-031, US-032 | Convite do segundo morador, aviso de saída com 30 dias, rotina de saídas e troca de principal. Migração `20261202_05`. |
| `9939010` | US-044, US-045, US-048 (estrutura de US-046) | `visitors` e `visits`, 2 visitantes por unidade, 1 por dia, 2 dias por semana; lista de visitantes do dia nas listas de rede. Migração `20261202_06`. |
| `8ed97d4` | US-050 (servidor), US-051, US-052, US-055 | Foto em bucket privado, revisão do admin, rotas do agente com `SECURITY_AGENT_TOKEN`, foto apagada na saída. Migração `20261202_07`. |
| `43d94bb` | US-054, US-056, US-058, US-059, US-062 | `access_events`, `presence_events`, `security_areas`, `incidents`, `incident_evidence`, rotas do agente, URL assinada com auditoria. Migração `20261202_08`. |
| `143513c` | US-071 (parte), US-073, US-074 | Medidores, leituras, tarifas e fechamento mensal manual imutável. Migração `20261202_09`. |

### Decisões a confirmar

1. **US-046 segue bloqueada.** A estrutura aplica 2 dias por semana (versão do site) porque você pediu esses limites. P-4 ainda não escolheu entre "2 dias" e "2 noites"; a troca é uma linha em `mv_limite_dias_visita_semana()`.
2. **`data_entrada` duplica `entry_date`.** Resolvido na rodada 3: fica `entry_date`, a migração 10 apaga a coluna nova.
3. **Commits por bloco.** Separar por story exigiria quebrar `mac-server.ts` em várias partes.
4. **Fechamento de consumo** só existe como rota manual. Ele estima repetindo o mês anterior quando falta leitura, e pula pontos sem tarifa cadastrada. Nenhuma tarifa ou taxa foi definida.
5. **Variáveis novas no ambiente:** `NETWORK_PORTAL_KEY`, `SECURITY_AGENT_TOKEN`, `NETWORK_ALERT_EMAIL` (opcional), `APP_BASE_URL` (opcional) e `DEV_API_URL` (opcional, só desenvolvimento).
6. **Ordem das migrações:** `20261125_fase1_01`, depois `20261202_01` a `_09` em sequência. A `_06` depende da `_04`; a `_07` e a `_08` dependem da `_06`.

### Pendências

- Sem tela: portal `/rede/cadastrar`, captura da foto, aceite do convite, Minha unidade, painéis de rede, câmeras e consumo.
- Sem rotina agendada: processar saídas, fechamento de consumo à meia-noite e prazo de contestação.
- Fora do repositório de código: o agente local (US-053) e o script do roteador.
- Foto do visitante e rota de aparelho de visitante ainda não existem (US-045, US-047, US-048).
- Faturas (US-017, US-018, US-019), itens de consumo na fatura (US-075) e multa (US-061) não foram tocadas, porque dependem de P-2, P-6, P-10 e de decisões de valor.

## Rodada 3 (01/12/2026)

Nada foi enviado nem integrado, e nenhuma migração foi aplicada. Verificação feita: `tsc --noEmit` sem erros, `vite build` concluído, `npm test` com 28 testes passando e `mac-server.ts` iniciado com variáveis falsas (as rotas novas devolvem 401 sem token, 400 para link de rede inválido e 503 sem configuração; `/api/iot/leituras` com token e lista vazia devolve 201). Não foi feito: chamada ao banco, ao Asaas, ao roteador, à câmera ou ao Frigate, e as telas novas não foram abertas no navegador (só compilam e entram no pacote).

Estado: 64 `done`, 0 `doing`, 13 `todo`, 8 `blocked`. Os 13 `todo` dependem das stories bloqueadas, direta ou indiretamente: US-027, US-035, US-047, US-049, US-061, US-063, US-065, US-067, US-068, US-070, US-077, US-082 e US-083. As 8 bloqueadas (US-022, US-025, US-026, US-046, US-060, US-064, US-069, US-076) não foram tocadas.

### Correção de `data_entrada`

A coluna criada na rodada 2 repetia `residents.entry_date`, que o cadastro, a aprovação, a view `residents_directory` e o trigger `mv_residents_protege` já usavam. Ficou `entry_date`. A migração `20261202_10_corrige_data_entrada.sql` copia o valor de volta se `entry_date` estiver vazia, tira a coluna da função `mv_residents_protege_saida` e apaga `data_entrada`. Nenhum código do front ou do servidor lia a coluna. A migração 05 continua como estava (com um aviso no cabeçalho) e as duas devem ser aplicadas em sequência.

### Commits

| Commit | Stories | Resumo |
|---|---|---|
| `0c835c3` | correção de `data_entrada` | Migração 10. |
| `da1e5da` | US-024, US-085 | `src/lib/regras` com as contas puras e `npm test` (`node:test` via `tsx`). O servidor importa essas regras; o Dockerfile copia a pasta. |
| `2d0c35f` | US-028, US-084 | `rooms.ramal`, tela Unidades e valores com conferência contra o site, e remoção das colunas do softphone (migrações 12 e 16). |
| `3a5ff26` | US-071, US-072, US-073, US-074, US-075, US-078 | Rotas do agente de medição, consumo diário, itens de energia e água na fatura, tela Consumo (migração 15). |
| `1c72f30` | US-014, US-017, US-018, US-019, US-021, US-023 (cálculo de US-033) | Fatura de entrada, mensal e de saída, emissão no Asaas, tela Faturas (migração 11). |
| `fc598ee` | US-029, US-030, US-031, US-032, US-033, US-045, US-048 | Minha unidade, convite até a aprovação, troca de principal com auditoria, foto do visitante e aparelho de visitante. |
| `38a75f1` | US-037, US-039, US-040, US-043 | Portal `/rede/cadastrar`, bloqueio e suspensão pelo painel, telas Internet (migração 13). |
| `ead5eaf` | US-050, US-053, US-054, US-055, US-056, US-057, US-059 | Agente local, comandos de remoção, alerta com imagem, ocorrência a partir de evento e tela Segurança (migração 14). |
| `5d2448c` | US-018, US-032, US-074 (rotinas) | Rotinas diárias agendadas e as telas ligadas ao menu. |
| `4dc0e88` | US-017 | Unidade com entrada em aberto fica suspensa na rede e fora da lista do agente. |

### Decisões que tomei e você deve confirmar

1. **Fatura mensal nasce como rascunho.** O administrador revisa e emite. A emissão automática exige `FATURA_EMISSAO_AUTOMATICA=true`. Foi a forma de honrar a revisão antes da emissão (US-077) sem esperar US-076.
2. **Caução e chaves vêm de `rental_conditions`.** O campo `cleaning_fee_fixed` tem padrão 0 no schema `public` (150 na cópia de `custom_moronavila`), e o simulador do site só cai para 185 quando o campo vem vazio. A fatura de entrada usa o valor da tabela: com 0, não cobra o item de chaves e danos. Confira o valor que está na tabela de produção; o site mostra o mesmo número. A taxa de limpeza por pessoa não entra em nenhuma fatura (P-10).
3. **Só o principal recebe fatura de entrada.** O segundo paga a diferença como item `ajuste` na fatura do mês seguinte, com mínimo de 15 dias. O exemplo de R$ 150 vale com os preços 800 e 1.100.
4. **Acesso liberado só com a entrada paga.** A aprovação continua habilitando o login (o principal precisa dele para pagar). A rede fica suspensa e a biometria fora da lista do agente enquanto houver fatura de entrada em rascunho, emitida ou vencida na unidade.
5. **Foto do convidado depois da aprovação.** O login do candidato fica bloqueado até a aprovação, então a foto do segundo morador vai pela tela Minha unidade, já como morador.
6. **Quinto dia útil sem feriados**, a menos que `FERIADOS` (datas AAAA-MM-DD separadas por vírgula) seja informada.
7. **Limites da foto são ponto de partida** (luz entre 70 e 200, nitidez mínima 40, menor lado de 480 px, rosto com pelo menos 25% da largura). O detector de rosto só existe em parte dos navegadores; sem ele, valem só as checagens de imagem.
8. **Aviso de consumo acima do normal** quando o mês passa em mais de 50% a média dos meses fechados, com pelo menos 2 meses de histórico. É só um alerta, não cobra nada.
9. **A migração 16 apaga dados** (`softphone_extension`, `softphone_enabled`, `softphone_display_name`). A 12 leva o ramal para a unidade quando só há um valor por unidade; o cabeçalho da 16 traz a consulta para conferir o resto antes.
10. **US-085 sem Vitest e sem CI.** `node:test` já está no Node usado e não pede dependência nova. Não há pipeline neste repositório para configurar.
11. **Rotinas ficam desligadas por padrão** (`ROTINAS_AUTOMATICAS`). A de consumo roda logo depois da meia-noite do dia 1, e não à meia-noite do último dia, porque o mês só pode ser fechado depois de terminar.
12. **Dockerfile alterado** para copiar `src/lib/regras`, que o servidor passou a importar.

### Variáveis novas

`IOT_AGENT_TOKEN`, `SECURITY_ALERT_EMAIL` (opcional), `ROTINAS_AUTOMATICAS`, `FATURA_EMISSAO_AUTOMATICA`, `FERIADOS` (opcional). O agente local usa `SISTEMA_URL`, `SECURITY_AGENT_TOKEN`, `PASTA_ROSTOS`, `PASTA_DADOS` e `PORTA_LOCAL`; veja `agente-local/LEIA-ME.md`.

### Ordem das migrações

`20261125_fase1_01`, depois `20261202_01` a `_16` em sequência. A `_10` corrige a `_05`. A `_11` depende da `_02` e da `_03`. A `_12` precisa vir antes da `_16`. A `_13` depende da `_04` e da `_06`. A `_14` depende da `_08`. A `_15` depende da `_09` e da `_11`.

### Pendências

- Nada foi exercitado contra serviços reais: Asaas (emissão e webhook), roteador (listas, portal, telemetria), câmeras, Frigate e placas de medição.
- O encaixe do agente local com o Frigate (pasta de rostos e entrega dos eventos) depende da versão instalada. Está isolado em três funções de `agente-local/agente.ts`.
- Os limites da captura de foto precisam de calibração com a câmera do celular e o terminal reais.
- Falta o rateio das áreas comuns e a taxa de limpeza por pessoa nas faturas (US-076, P-10).
- Fatura emitida ainda pode ser alterada por quem tem a chave de serviço; travar a edição é parte de US-077.
- `payments` e a tela Financeiro continuam para as cobranças manuais antigas.
- O formulário de digitar MAC saiu da tela do morador; o único caminho agora é o portal. Teste o portal com o roteador antes de aplicar em produção.
