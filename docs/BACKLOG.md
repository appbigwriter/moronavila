# Backlog: Sistema principal MoronaVila

Atualizado em 01/12/2026 (rodada 3). Base: `docs/PRD.md` (requisitos, `RF-xx`) e `docs/ANALISE-SISTEMA.md` (estado do código).

Como ler: status `todo`, `doing`, `done` ou `blocked`. As rodadas autônomas de 01/12/2026 (branch `sistema/stories-autonomas`) atualizaram as stories com SHA abaixo. Stories `done` trazem o SHA do commit que as entregou. `blocked` aponta a pendência do PRD (seção 12) que a segura. As stories não têm estimativa; a ordem das sprints segue a dependência, não o calendário.

## Resumo

| Sprint | Módulo | Stories | done | doing | todo | blocked | Faixa |
|---|---|---|---|---|---|---|---|
| S-0 | Base técnica concluída | 13 | 13 | 0 | 0 | 0 | US-001 a US-013 |
| S-1 | Cobrança (Asaas) | 11 | 10 | 0 | 0 | 1 | US-014 a US-024 |
| S-2 | Unidades e papéis | 9 | 6 | 0 | 1 | 2 | US-025 a US-033 |
| S-3 | Autocadastro e integração com a rede | 10 | 9 | 0 | 1 | 0 | US-034 a US-043 |
| S-4 | Visitantes e visitas | 6 | 3 | 0 | 2 | 1 | US-044 a US-049 |
| S-5 | Biometria e acesso | 6 | 6 | 0 | 0 | 0 | US-050 a US-055 |
| S-6 | Câmeras e multas | 8 | 5 | 0 | 2 | 1 | US-056 a US-063 |
| S-7 | Regulamento v2 e aceite registrado | 7 | 1 | 0 | 4 | 2 | US-064 a US-070 |
| S-8 | Consumo (energia, água, limpeza) | 8 | 6 | 0 | 1 | 1 | US-071 a US-078 |
| S-9 | Limpeza de código | 7 | 5 | 0 | 2 | 0 | US-079 a US-085 |
| Total | | 85 | 64 | 0 | 13 | 8 | |

## S-0 Base técnica concluída

Entregue na fase 1 e antes dela. Todo o bloco de segurança e unidades está num único commit, `486c913` (30/11/2026): a mudança de modelo de unidade (`rooms` + `residents.unit_role`) não teve commit separado.

### US-001 Políticas de acesso por papel
- Descrição: RLS em 18 tabelas, remoção das políticas `USING (true)`, funções `mv_is_admin`, `mv_current_resident_id`, `mv_is_server`.
- Aceite: Anônimo só lê quartos, fotos, móveis, descrição, condições e regulamento; morador só o que é seu; admin tudo.
- Dependências: -
- Status: `done`
- SHA: `486c913`
- Nota: Arquivo escrito; aplicação em produção em US-025.

### US-002 Proteção dos campos sensíveis do morador
- Descrição: Trigger `mv_residents_protege` e auto cadastro sempre como Candidato sem acesso.
- Aceite: Morador não altera `role`, `status`, `habilitado`, `internet_active`, `room_id`, `unit_role`, valores, e-mail nem `auth_id`.
- Dependências: US-001
- Status: `done`
- SHA: `486c913`

### US-003 Unidade, principal e segundo
- Descrição: `rooms` como unidade, `price_one`/`price_two`, `residents.unit_role`, trigger de limites.
- Aceite: No máximo 2 moradores ativos e 1 principal por quarto; área comum não aceita morador.
- Dependências: -
- Status: `done`
- SHA: `486c913`
- Nota: Este é o commit da mudança de modelo de unidade.

### US-004 MAC único e normalizado
- Descrição: Índice único, normalização e trigger que impede o morador de aprovar o próprio aparelho.
- Aceite: MAC repetido é recusado; formatos AA-BB, AABB.CCDD e sem separador viram `aa:bb:...`.
- Dependências: -
- Status: `done`
- SHA: `486c913`

### US-005 Regulamento versionado e aceite registrado
- Descrição: Tabelas `rules` e `rule_acceptances`, rotas `/api/rules/current|status|accept`, aceite gravado no cadastro com hash, IP e navegador.
- Aceite: Aceite só da versão vigente; texto publicado não muda.
- Dependências: US-001
- Status: `done`
- SHA: `486c913`
- Nota: Falta publicar a v2 e usar no front (S-7).

### US-006 Servidor endurecido
- Descrição: `SUPABASE_SERVICE_ROLE_KEY` obrigatória, sem credenciais no código, `exigeLogin`/`exigeAdmin`, limite por IP, senha mínima de 8 caracteres.
- Aceite: Servidor não sobe sem a chave de serviço; rotas de e-mail e diagnóstico exigem admin.
- Dependências: -
- Status: `done`
- SHA: `486c913`
- Nota: Os rótulos de senha da tela de cadastro e do perfil diziam 6 caracteres; ajustados para 8 em `bd4ceb0`.

### US-007 Remover a rota `/mac`
- Descrição: Detecção de MAC por ARP no servidor da nuvem saiu.
- Aceite: Nenhuma rota `/mac` no servidor.
- Dependências: -
- Status: `done`
- SHA: `486c913`
- Nota: RF-80 só em parte: ver US-081.

