# Análise do sistema principal MoronaVila

Data: 01/12/2026. Escopo: tudo fora de `iot/` (React/Vite, `mac-server.ts`, Supabase). Base: branch `docs/sistema-prd-backlog`, cortada de `730c484`.

Fontes lidas: `src/` (App, Layout, `lib/database.ts`, `lib/asaas.ts`, views, componentes), `mac-server.ts`, as migrações de `supabase/migrations/` (em especial `20261001_full_migration_custom_moronavila.sql` e `20261125_fase1_00/01_*.sql`), `docs/regulamento-moronavila.md`, `iot/CONSOLIDACAO-REDE-SISTEMA.md`, `iot/_comum/medicao-por-unidade.md` e o PRD "Sistema MoronaVila integrado à rede" (Claude Doc, 25/11/2026, lido inteiro).

Limites desta leitura:
- Não foi possível ler o texto de `https://moronavila.com/#regras`: a página é uma SPA e a busca devolveu só o cabeçalho. O texto do site foi tomado do próprio código que o serve (`src/views/RulesAcceptanceView.tsx`, 12 regras em pt/en/es). Falta conferir o site publicado contra esse arquivo.
- Não há acesso ao banco de produção. Que a migração de fase 1 esteja aplicada e em qual schema não dá para afirmar a partir do repositório.
- Nenhum teste foi executado. O repositório não tem testes automáticos (`package.json` só tem `lint` = `tsc --noEmit`); `test_406.ts` e `test_anon.ts` na raiz são scripts de diagnóstico.

## 1. Mapa dos módulos reais

### Frontend (`src/`)
| Arquivo | O que faz hoje |
|---|---|
| `App.tsx` | Alterna entre `landing`, `login`, `app` e `regras` por estado (sem router). Abas internas: dashboard, rooms, residents (só admin), payments, maintenance, complaints, internet, notices, calendar, laundry. Carrega o `SoftphoneDock` em lazy |
| `components/` | `Layout` (menu lateral), `Login`, `ProfileModal`, `PixPaymentModal`, `InteractiveMap`, `AmenitiesShowcase`, `LanguageSelector` |
| `lib/database.ts` | Camada de dados do navegador: CRUD direto no Supabase com a chave anônima/login (residents, rooms, furniture, room_media, devices, payments, maintenance, complaints, notices, calendar, laundry, messages), Auth (signIn/signUp/reset), uploads (`room-media`, `resident-documents`) |
| `lib/localApi.ts` | `apiFetch` com `Authorization: Bearer`; aponta para `localhost:4000` em dev |
| `lib/asaas.ts` | `AsaasService` (sandbox) que chamaria o Asaas pelo navegador. **Não é importado em nenhum lugar**: código morto, com a chave lida de `VITE_ASAAS_API_KEY` |
| `lib/roomAvailability.ts`, `lib/supabase.ts` | Previsão de disponibilidade dos quartos; cliente Supabase |
| `views/LandingPage.tsx` | Site público: quartos, preços, simulador de entrada (caução/chaves/danos 185 BRL, regra dos 15 dias, taxa de limpeza por unidade), mapa, agente de chat |
| `views/RulesAcceptanceView.tsx` | Página `#regras` e fluxo de cadastro: 12 regras com aceite individual, declaração, tabela de multas, valores das 4 unidades, cadastro do candidato, upload de documento. Tem um botão "Cadastrar visita autorizada" que grava só em `localStorage` |
| `views/ResidentsView`, `RoomsView`, `PaymentsView`, `InternetView`, `DashboardView` | Admin: aprovar candidatos, quartos/móveis/mídia, cobranças (`payments`), aparelhos por MAC, painel |
| `views/ResidentDashboardView`, `ResidentProfileView` | Morador: painel, perfil. O painel exibe a chave PIX pessoal (`(21) 983245000`) escrita no código |
| `views/Maintenance`, `Complaints`, `Notices`, `Calendar`, `Laundry`, `PropertyDesc` | Chamados (kanban), reclamações, mural, agenda, lavanderia, descrição do imóvel e condições de locação |
| `modules/softphone/` | Softphone SIP/WebRTC (SoftphoneDock, transports) |
| `i18n/` | pt/en/es |