### US-008 Cadastro de candidato e aprovação por e-mail
- Descrição: Cadastro com Auth, envio de documento, aceite, aprovação pelo admin e e-mails SMTP.
- Aceite: Candidato nasce sem acesso; aprovado, recebe e-mail.
- Dependências: -
- Status: `done`
- SHA: `49f4f34`
- Nota: Também `9c7185c`, `39f4785`.

### US-009 Gestão da casa
- Descrição: Quartos, móveis, mídia, moradores, chamados, reclamações, mural, agenda, lavanderia, descrição do imóvel.
- Aceite: Telas de admin e morador funcionando com o login.
- Dependências: -
- Status: `done`
- SHA: `41fda58`
- Nota: Também `8b9cbae`, `c3d24d0`.

### US-010 Site público e simulador de entrada
- Descrição: Landing, preços das 4 unidades, simulador (caução, chaves, danos 185 BRL, regra dos 15 dias), previsão de disponibilidade, i18n.
- Aceite: Visitante simula a entrada e vê os quartos.
- Dependências: -
- Status: `done`
- SHA: `204e8e1`
- Nota: Também `e91c4b3`, `459c597`, `6525a60`, `7b255e9`.

### US-011 PIX avulso no Asaas sandbox
- Descrição: `/api/payments/pix` e webhook com segredo que marca `payments` como Pago.
- Aceite: Gera QR e copia e cola para uma linha de `payments`.
- Dependências: -
- Status: `done`
- SHA: `87b301b`
- Nota: Implementação inicial; corrigida em S-1.

### US-012 Exportar aparelhos em CSV
- Descrição: Botão em `InternetView`.
- Aceite: Baixa arquivo com morador, quarto, tipo, MAC, situação e cadastro.
- Dependências: -
- Status: `done`
- SHA: `486c913`
- Nota: O último contato entra em US-043.

### US-013 Acentos quebrados
- Descrição: Verificação por busca textual em `src/` e `mac-server.ts`.
- Aceite: Nenhum `Ã` nem `�` encontrado em 01/12/2026.
- Dependências: -
- Status: `done`
- Nota: Sem commit: já estava correto. Conferir nas telas ao final.

## S-1 Cobrança (Asaas)

Depende de S-0. Entrega a fatura mensal por unidade e a baixa por webhook. O efeito na rede só aparece quando S-3 existir; até lá o webhook atualiza `internet_active`.

### US-014 Base das faturas
- Descrição: Migração com `invoices`, `invoice_items`, `webhook_events` e as colunas de PIX que a rota atual usa em `payments` (`external_id`, `pix_qr_code`, `pix_copy_paste`, `expiration_date`, `description`), com RLS desde a criação.
- Aceite: Migração idempotente; morador lê só as faturas da própria unidade; só o servidor grava.
- Dependências: US-001, P-1
- Status: `done`
- SHA: `c509bbd`, `02c94dd`
- Nota: `invoices` e `invoice_items` na migração 02; `webhook_events` e as colunas de PIX de `payments` na 03 (a nota antiga estava desatualizada). Nada aplicado.

### US-015 Cliente no Asaas
- Descrição: Ao aprovar o principal, criar cliente (nome, CPF, e-mail, telefone) e gravar `residents.asaas_customer_id`.
- Aceite: Campo preenchido com `cus_...`; repetir a aprovação não cria segundo cliente.
- Dependências: US-014
- Status: `done`
- SHA: `02c94dd`
- Nota: Sync na aprovação do principal (falha não desfaz a aprovação).
### US-016 Corrigir a cobrança PIX
- Descrição: `/api/payments/pix` usa o `customer` do Asaas, a chave só do servidor (nome sem `VITE_`), ambiente configurável em vez de sandbox fixo.
- Aceite: Cobrança criada para `cus_...`; erro do Asaas volta com mensagem clara.
- Dependências: US-015
- Status: `done`
- SHA: `02c94dd`
- Nota: `/api/payments/pix` usa `asaas_customer_id` (do principal) e devolve 502 quando o Asaas recusa.

### US-017 Fatura de entrada
- Descrição: Na aprovação, emitir caução mais mês corrente (e chaves e danos do simulador, se aplicável).
- Aceite: Acesso, aparelhos e biometria só ativam com a fatura paga.
- Dependências: US-014, US-015
- Status: `done`
- SHA: `1c72f30`, `4dc0e88`
- Nota: A aprovação do principal emite caução, mês corrente pela regra do simulador e chaves e danos (valor de `rental_conditions`). Unidade com entrada em aberto fica suspensa na rede e fora da lista do agente até o webhook marcar a fatura como paga. A taxa de limpeza não entra (P-10). Asaas não foi chamado.

### US-018 Fatura mensal por unidade
- Descrição: Rotina no dia 1: uma fatura por `room_id`, em nome do principal, vencimento no 5º dia útil, valor por número de moradores ativos (`price_one` ou `price_two`).
- Aceite: Unidade com 2 moradores no dia 1 sai com `price_two`; itens discriminados; rotina repetida não duplica.
- Dependências: US-014, US-015
- Status: `done`
- SHA: `1c72f30`, `5d2448c`
- Nota: `POST /api/faturas/mensal` e a rotina do dia 1. Rascunho para o administrador revisar; emissão automática só com `FATURA_EMISSAO_AUTOMATICA=true`. Quinto dia útil sem feriados, a menos que `FERIADOS` seja informada.