### Servidor (`mac-server.ts`, 1957 linhas, Express)
| Rota | Proteção | Função |
|---|---|---|
| `POST /api/upload-document` | limite por IP | Envio de documento do candidato |
| `POST /api/register-candidate` | limite por IP (5/h) | Cria login no Auth, grava candidato (REST e fallback `pg`), grava aceite do regulamento |
| `POST /api/link-auth-id` | Bearer + e-mail confirmado | Vincula login a cadastro. A migração criou `mv_claim_resident()` para o mesmo fim |
| `POST /api/send-approval-email`, `/api/send-notification-email` | login + admin | E-mails SMTP |
| `POST /api/resend-access-email` | limite por IP | Reenvio de acesso |
| `GET /api/diagnostics` | login + admin | Diagnóstico |
| `GET /health`, `/api/health` | aberta | Saúde |
| `GET /api/softphone/{env,directory,config,inbox,health,rollout}`, `POST /api/softphone/inbox/:id/read`, `POST /api/softphone/door/open` | login | Softphone e abertura de porta por relé/DTMF |
| `GET /api/rules/current` | aberta | Regulamento vigente (tabela `rules`) |
| `GET /api/rules/status`, `POST /api/rules/accept` | login | Situação e registro do aceite |
| `POST /api/payments/pix` | login | Cria cobrança PIX no Asaas **sandbox** para uma linha de `payments` |
| `POST /api/payments/webhook` | segredo no cabeçalho | Marca `payments.status = 'Pago'` |
| `POST /api/chat` | limite por IP | Agente de vendas (OpenAI) |
| `/env.js`, estáticos, `*` | | Configuração do front e SPA |

Não existem rotas de rede, visitantes, biometria, ocorrências nem agente. A rota `/mac` foi removida na fase 1 (comentário em `mac-server.ts:1549`).

### Banco (`supabase/migrations/`)
- `20261001_full_migration_custom_moronavila.sql`: cria o schema `custom_moronavila` com `rooms`, `residents`, `devices`, `furniture`, `room_media`, `payments`, `maintenance_requests`, `complaints`, `notices`, `notice_comments`, `calendar_events`, `calendar_event_residents`, `laundry_schedules`, `property_description`, `rental_conditions`, `resident_messages` e as tabelas de governança `entities`, `entity_relations`, `records`, `files`, `settings`, `audit_logs`, `events`. Todas as políticas são `USING (true)`.
- `20261125_fase1_00_diagnostico.sql`: consultas somente leitura (em que schema `residents` é tabela, MACs repetidos, admins com login, políticas atuais).
- `20261125_fase1_01_seguranca_unidades_regulamento.sql` (SHA `486c913`): ver seção 2.
- Soltos e antigos: `COPIA_INTEGRAL_MORONAVILA.sql`, `MIGRACAO_SINC_CSV_SQL.sql`, `SCRIPT_FINAL_AUDITADO.sql`, `final_migration_script.sql`, `schemaatual.sql`, CSVs e as colunas do softphone/prospecção (2024-2026). Na raiz: `supabase_schema.sql`, `schemaatual.sql`, `sql_finance_migration.sql`, `MIGRACAO_NOVO_BANCO_CUSTOM_MORONAVILA.sql`.

## 2. O que já funciona