### US-019 Tela Faturas e PIX por fatura
- Descrição: Principal vê fatura do mês, itens, PIX e histórico; segundo só vê. Troca o modal atual por fatura.
- Aceite: Cada fatura mostra itens, vencimento e copia e cola.
- Dependências: US-016, US-018
- Status: `done`
- SHA: `1c72f30`
- Nota: Tela Faturas: itens, vencimento, QR e copia e cola. O segundo morador só consulta. O modal antigo de `payments` continua nas telas legadas.

### US-020 Webhook seguro e idempotente
- Descrição: Segredo comparado em tempo constante, `webhook_events.event_id` único, eventos pago e vencido tratados.
- Aceite: Mesmo evento duas vezes não duplica efeito; token errado retorna 401.
- Dependências: US-014
- Status: `done`
- SHA: `02c94dd`
- Nota: Segredo em tempo constante; idempotência por `event_id` em `webhook_events` (migração 20261202_03). Não testado contra o Asaas.

### US-021 Pagamento renova a internet
- Descrição: Fatura paga reativa a unidade: `internet_active` e, depois de S-3, lista de liberados.
- Aceite: Aparelhos da unidade voltam em até 1 minuto.
- Dependências: US-020, US-036
- Status: `done`
- SHA: `02c94dd`, `1c72f30`
- Nota: O webhook marca a fatura paga e reativa a internet dos moradores ativos da unidade; as listas refletem em até 1 minuto. A carência fica em US-022 (P-2).

### US-022 Atraso, carência e suspensão
- Descrição: Rotina diária: fatura vencida além da carência suspende a unidade; morador vê só o portal com PIX.
- Aceite: Suspensão e retorno com auditoria.
- Dependências: US-020, P-2
- Status: `blocked`
- Nota: Bloqueada por P-2 (dias de carência).

### US-023 Caução e quitação na saída
- Descrição: Caução como item da fatura de entrada; na saída, quita o último período e desconta danos.
- Aceite: Fatura final calculada conforme o regulamento (caução de 1 mês).
- Dependências: US-017, US-032
- Status: `done`
- SHA: `1c72f30`
- Nota: `POST /api/faturas/saida`: a caução paga o último período, danos descontam e o que sobra fica em `devolucao`. Não há devolução automática de dinheiro.

### US-024 Testes do cálculo de fatura
- Descrição: Testes automáticos de valores, proporcional com mínimo de 15 dias, saída e idempotência.
- Aceite: Suíte roda em `npm test` e cobre os exemplos do PRD.
- Dependências: US-018, US-085
- Status: `done`
- SHA: `da1e5da`
- Nota: Testes em `src/lib/regras/regras.test.ts`: valor por moradores, exemplo de R$ 150, mês da saída cheio, entrada, quitação e repetição do cálculo. A idempotência da gravação depende do índice único e não foi testada contra banco.

## S-2 Unidades e papéis

Fecha o modelo final: unidade = `rooms`, papel = `residents.unit_role`. Sem tabela `units`.

### US-025 Aplicar a fase 1 em produção
- Descrição: Rodar o diagnóstico, escolher o schema, fazer backup, aplicar `20261125_fase1_01_...sql` e promover um admin com `auth_id`.
- Aceite: Teste manual com login de morador: alterar `internet_active` de outro falha; admin continua administrando.
- Dependências: P-1
- Status: `blocked`
- Nota: Bloqueada por P-1 (schema). Nada disso é verificável pelo repositório.

### US-026 Unificar o schema
- Descrição: Servidor e navegador falam com o mesmo schema; `pg` direto deixa de escrever em `custom_moronavila`; políticas aplicadas ao schema escolhido.
- Aceite: `register-candidate` e a aprovação gravam onde o navegador lê; nenhum schema com `USING (true)`.
- Dependências: US-025, P-1
- Status: `blocked`

### US-027 Gravar `audit_logs`
- Descrição: Criar `audit_logs` no schema escolhido e escrever nas mudanças de estado de rede, cobrança, aprovação, saída e troca de principal.
- Aceite: Cada mudança sensível gera linha com autor e hora.
- Dependências: US-026
- Status: `todo`
- Nota: Hoje a tabela só existe em `custom_moronavila` e ninguém escreve nela. Segue `todo`: depende de US-026 (bloqueada). `gravaAuditoria` já grava em `audit_logs` e avisa no log quando a tabela não existe no schema usado.

### US-028 Cadastro de unidades e valores
- Descrição: Tela admin para tipo, `price_one`, `price_two` e ramal; conferir os 4 tipos do site.
- Aceite: Valores do admin batem com `RulesAcceptanceView` e com a landing (R$ 800/1.100, 900/1.200, 1.000/1.350, 1.700).
- Dependências: US-003
- Status: `done`
- SHA: `2d0c35f`
- Nota: Tela Unidades e valores com preço para 1 e 2 e ramal, e conferência com as 4 faixas do site. Migração 12 não aplicada.

### US-029 Tela Minha unidade
- Descrição: Principal vê moradores da unidade, valor, convites e (depois) visitantes.
- Aceite: Principal vê só a própria unidade.
- Dependências: US-003
- Status: `done`
- SHA: `fc598ee`
- Nota: Moradores, valor, convite, aviso de saída, visitantes e foto de acesso. Cada morador só vê a própria unidade (RLS).

### US-030 Convite do segundo morador
- Descrição: Principal convida por e-mail; convidado cadastra, aceita as regras e envia foto; admin aprova.
- Aceite: Unidade nunca passa de 2 ativos; convite expira.
- Dependências: US-029, US-005
- Status: `done`
- SHA: `4cf7f22`, `fc598ee`
- Nota: Convite com link `/#convite=CODIGO`, consulta da unidade, aceite ao cadastrar com o mesmo e-mail e vínculo como segundo na aprovação. A foto do convidado é enviada em Minha unidade depois da aprovação, porque o login do candidato fica bloqueado até lá.

### US-031 Troca de principal
- Descrição: Quando o principal sai e o segundo fica, o segundo vira principal e o cliente da fatura muda.
- Aceite: `unit_role` trocado sem janela com 2 principais; cliente do Asaas atualizado; auditoria.
- Dependências: US-015, US-027
- Status: `done`
- SHA: `4cf7f22`, `fc598ee`
- Nota: A troca acontece no processamento diário da saída do principal; grava auditoria e passa as faturas em rascunho ao novo principal. O cliente do Asaas é recriado.

### US-032 Saída com aviso de 30 dias
- Descrição: Campos `data_aviso_saida` e `data_saida`; aviso exige no mínimo 30 dias; rotina processa a saída do dia.
- Aceite: Saída com menos de 30 dias é recusada; mês da saída cobrado inteiro.
- Dependências: US-014
- Status: `done`
- SHA: `4cf7f22`, `5d2448c`
- Nota: Rota, rotina diária (com `ROTINAS_AUTOMATICAS=true`) e mês da saída cheio, coberto por teste.

### US-033 Ajuste proporcional do segundo morador
- Descrição: Entrada do segundo no meio do mês gera item `ajuste` na fatura seguinte, mínimo de 15 dias.
- Aceite: Individual, entrada dia 25 de mês de 30 dias: ajuste de R$ 150 (conferir contra os preços reais).
- Dependências: US-018
- Status: `done`
- SHA: `1c72f30`
- Nota: Ajuste na fatura do mês seguinte à entrada do segundo, com mínimo de 15 dias. O exemplo de R$ 150 vale com 800 e 1.100 e está testado.

## S-3 Autocadastro e integração com a rede

Depende de S-1 e do roteador instalado. O contrato com o roteador está no Claude Doc "Projeto da Rede".

### US-034 `devices` ampliado
- Descrição: `visitor_id`, tipos Tablet, TV e Console, `origem`, `bytes_mes`, `ultimo_contato`; `network_sessions`.
- Aceite: Dono exatamente um entre morador e visitante; CHECK de tipo ampliado.
- Dependências: US-004
- Status: `done`
- SHA: `08329f2`, `9939010`
- Nota: Colunas na migração 04; `visitor_id` e dono único na 06; origem `visitante` na 13.

### US-035 Estado de rede derivado
- Descrição: Função que calcula ativo, suspenso ou bloqueado a partir de `status`, `habilitado`, `motivo_bloqueio`, fatura e carência.
- Aceite: Uma só função alimenta as listas e as telas.
- Dependências: P-9, US-022
- Status: `todo`
- Nota: Segue `todo`: depende de US-022 (bloqueada). A derivação de estado está em `src/lib/regras/rede.ts`, com os testes, sem carência.

### US-036 Rotas de listas para o roteador
- Descrição: `GET /api/network/{liberados,suspensos,bloqueados,visitantes}.txt`, com `NETWORK_SYNC_TOKEN` e linha `# fim` só depois da lista completa.
- Aceite: O script do roteador aplica as quatro sem erro; erro nunca devolve lista vazia como válida; menos de 1 s com 300 aparelhos.
- Dependências: US-035
- Status: `done`
- SHA: `4e692f7`
- Nota: Rotas e `# fim` prontos. O estado vem de `estadoDeRede`, ainda sem carência (P-2/P-9). `visitantes` devolve lista vazia válida até S-4. O script do roteador não foi testado.
### US-037 Portal e autocadastro por link assinado
- Descrição: Rota `/rede/cadastrar` com HMAC (`NETWORK_PORTAL_KEY`) válido por 10 minutos e login do morador.
- Aceite: Link adulterado ou vencido é recusado; morador em dia libera um aparelho em dois toques.
- Dependências: US-036
- Status: `done`
- SHA: `08329f2`, `38a75f1`
- Nota: Página `/rede/cadastrar` confere o link no servidor, pede o login e libera o aparelho. O script do roteador que monta o link não foi testado.

### US-038 Limite de 3 aparelhos
- Descrição: Trigger e mensagem de erro.
- Aceite: O 4º aparelho é recusado.
- Dependências: US-034
- Status: `done`
- SHA: `08329f2`
- Nota: Trigger `mv_devices_limite` e checagem na rota. Migração 20261202_04.

### US-039 Chave de autocadastro por morador
- Descrição: `residents.autocadastro_rede` controlada pelo admin.
- Aceite: Com a chave desligada o portal recusa aparelhos novos.
- Dependências: US-037
- Status: `done`
- SHA: `08329f2`, `38a75f1`
- Nota: Chave por morador na tela Internet, com auditoria.