| Área | Situação | Evidência |
|---|---|---|
| Permissões por papel (RF-01) | Escrito na migração de fase 1: remove todas as políticas antigas nas 18 tabelas do sistema, liga RLS, anônimo só lê quartos, fotos, móveis, descrição, condições e regulamento; admin faz tudo; morador só o que é seu. Funções `mv_is_admin`, `mv_current_resident_id`, `mv_is_server` | `486c913` |
| Proteção de campos sensíveis (RF-02 em parte) | Trigger `mv_residents_protege`: morador não muda `role`, `status`, `habilitado`, `internet_active`, `room_id`, `unit_role`, valores, e-mail, `auth_id`; auto cadastro entra sempre como Candidato sem acesso | idem |
| MAC único (RF-03) | `mv_mac_normaliza`, índice único, trigger que normaliza, valida e impede o morador de aprovar o próprio aparelho | idem |
| Unidades e papéis (RF-10, RF-11 em parte) | Unidade = linha de `rooms` fora das áreas comuns; `rooms.price_one`/`price_two`; `residents.unit_role` (`principal`/`segundo`); trigger limita 2 moradores ativos e 1 principal | idem |
| Diretório de moradores | View `residents_directory` sem CPF, RG, telefone | idem |
| Vínculo login e cadastro | `mv_claim_resident()` (só e-mail confirmado) | idem |
| Regulamento versionado (RF-70, RF-71 em parte) | Tabelas `rules` (texto imutável, uma vigente, hash) e `rule_acceptances` (versão, hash, IP, navegador, só o servidor grava); rotas `/api/rules/current|status|accept`; `register-candidate` grava o aceite | idem |
| Storage `room-media` | Leitura pública, envio só em `profiles/`, alteração só admin | idem |
| Endurecimento do servidor | `SUPABASE_SERVICE_ROLE_KEY` obrigatória, sem credenciais no código, `exigeLogin`/`exigeAdmin`, limite por IP, senha mínima de 8 (`SENHA_MINIMA`) | idem |
| Cadastro e aprovação | Candidato se cadastra, envia documento, aceita as regras, admin aprova e o sistema envia e-mail | `39f4785`, `9c7185c`, `49f4f34` |
| Gestão da casa | Quartos, móveis, mídia, moradores, chamados, reclamações, mural, agenda, lavanderia, descrição do imóvel | `41fda58`, `8b9cbae`, `c3d24d0` |
| Site público | Landing, simulador de entrada com caução/chaves/danos 185 BRL, previsão de disponibilidade, i18n, reposicionamento para profissionais | `7b255e9`, `e91c4b3`, `204e8e1`, `459c597`, `6525a60` |
| Cobrança PIX avulsa (parcial) | Gera PIX no Asaas sandbox para uma linha de `payments`; webhook com segredo marca como Pago | `87b301b` e anteriores |
| Exportar CSV | `InternetView` exporta aparelhos (morador, quarto, tipo, mac, situação, cadastrado_em) e a fila do softphone | `src/views/InternetView.tsx:240` |
| Texto com acento | Nenhum `Ã`/`�` encontrado em `src/` nem em `mac-server.ts` | busca textual |

## 3. O que está previsto e falta

Cruzamento com o PRD do Claude Doc. "Falta" significa: sem tabela, rota ou tela no repositório.