### US-040 Bloqueio de aparelho e morador
- Descrição: Admin bloqueia pelo painel; listas refletem.
- Aceite: Aparelho perde a internet em até 1 minuto.
- Dependências: US-036
- Status: `done`
- SHA: `38a75f1`
- Nota: Bloqueio de aparelho (com motivo) e de morador, e suspensão da internet. Efeito em até 1 minuto, pelas listas.

### US-041 Telemetria do roteador
- Descrição: `POST /api/network/telemetria` a cada 5 minutos, grava `ip_address`, `bytes_mes`, `ultimo_contato` e `network_sessions`.
- Aceite: Campos preenchidos; token errado retorna 401.
- Dependências: US-034
- Status: `done`
- SHA: `08329f2`
- Nota: `POST /api/network/telemetria` com `NETWORK_SYNC_TOKEN`; 401 com token errado.

### US-042 Alertas de queda e retorno de link
- Descrição: `POST /api/network/alerta` envia e-mail ao admin.
- Aceite: E-mail em até 2 minutos.
- Dependências: US-041
- Status: `done`
- SHA: `08329f2`
- Nota: `POST /api/network/alerta` envia e-mail (`NETWORK_ALERT_EMAIL`, padrão o remetente). Prazo de 2 min depende do roteador.

### US-043 Telas Internet e Rede
- Descrição: Morador: aparelhos, situação, PIX quando suspenso. Admin: por morador (autocadastro, suspender, bloquear, tráfego), situação dos links, CSV com último contato. Remove o formulário de digitar MAC.
- Aceite: Telas conforme a seção 8 do PRD; CSV com morador, aparelho, MAC, situação e último contato.
- Dependências: US-037, US-039, US-041
- Status: `done`
- SHA: `38a75f1`
- Nota: Telas do morador e do administrador, situação dos links e CSV com último contato. O formulário de digitar MAC saiu.

## S-4 Visitantes e visitas

Depende de S-3. Regras de limite dependem de P-4.

### US-044 Tabelas `visitors` e `visits`
- Descrição: Migração com RLS e restrição de 2 visitantes ativos por unidade.
- Aceite: Terceiro visitante ativo é recusado pelo banco.
- Dependências: US-003
- Status: `done`
- SHA: `9939010`
- Nota: Migração 20261202_06: `visitors`, `visits`, RLS e limite de 2 ativos no banco.

### US-045 Cadastro de visitante pelo principal
- Descrição: Nome, documento, telefone e foto do rosto; rota e tela em Minha unidade.
- Aceite: Só o principal cadastra; segundo morador não.
- Dependências: US-044, US-029
- Status: `done`
- SHA: `9939010`, `fc598ee`
- Nota: Cadastro e foto do visitante pelo principal, com consentimento. Tela em Minha unidade.

### US-046 Agenda de visitas
- Descrição: Limites de dias por semana por unidade e um visitante por dia.
- Aceite: O 3º dia da semana e um 2º visitante no mesmo dia são recusados.
- Dependências: US-044, P-4
- Status: `blocked`
- Nota: Bloqueada por P-4: "2 dias por semana" (site) ou "2 noites de pernoite" (repo). Estrutura já no banco (migração 20261202_06) com 2 dias por semana, trocável em `mv_limite_dias_visita_semana()`; segue bloqueada até P-4.

### US-047 Código de visita e portal de visitantes
- Descrição: Código válido só no dia; `POST /api/network/visita`; lista de visitantes.
- Aceite: Portal da VLAN 50 libera o aparelho até o fim do dia.
- Dependências: US-046, US-036
- Status: `todo`
- Nota: Segue `todo`: depende de US-046 (bloqueada).

### US-048 Aparelho de morador nunca é visitante
- Descrição: Validação no banco e na rota; roteador também descarta.
- Aceite: Tentativa retorna erro.
- Dependências: US-034
- Status: `done`
- SHA: `9939010`, `fc598ee`
- Nota: Trigger no banco e checagem na rota que cadastra aparelho de visitante.

### US-049 Substituir o modal de visita no `localStorage`
- Descrição: O botão "Cadastrar visita autorizada" passa a gravar em `visits`.
- Aceite: Visita aparece para a unidade e o admin; nada fica só no navegador.
- Dependências: US-045, US-046
- Status: `todo`
- Nota: Hoje grava em `vpr_authorized_visitors`. Segue `todo`: depende de US-046 (bloqueada).

## S-5 Biometria e acesso

Depende de S-4 e da infraestrutura de segurança (servidor local, switch PoE, câmeras).

### US-050 Captura da foto no app
- Descrição: Câmera do celular com guia de enquadramento e verificação de qualidade.
- Aceite: Foto frontal, bem iluminada, sem óculos escuros nem boné; reprovada pede nova.
- Dependências: -
- Status: `done`
- SHA: `8ed97d4`, `fc598ee`
- Nota: Captura com guia e checagem de luz, nitidez, tamanho e rosto (rosto só nos navegadores com `FaceDetector`). Os limites são ponto de partida: calibrar com a câmera e o terminal reais. Óculos escuros e boné dependem da confirmação do morador e da revisão do administrador.

### US-051 Bucket privado e URL assinada
- Descrição: Bucket de rostos e evidências privado; URL assinada de curta duração.
- Aceite: Só agente (token) e admin leem.
- Dependências: US-001
- Status: `done`
- SHA: `8ed97d4`
- Nota: Bucket `biometria` privado (migração 20261202_07); só o servidor lê.

### US-052 Rotas do agente para pessoas e fotos
- Descrição: `GET /api/seguranca/pessoas.json` e `/fotos/:id` com `SECURITY_AGENT_TOKEN` (moradores ativos e visitantes do dia).
- Aceite: Token errado retorna 401; lista só traz quem pode entrar.
- Dependências: US-050, US-051, US-045
- Status: `done`
- SHA: `8ed97d4`
- Nota: `GET /api/seguranca/pessoas.json` e `/api/seguranca/fotos/:id` com `SECURITY_AGENT_TOKEN`.

### US-053 Agente local
- Descrição: Serviço no servidor de segurança que sincroniza a biblioteca de rostos com o Frigate/reconhecimento e envia eventos; só conexões de saída.
- Aceite: Cadastra, atualiza e remove pessoas; guarda fila em disco se a internet cair.
- Dependências: US-052
- Status: `done`
- SHA: `ead5eaf`
- Nota: Pasta `agente-local`: sincroniza a biblioteca, cumpre comandos, fila em disco com testes. O encaixe com o Frigate (pasta de rostos e entrega de eventos) falta confirmar na versão instalada.

### US-054 Entradas e saídas
- Descrição: `access_events` e tela do admin por dia.
- Aceite: Mostra quem entrou e saiu, com porta e sentido.
- Dependências: US-053
- Status: `done`
- SHA: `43d94bb`, `ead5eaf`
- Nota: Tela Segurança, aba Entradas e saídas, por dia, com porta, sentido e imagem.

### US-055 Remover biometria na saída
- Descrição: Rotina de saída apaga foto e remove do terminal.
- Aceite: Foto some do armazenamento e do reconhecimento.
- Dependências: US-032, US-053
- Status: `done`
- SHA: `8ed97d4`, `ead5eaf`
- Nota: A saída apaga a foto e cria o comando de remoção; o agente confirma. Sem o agente instalado o comando fica pendente.

## S-6 Câmeras e multas

Depende de S-1 e S-5.

### US-056 Presença por área
- Descrição: `security_areas`, `presence_events` e `POST /api/seguranca/presenca`.
- Aceite: Linha do tempo por área e por pessoa na tela do admin.
- Dependências: US-053
- Status: `done`
- SHA: `43d94bb`, `ead5eaf`
- Nota: Presença por área e por pessoa na tela Segurança.

### US-057 Alerta de pessoa não identificada
- Descrição: Notificação ao admin com a imagem.
- Aceite: Alerta chega com a imagem anexa.
- Dependências: US-056
- Status: `done`
- SHA: `ead5eaf`
- Nota: E-mail ao administrador com a imagem anexa, no máximo um a cada 2 minutos por local. Destino: `SECURITY_ALERT_EMAIL`.

### US-058 Tabelas de ocorrência
- Descrição: `incidents` e `incident_evidence` com RLS.
- Aceite: Morador vê só as da própria unidade.
- Dependências: US-001
- Status: `done`
- SHA: `43d94bb`
- Nota: Migração 20261202_08: `incidents` e `incident_evidence` com RLS por unidade.

### US-059 Abrir ocorrência
- Descrição: Admin abre a partir de um evento, com imagens e trecho de vídeo no bucket privado.
- Aceite: Evidência ligada à ocorrência.
- Dependências: US-058, US-051
- Status: `done`
- SHA: `43d94bb`, `ead5eaf`
- Nota: A ocorrência nasce de um evento (pessoa, unidade, horário e imagem). Sem multa: depende de P-3 e US-070.

### US-060 Aviso e contestação
- Descrição: Morador vê a ocorrência com imagens e contesta pelo app; admin decide.
- Aceite: Prazo de contestação aplicado e encerrado pela rotina diária.
- Dependências: US-059, P-3
- Status: `blocked`
- Nota: Bloqueada por P-3.

### US-061 Multa como item da fatura
- Descrição: Multa confirmada vira item `multa` da próxima fatura da unidade; infração de visitante cai na unidade que o recebeu.
- Aceite: Item mostra regra, data, valor e link para as imagens.
- Dependências: US-018, US-060
- Status: `todo`
- Nota: Segue `todo`: depende de US-060 (bloqueada). O tipo de item `multa` já existe em `invoice_items`.

### US-062 Auditoria de visualização de imagem
- Descrição: Cada abertura de imagem grava em `audit_logs`.
- Aceite: Linha com quem viu, qual imagem e quando.
- Dependências: US-027
- Status: `done`
- SHA: `43d94bb`
- Nota: URL assinada de 60 s e linha em `audit_logs` a cada abertura.

### US-063 Visitante fora do dia agendado
- Descrição: Evento de acesso de visitante sem visita no dia gera alerta ao admin e ao principal e abre ocorrência.
- Aceite: Substitui o antigo RF-44; a fechadura continua abrindo pela tag.
- Dependências: US-046, US-054
- Status: `todo`
- Nota: Multa por abrir a porta a não cadastrado depende de P-7. Segue `todo`: depende de US-046 (bloqueada).

## S-7 Regulamento v2 e aceite registrado