| Previsto (RF do PRD) | Estado | Observação |
|---|---|---|
| Cliente no Asaas (RF-20) | Falta | `residents` não tem `asaas_customer_id`; a rota PIX manda o UUID interno como `customer` |
| Fatura de entrada e fatura mensal por unidade (RF-21 a RF-26) | Falta | Não há `invoices`, `invoice_items`, rotina do dia 1, cálculo de proporcional |
| Webhook que renova internet, vencido e carência, idempotência (RF-27 a RF-29) | Falta | Webhook só marca `payments` como Pago; compara o segredo com `!==`; sem id de evento |
| Convite do segundo morador, troca de principal, data de saída (RF-12 a RF-14) | Falta | Só existe `entry_date`; sem convite, sem `data_saida` |
| Listas para o roteador (RF-30) | Falta | Nenhuma rota `/api/network/*` |
| Autocadastro de MAC por link assinado, limite de 3 aparelhos, chave por morador (RF-31 a RF-33) | Falta | Morador digita o MAC na tela Internet; sem limite |
| Telemetria e alertas do roteador (RF-35, RF-36) | Falta | `devices` tem `ip_address`, `connected_time`, `bandwidth_usage`, nada alimenta |
| Visitantes e visitas (RF-40 a RF-44) | Falta | Sem tabelas. O botão "Cadastrar visita autorizada" grava em `localStorage` do navegador |
| Foto, biometria, agente local, terminal (RF-50 a RF-54) | Falta | Sem bucket privado de rosto, sem rotas `/api/seguranca/*` |
| Câmeras, presença, ocorrências, multas (RF-60 a RF-65) | Falta | Sem tabelas; `complaints` é outra coisa (reclamação do morador) |
| `audit_logs` em toda mudança sensível (RF-02, RF-65) | Falta | A tabela existe só em `custom_moronavila` e nenhum código escreve nela |
| Gate de novo aceite no login (RF-72) | Falta | O front só usa `/api/rules/current`; `/api/rules/status` não é chamado |
| Regulamento v2 publicado | Falta | Nenhum `INSERT INTO rules` no repositório (só comentário no fim da migração); com a tabela vazia, `/api/rules/current` responde 404 |
| Remover softphone (RF-81) | Falta | `src/modules/softphone/`, 8 rotas `/api/softphone/*`, colunas e view ainda ativos |
| Tirar chave PIX pessoal (RF-82) | Falta | Em `ResidentDashboardView.tsx:37` e em textos de `RulesAcceptanceView.tsx` (regra 4, passo 1 do cadastro) |
| Remover link da porta 4000 e formulário de MAC (RF-80) | Em parte | Rota `/mac` saiu; `localApi.ts` ainda aponta para `localhost:4000`; o formulário de MAC é o fluxo atual do morador |
| Energia, água, rateio e limpeza por pessoa como `invoice_items` | Falta | Depende de `invoices` e do agente local |
| Tarifas e fechamento mensal (`utility_tariffs`, `utility_closings`, `iot_*`) | Falta | Definidos em `iot/_comum/medicao-por-unidade.md` |
| Testes automáticos (PRD, requisitos não funcionais) | Falta | Nenhum teste no repositório |

## 4. Inconsistências confirmadas