O site é a versão em vigor. O arquivo `docs/regulamento-moronavila.md` e o PRD de origem divergem dele.

### US-064 Texto único do regulamento
- Descrição: Reconciliar as 12 regras do site com o arquivo do repo (silêncio 22h, pets, luz e água de jan/2027, caução) e o PRD (15 regras). Definir multas sem `[confirmar]`.
- Aceite: Documento aprovado pela administração, sem `[definir]`.
- Dependências: P-5, P-10
- Status: `blocked`
- Nota: Bloqueada por P-5.

### US-065 Publicar a versão 2 em `rules`
- Descrição: Inserir a v2 e marcá-la vigente (comando já documentado no fim da migração).
- Aceite: `/api/rules/current` devolve a v2.
- Dependências: US-064, US-025
- Status: `todo`
- Nota: Segue `todo`: depende de US-064 (bloqueada).

### US-066 Tela de aceite lê o banco
- Descrição: `RulesAcceptanceView` busca o texto em `rules` nos 3 idiomas; tira o texto fixo.
- Aceite: Mudar o texto no banco muda a tela sem novo deploy.
- Dependências: US-065
- Status: `done`
- SHA: `bd4ceb0`
- Nota: Migração `20261202_01` (não aplicada) cria `rules.items`; `/api/rules/current` devolve os itens; a tela usa o banco e mantém o texto fixo de reserva. Não há versão publicada: o texto segue bloqueado (US-064, P-5).
### US-067 Aceite novo no login
- Descrição: Morador sem aceite da versão vigente vê a tela de aceite antes do painel (`/api/rules/status`).
- Aceite: Publicar v3 força novo aceite de todos.
- Dependências: US-065
- Status: `todo`
- Nota: `/api/rules/status` existe e não é chamada pelo front. Segue `todo`: depende de US-065, que depende de US-064 (bloqueada).

### US-068 Aceite individual de cada regra
- Descrição: Gravar o aceite por regra dentro da versão.
- Aceite: Consulta mostra regras aceitas, versão e data.
- Dependências: US-065
- Status: `todo`
- Nota: Segue `todo`: depende de US-065, que depende de US-064 (bloqueada).

### US-069 Regras de cobrança no texto
- Descrição: Incluir taxa de limpeza por pessoa, consumo medido, fechamento no último dia do mês, juros e multa de atraso.
- Aceite: Texto bate com o que a fatura cobra.
- Dependências: P-6, P-10, US-064
- Status: `blocked`
- Nota: Bloqueada por P-6 e P-10.

### US-070 Tabela de multas única
- Descrição: Multas da v2 viram parâmetro ligado às ocorrências.
- Aceite: Valor da multa na ocorrência vem da tabela da versão aceita.
- Dependências: US-064, US-058
- Status: `todo`
- Nota: Segue `todo`: depende de US-064 (bloqueada).

## S-8 Consumo (energia, água, limpeza)

Depende de S-1 e do agente local (S-5). Modelo e regras em `iot/_comum/medicao-por-unidade.md`.

### US-071 Tabelas de medição
- Descrição: `iot_devices`, `iot_meter_points`, `iot_readings`, `iot_consumo_diario`, `utility_tariffs`, `utility_closings`, com RLS.
- Aceite: Leitura de um ponto aparece só para a unidade dona.
- Dependências: US-014, US-025
- Status: `done`
- SHA: `143513c`, `3a5ff26`
- Nota: Migração 15 acrescenta `iot_devices`, `iot_consumo_diario` e `iot_commands`, com RLS por unidade.

### US-072 Rota de leituras e comandos do agente
- Descrição: `POST /api/iot/leituras` e `GET /api/iot/comandos` com `IOT_AGENT_TOKEN`, idempotentes.
- Aceite: Leitura repetida não duplica; acumulado que diminui vira novo ponto de partida.
- Dependências: US-071
- Status: `done`
- SHA: `3a5ff26`
- Nota: `POST /api/iot/leituras` e `GET /api/iot/comandos` com `IOT_AGENT_TOKEN`. Leitura repetida não duplica; acumulado que diminui reinicia a contagem.

### US-073 Tarifa vigente pelo admin
- Descrição: Admin cadastra R$/kWh e R$/m³; fechamento grava a tarifa usada.
- Aceite: Mudar a tarifa não altera mês fechado.
- Dependências: US-071
- Status: `done`
- SHA: `143513c`, `3a5ff26`
- Nota: Tela do administrador para cadastrar tarifa; o fechamento guarda a tarifa usada.

### US-074 Fechamento mensal
- Descrição: Rotina à meia-noite do último dia do mês; estima e marca quando faltar leitura.
- Aceite: Fechamento por ponto com leitura inicial, final, consumo, `estimado` e tarifa.
- Dependências: US-072, US-073
- Status: `done`
- SHA: `143513c`, `3a5ff26`, `5d2448c`
- Nota: Roda logo depois da meia-noite do dia 1 (não exatamente à meia-noite do último dia, porque o mês só pode ser fechado depois de terminar). Estima e marca `estimado` quando falta leitura.

### US-075 Itens `energia` e `agua` na fatura
- Descrição: O fechamento gera itens em `invoice_items` da unidade.
- Aceite: Item com leitura inicial, final, consumo, tarifa e valor.
- Dependências: US-074, US-018
- Status: `done`
- SHA: `3a5ff26`, `1c72f30`
- Nota: Cada fechamento vira um item na fatura mensal em rascunho, com leituras, consumo, tarifa e valor. Fatura já emitida não recebe item.