1. **`units` (PRD) contra `rooms` + `unit_role` (migração).** O PRD cria `units(preco_1, preco_2)`, `residents.unit_id` e `papel`. A migração de fase 1 usa `rooms` como unidade, `rooms.price_one`/`price_two`, `residents.room_id` e `residents.unit_role`. A consolidação de `iot/` já decidiu seguir a migração. Decisão adotada neste PRD: não criar `units`; `invoices` usa `room_id`.
2. **`payments` (código) contra `invoices` (PRD).** O PRD manda manter `payments` como histórico e criar `invoices`. Há um problema anterior: a rota PIX lê e grava `payments.description`, `external_id`, `pix_qr_code`, `pix_copy_paste`, `expiration_date`, e **nenhum `.sql` do repositório cria essas colunas** (a tabela da migração base só tem `month`, `amount`, `due_date`, `payment_date`, `status`). Ou existem só no banco vivo, ou a rota falha.
3. **`invoice_items.tipo`.** O PRD lista `aluguel`, `ajuste`, `multa`, `dano`, `caução`. `medicao-por-unidade.md` e a consolidação acrescentam `energia`, `agua`, `rateio_areas` e `limpeza`, este último um item por pessoa cadastrada na unidade (valor × residentes ativos, mês inteiro, sem proporcional na entrada). O PRD e o regulamento ainda não citam a taxa de limpeza por pessoa, e o simulador do site cobra "taxa de limpeza por unidade".
4. **Três regulamentos.** (a) `docs/regulamento-moronavila.md`: 11 seções, silêncio às 22h, caução de 1 mês, sem pets, 2 visitantes fixos e pernoite até 2 noites por semana, luz e água por medidor a partir de jan/2027, multas em tabela com vários `[confirmar]`. (b) Site e app (`RulesAcceptanceView.tsx`): 12 regras (visitas, fumo e álcool, lavanderia, vencimento e chave PIX, saída com 30 dias, silêncio, entregas, cozinha, privacidade de quartos...), tabela de multas de R$ 10, 20 e 50, visitas "2 dias por semana". (c) PRD: "15 regras e a declaração". Valem as regras do site. Os pontos que conflitam entre (a) e (b) estão em `docs/PRD.md`, seção de pendências.
5. **Texto do regulamento fora do banco.** O texto que o morador aceita está fixo no componente, em 3 idiomas; a tabela `rules` (que deveria ser a fonte) está vazia. O aceite grava a versão e o hash da tabela, não do texto que o morador viu.
6. **Schema `public` contra `custom_moronavila`.** O Dockerfile fixa `VITE_SUPABASE_SCHEMA=public` para o navegador. O servidor mapeia `custom_moronavila` para `public` no cliente REST, mas `register-candidate` e a aprovação escrevem por `pg` direto em `custom_moronavila.residents` (`mac-server.ts:733`). A migração de fase 1 roda em um schema só (`SET LOCAL search_path TO public`) e manda rodar duas vezes se os dois tiverem dados. O schema `custom_moronavila` ainda tem as políticas `USING (true)` da migração base, e `audit_logs` só existe nele. O PRD declara `public` sem discutir isso.
7. **`devices`.** CHECK atual: `Celular`, `Computador`, `Outro`; PRD acrescenta Tablet, TV, Console, Infraestrutura. O PRD exige exatamente um dono (morador ou visitante); a aba de recursos do projeto da rede previa Infraestrutura com dono opcional; a consolidação concluiu que as placas IoT ficam em `iot_devices` e não entram aqui. Além disso `residents` ainda guarda `mac_address` e `mac_address_pc`, duplicando `devices`.
8. **Estado da rede.** O PRD cria `residents.status_rede` (ativo, suspenso, bloqueado). O código usa `status`, `habilitado`, `motivo_bloqueio` e `internet_active`. Falta definir o mapeamento antes de gerar as listas.
9. **Aceite.** O PRD põe `regulamento_versao` e `regulamento_aceito_em` em `residents` e `rule_acceptances` por regra e versão. A migração gravou um aceite por morador e versão, sem granularidade por regra. O aceite individual de cada regra acontece só na tela.
10. **Chave PIX pessoal.** O PRD manda removê-la; ela está no código e na regra 4 do site.
11. **Softphone contra ramal.** O PRD remove o softphone mas mantém o ramal como informação de perfil. `residents_directory` e vários campos (`softphone_extension`, `softphone_enabled`) dependem do mesmo nome de coluna.
12. **Chave do Asaas.** Lida de `VITE_ASAAS_API_KEY` no servidor e em `lib/asaas.ts`. O prefixo `VITE_` convida a expor a chave no navegador; hoje o Vite só injeta `GEMINI_API_KEY` e `lib/asaas.ts` não é importado, então não há vazamento comprovado.
13. **PRD e consolidação.** RF-44 (visitante só abre a porta no dia agendado) foi substituído na consolidação por alerta e multa, porque a fechadura abre pela tag. O PRD do Claude Doc ainda não reflete isso, nem a taxa de limpeza por pessoa, nem o fechamento de consumo no último dia do mês.

## 5. Três achados mais graves

1. **A cobrança não fecha o ciclo e não tem base no banco.** `customer` recebe o UUID interno do morador (não existe cliente no Asaas), as colunas de PIX de `payments` não estão em nenhuma migração, o webhook só marca Pago, compara o segredo sem tempo constante e não tem idempotência. Nada liga pagamento a internet.
2. **A segurança da fase 1 depende de qual schema está em uso.** O RLS novo cobre um schema por vez; o servidor grava no outro por `pg`; o outro continua com `USING (true)`. Não há como confirmar, pelo repositório, que a migração foi aplicada nem onde.
3. **O regulamento não tem fonte única.** Três textos divergentes, o aceito pelo morador está fixo no componente, a tabela `rules` está vazia (a rota responde 404) e a tela não exige novo aceite por versão. Sem isso o aceite registrado não prova qual texto foi aceito, o que importa para multas por câmera.