### US-076 Rateio das áreas e limpeza por pessoa
- Descrição: Item `rateio_areas` (por quarto ocupado, proporcional aos dias) e item `limpeza` por pessoa ativa, mês inteiro.
- Aceite: Áreas 300 kWh e 10 quartos: 30 kWh por fatura; unidade com 2 moradores paga 2 taxas.
- Dependências: US-074, P-10
- Status: `blocked`
- Nota: Bloqueada por P-10 (valor da taxa).

### US-077 Revisão do admin antes da emissão
- Descrição: Fatura nasce como rascunho com os itens de consumo; admin revisa e emite; depois não muda (correção vira ajuste do mês seguinte).
- Aceite: Fatura emitida não aceita edição.
- Dependências: US-075, US-076
- Status: `todo`
- Nota: Segue `todo`: depende de US-076 (bloqueada). O fluxo rascunho, revisão e emissão já existe (`/api/faturas/:id/emitir`); falta travar a edição depois de emitida.

### US-078 Telas de consumo
- Descrição: Morador: mês atual, gráfico diário, comparação e histórico. Admin: por unidade e estado dos medidores.
- Aceite: Valor estimado em R$ e aviso de consumo fora do normal.
- Dependências: US-072, US-075
- Status: `done`
- SHA: `3a5ff26`
- Nota: Tela Consumo: mês atual, gráfico por dia, comparação, valor estimado, aviso acima de 50% da média e histórico; para o administrador, medidores e fechamento.

## S-9 Limpeza de código

Pode andar em paralelo, exceto onde indicado.

### US-079 Remover o softphone
- Descrição: Excluir `src/modules/softphone/`, `SoftphoneDock`, as 8 rotas `/api/softphone/*`, `scripts/softphone-doctor.mjs` e a dependência `sip.js`.
- Aceite: Nenhuma rota entrega senha SIP; build sem o chunk `softphone-vendor`.
- Dependências: -
- Status: `done`
- SHA: `e9b8897`
- Nota: Módulo, rotas, script, `sip.js` e painéis de prontidão saíram. As colunas `softphone_*` ficam até US-084 (a migração depende de decisão sobre o ramal).
### US-080 Remover a chave PIX pessoal
- Descrição: Tirar a chave de `ResidentDashboardView` e do texto do cadastro e da regra 4; apontar para a fatura.
- Aceite: Nenhuma tela mostra chave pessoal; todo pagamento é por fatura.
- Dependências: US-019
- Status: `done`
- SHA: `5588612`
- Nota: Chave e favorecido saíram do painel do morador, do bloco de PIX, da regra 4, do passo 1 do cadastro, da landing, das traduções e do prompt do chat. O texto aponta para o PIX gerado na aba Pagamentos; a fatura mensal (US-019) ainda não existe.
### US-081 Limpar integrações mortas
- Descrição: Apagar `src/lib/asaas.ts`, o link para `localhost:4000` em `localApi.ts` e renomear variáveis do Asaas sem `VITE_`.
- Aceite: Nenhuma chave de provedor com prefixo `VITE_`.
- Dependências: US-016
- Status: `done`
- SHA: `02c94dd`
- Nota: Link para `localhost:4000` trocado por proxy do Vite; `VITE_ASAAS_API_KEY` removida.
### US-082 Trocar `/api/link-auth-id` por `mv_claim_resident()`
- Descrição: O front usa a função do banco; a rota sai.
- Aceite: Vínculo login e cadastro só por e-mail confirmado.
- Dependências: US-025
- Status: `todo`
- Nota: Segue `todo`: depende de US-025 (bloqueada).

### US-083 Organizar SQL e scripts soltos
- Descrição: Mover o que vale para `supabase/migrations/` numerado, arquivar o resto; revisar `check_*.ts`, `test_*.ts`, `fix_*.ts`, `tsc_errors.txt`, `ts_logs.txt` na raiz.
- Aceite: Raiz sem SQL nem logs; uma única linha de migrações.
- Dependências: US-025
- Status: `todo`
- Nota: Segue `todo`: depende de US-025 (bloqueada).

### US-084 Remover colunas do softphone
- Descrição: Manter `ramal` em `rooms` (e `softphone_extension` só se o ramal do morador continuar necessário); dropar o restante e ajustar `residents_directory`.
- Aceite: Nenhuma tela ou view depende de `softphone_enabled`.
- Dependências: US-079, US-028
- Status: `done`
- SHA: `2d0c35f`
- Nota: Migração 16 apaga as 3 colunas e recria `residents_directory` sem o ramal; o ramal passa a ser da unidade. A migração apaga dados: fazer backup.

### US-085 Base de testes automáticos
- Descrição: Configurar runner (Vitest) e CI para `npm test` e `tsc --noEmit`.
- Aceite: Primeiro teste roda; um teste cobre a normalização de MAC no cliente.
- Dependências: -
- Status: `done`
- SHA: `da1e5da`
- Nota: `npm test` com `node:test` via `tsx`, sem Vitest. Falta o CI (não há pipeline neste repositório). A normalização de MAC está testada no módulo compartilhado com o servidor, não em `database.ts`.

