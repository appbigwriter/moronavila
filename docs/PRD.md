# PRD: Sistema principal MoronaVila

Versão 1.0, 01/12/2026. Cobre o app React, o `mac-server.ts` e o Supabase. A situação atual do código está em `ANALISE-SISTEMA.md`; as tarefas, em `BACKLOG.md`. A rede e os dispositivos ficam em outros documentos (seção 3).

Este texto parte do PRD "Sistema MoronaVila integrado à rede" (Claude Doc, 25/11/2026) e o corrige onde o código real e as decisões de 30/11/2026 divergem. Onde há divergência, vale o que está aqui.

## 1. Contexto

A MoronaVila é uma casa com 12 quartos alugados a profissionais, em Vila Isabel (RJ). Cada quarto é uma unidade individual. Cada unidade tem um **residente principal**, que assina o contrato, recebe todas as cobranças (aluguel, multas, energia, água, taxa de limpeza) e responde pelo segundo morador e pelos visitantes. Cabem até 2 pessoas por unidade. O restante da casa (cozinha, sala, lavanderia, corredores, áreas externas) é compartilhado e tratado como uma unidade de áreas comuns.

Hoje o sistema cuida do cadastro, dos quartos, dos avisos e de uma cobrança manual. O objetivo é que ele passe a ser a fonte única sobre quem mora, quem pagou, quem pode entrar e quem pode usar a rede.

## 2. Objetivo

1. Pagamento, cadastro, visitas e infrações mudam o banco; a rede e o controle de acesso só aplicam o que o sistema publica.
2. Uma fatura por unidade por mês, com PIX, em nome do principal, com todos os itens discriminados.
3. Nenhuma escrita sensível passa pelo navegador sem regra de papel.
4. O aceite do regulamento prova qual texto a pessoa leu.

Resultados esperados: inadimplência visível no mesmo dia; internet suspensa e liberada sem ação manual; multas com evidência; zero planilha para fechar o mês.

## 3. Escopo e não escopo

**Dentro:** permissões do banco; unidades e papéis; cobrança pelo Asaas; listas e portal para a rede; visitantes e visitas; biometria e rotas do agente local; câmeras, ocorrências e multas; regulamento versionado; limpeza; consumo de energia, água e limpeza como itens da fatura.

**Fora (documentado em outro lugar):**
- Rede OpenWrt, VLANs, APs, roteador e balanceamento fibra + Starlink: Claude Doc "Projeto da Rede: Fibra + Starlink" (https://claude.ai/artifact/1WmzFEMQBDGRLVt3JcvVsg).
- Projetos IoT (medidores, caixas de nível, no-break, irrigação, acesso facial): `iot/` e `iot/CONSOLIDACAO-REDE-SISTEMA.md`. Este PRD só define o que o sistema recebe e cobra.
- Medição por unidade, tarifas e fechamento: `iot/_comum/medicao-por-unidade.md`. Não duplicado aqui.
- PABX e porteiro (rede telefônica separada), software do gravador (Frigate), escolha do terminal e do switch PoE.
- Softphone: sai do sistema (seção 9, M9).

## 4. Atores

| Ator | O que faz |
|---|---|
| Administrador | Aprova candidatos e segundos moradores; define valores e tarifas; suspende e bloqueia; abre ocorrências e decide contestações; revisa faturas antes da emissão |
| Residente principal | Responsável pela unidade e pela fatura; convida o segundo morador; cadastra até 2 visitantes e agenda visitas; libera os próprios aparelhos |
| Segundo morador | Libera os próprios aparelhos; vê as próprias ocorrências; vê a fatura; não cadastra visitantes |
| Visitante | Sem login. Tem foto e documento cadastrados pelo principal; usa a rede de visitantes com o código da visita |
| Candidato | Preenche cadastro, aceita as regras, envia documento e foto; sem acesso |
| Asaas | Recebe clientes e cobranças; avisa pagamento e vencimento por webhook |
| Roteador OpenWrt | Busca listas a cada minuto; envia telemetria e alertas |
| Agente local | Serviço no servidor de segurança: leva ao sistema leituras, entradas, presença e imagens, e busca pessoas e comandos. Só faz conexões de saída |

## 5. Ciclo de vida do morador

`Candidato` → (admin aprova) → `Aguardando pagamento` → (fatura de entrada paga) → `Ativo` → `Suspenso` (atraso além da carência) ↔ `Ativo` (pagou) → `Saída avisada` (mínimo 30 dias) → `Saiu`. `Bloqueado` é decisão do administrador a qualquer momento.

Regras que dependem do estado:
- Só `Ativo` tem internet, aparelhos e biometria liberados.
- `Suspenso` vê apenas o portal com o PIX e mantém a entrada na casa.
- A unidade herda o estado do principal para a cobrança.
- Mapeamento para o banco atual: `status` (Candidato, Ativo, Inativo, Saiu), `habilitado`, `motivo_bloqueio` e `internet_active` continuam; o estado de rede (ativo, suspenso, bloqueado) é derivado delas, sem coluna nova `status_rede` até a fase de rede (pendência P-9).

## 6. Modelo de dados

Decisões já tomadas:
- A unidade **é** `rooms` (fora `is_common_area`). Não existe tabela `units`.
- O papel é `residents.unit_role` (`principal` | `segundo`). Não existe `papel`, nem `room_titulares`, nem `rooms.titular_resident_id`.
- Preço da unidade: `rooms.price_one` e `rooms.price_two`.
- A fatura usa `room_id`, não `unit_id`.
- O schema em uso é `public` no navegador. Pendência P-1 fecha se `custom_moronavila` é abandonado ou espelhado.
- O aceite do regulamento fica em `rule_acceptances` (uma linha por morador e versão). `residents` não ganha `regulamento_versao`.
- Placas IoT ficam em `iot_devices`, não em `devices`.

### Já existe (migração base e fase 1)
`rooms`, `residents` (inclui `unit_role`), `devices`, `furniture`, `room_media`, `payments`, `maintenance_requests`, `complaints`, `notices`, `notice_comments`, `calendar_events`, `calendar_event_residents`, `laundry_schedules`, `property_description`, `rental_conditions`, `resident_messages`, `rules`, `rule_acceptances`, view `residents_directory`, e (só em `custom_moronavila`) `audit_logs`, `entities`, `records`, `files`, `settings`, `events`.

### A criar
| Tabela | Campos principais |
|---|---|
| `invoices` | `room_id`, `competencia` (mês), `total`, `vencimento`, `asaas_payment_id` (único), `pix_copia_cola`, `situacao` (rascunho, emitida, paga, vencida, cancelada), `emitida_em` |
| `invoice_items` | `invoice_id`, `tipo`, `descricao`, `valor`, `resident_id`, `incident_id`, `utility_closing_id`, `quantidade`, `leitura_inicial`, `leitura_final`, `tarifa` |
| `residents` (alterar) | `asaas_customer_id`, `data_saida`, `data_aviso_saida`, `autocadastro_rede`, `id_terminal`, `foto_rosto_path`, `biometria_autorizada_em` |
| `rooms` (alterar) | `ramal`; manter `price_one`/`price_two`; `cleaning_fee` passa a ser o valor por pessoa |
| `resident_invites` | `room_id`, `convidado_por`, `email`, `token`, `validade`, `situacao` |
| `visitors` | `room_id`, `cadastrado_por`, `nome`, `documento`, `telefone`, `foto_rosto_path`, `id_terminal`, `situacao` |
| `visits` | `visitor_id`, `room_id`, `data`, `codigo_wifi`; única por unidade, visitante e data |
| `devices` (alterar) | `visitor_id` (exatamente um entre `resident_id` e `visitor_id`), tipos Tablet e TV e Console, `origem`, `bytes_mes`, `ultimo_contato`; CHECK de tipo ampliado |
| `network_sessions` | `device_id`, `mac`, `ip`, `vlan`, `inicio`, `fim` |
| `webhook_events` | `provedor`, `event_id` (único), `payload`, `processado_em` (idempotência) |
| `incidents` | `room_id`, `autor` (morador ou visitante), `regra`, `descricao`, `valor`, `situacao` (aberta, contestada, confirmada, cancelada), `prazo_contestacao`, `contestacao`, `decisao` |
| `incident_evidence` | `incident_id`, `tipo`, `caminho` (bucket privado), `camera`, `horario` |
| `security_areas`, `access_events`, `presence_events` | como no PRD de origem |
| `rule_acceptance_items` (opcional) | aceite por regra dentro de uma versão |
| `utility_tariffs`, `utility_closings`, `iot_devices`, `iot_meter_points`, `iot_readings`, `iot_consumo_diario` | definidas em `iot/_comum/medicao-por-unidade.md` |

`invoice_items.tipo`: `aluguel`, `ajuste`, `multa`, `dano`, `caucao`, `energia`, `agua`, `rateio_areas`, `limpeza`. A taxa de limpeza é um item por pessoa ativa na unidade (valor × residentes), mês inteiro, sem proporcional na entrada. Energia e água das áreas compartilhadas são rateadas por quarto ocupado.

`payments` continua como histórico das cobranças manuais e é lida só por telas antigas; cobranças novas usam `invoices`. As colunas de PIX que a rota atual usa (`external_id`, `pix_qr_code`, `pix_copy_paste`, `expiration_date`, `description`) precisam de migração (US-014).

Restrições no banco: até 2 moradores ativos e 1 principal por unidade (já existe); até 2 visitantes ativos por unidade; visitas conforme P-4; até 3 aparelhos por morador; MAC de morador fora da lista de visitantes; `webhook_events.event_id` único.

## 7. Requisitos funcionais por módulo

Numeração `RF` mantém a do PRD de origem para rastrear. Estado em 01/12/2026: **feito**, **parcial**, **falta**.

### M1. Segurança e permissões
| RF | Requisito | Aceite | Estado |
|---|---|---|---|
| RF-01 | Políticas por papel em todas as tabelas | Com a chave pública e login de morador, alterar `internet_active`, `habilitado`, `role` ou status de aparelho de outra pessoa falha | Feito no arquivo da fase 1; aplicação em produção não verificada (US-025) |
| RF-02 | Escritas sensíveis só pelo servidor ou admin, com registro | Toda mudança de rede ou cobrança passa por rota do servidor e grava `audit_logs` | Parcial: triggers prontos; `audit_logs` sem uso |
| RF-03 | MAC único | Cadastrar MAC repetido retorna erro claro | Feito |

### M2. Unidades e papéis
| RF | Requisito | Aceite | Estado |
|---|---|---|---|
| RF-10 | Unidades com tipo, preço para 1 e para 2, ramal | Os 4 tipos do site com os valores atuais | Parcial: faltam ramal e conferência dos valores |
| RF-11 | Morador ligado a uma unidade com papel | Nunca mais de 2 ativos nem 2 principais | Feito (trigger) |
| RF-12 | Convite do segundo morador pelo principal | Link, cadastro, aceite e foto; fica aguardando o admin | Falta |
| RF-13 | Troca de principal na saída | O segundo vira principal e o cliente do Asaas muda | Falta |
| RF-14 | Datas de entrada e saída | Aviso de saída exige 30 dias | Falta (só `entry_date`) |

### M3. Cobrança (Asaas)
| RF | Requisito | Aceite | Estado |
|---|---|---|---|
| RF-20 | Cliente no Asaas na aprovação do principal | `asaas_customer_id` preenchido (`cus_...`) | Falta |
| RF-21 | Fatura de entrada: caução mais mês corrente | Acesso só ativa quando paga | Falta |
| RF-22 | Fatura mensal por unidade, dia 1, vencimento no 5º dia útil, em nome do principal | Uma cobrança no Asaas, com PIX e itens | Falta |
| RF-23 | Valor conforme o número de moradores ativos | 2 moradores no dia 1 sai com `price_two` | Falta |
| RF-24 | Entrada do segundo no meio do mês: diferença proporcional, mínimo 15 dias, na fatura seguinte | Individual, entrada dia 25 de mês de 30 dias: ajuste de R$ 150 (exemplo do PRD de origem; conferir com `price_two`) | Falta |
| RF-25 | Saída: mês da saída cheio, sem devolução; valor de 1 a partir do mês seguinte | Fatura seguinte com `price_one` | Falta |
| RF-26 | Multas confirmadas entram como itens | Cada item mostra regra, data, valor, link para imagens | Falta |
| RF-27 | Webhook de pagamento renova a internet da unidade | Aparelhos voltam em até 1 minuto | Falta |
| RF-28 | Vencimento e carência suspendem a internet | Aparelhos vão para suspensos; o morador vê o portal com PIX | Falta (P-2) |
| RF-29 | Webhook idempotente, autenticado, em tempo constante | Evento repetido não duplica efeito | Falta |
| RF-90 | Energia, água, rateio das áreas e limpeza por pessoa viram itens da fatura | Itens com leitura inicial, final e tarifa; revisão do admin antes da emissão | Falta |

### M4. Rede
| RF | Requisito | Aceite | Estado |
|---|---|---|---|
| RF-30 | Listas liberados, suspensos, bloqueados e visitantes, com token e linha `# fim` | O roteador aplica as quatro sem erro | Falta |
| RF-31 | Autocadastro de aparelho por link assinado (HMAC, 10 minutos) | Link expirado ou adulterado é recusado | Falta |
| RF-32 | Limite de 3 aparelhos por morador | O 4º é recusado | Falta |
| RF-33 | Chave de autocadastro por morador | Com a chave desligada o portal recusa | Falta |
| RF-34 | Bloqueio de aparelho e morador pelo admin | Perde a internet em até 1 minuto | Falta |
| RF-35 | Telemetria a cada 5 minutos | `ip_address`, `bytes_mes`, `ultimo_contato` preenchidos | Falta |
| RF-36 | Alertas de queda e retorno de link | E-mail ao admin em até 2 minutos | Falta |

### M5. Visitantes e visitas
| RF | Requisito | Aceite | Estado |
|---|---|---|---|
| RF-40 | Cadastro de visitante pelo principal | No máximo 2 ativos por unidade | Falta |
| RF-41 | Agenda de visitas | Máximo conforme P-4; um visitante por dia | Falta |
| RF-42 | Código de visita para o Wi-Fi, válido só no dia | O portal da VLAN 50 libera até o fim do dia | Falta |
| RF-43 | Aparelho de morador nunca entra na lista de visitantes | Tentativa retorna erro | Falta |
| RF-44 | Visitante fora do dia agendado: **alerta e multa** (a fechadura abre pela tag, ver consolidação 3.1) | Evento registrado e aviso ao admin e ao principal | Falta; substitui o RF-44 do PRD de origem |

### M6. Biometria e acesso
| RF | Requisito | Aceite | Estado |
|---|---|---|---|
| RF-50 | Foto do rosto no app com guia e verificação de qualidade | Foto frontal, sem óculos escuros nem boné | Falta |
| RF-51 | Foto em bucket privado | Só agente (token) e admin | Falta |
| RF-52 | Lista de pessoas para o agente (moradores ativos e visitantes do dia) | O agente cadastra, atualiza e remove | Falta |
| RF-53 | Entradas e saídas recebidas do agente | Tela do admin por dia | Falta |
| RF-54 | Remoção da biometria na saída | Foto some do armazenamento e do terminal | Falta |

### M7. Câmeras, ocorrências e multas
| RF | Requisito | Aceite | Estado |
|---|---|---|---|
| RF-60 | Presença por área recebida do agente | Linha do tempo por área e pessoa | Falta |
| RF-61 | Alerta de pessoa não identificada | Notificação com imagem | Falta |
| RF-62 | Ocorrência aberta pelo admin com imagens e vídeo | Evidência em bucket privado | Falta |
| RF-63 | Aviso e prazo de contestação | O morador contesta pelo app (prazo em P-3) | Falta |
| RF-64 | Multa confirmada vira item da próxima fatura | Infração de visitante cai na unidade que o recebeu | Falta |
| RF-65 | Registro de quem viu cada imagem | Cada abertura gera linha em `audit_logs` | Falta |

### M8. Regulamento e aceite
| RF | Requisito | Aceite | Estado |
|---|---|---|---|
| RF-70 | Regulamento versionado servido pelo sistema | A tela de aceite lê o texto de `rules` | Parcial: tabela e rota prontas; texto ainda fixo no componente e tabela vazia |
| RF-71 | Aceite de cada regra e da declaração, com versão e data | Consulta mostra versão e data por morador | Parcial: versão, hash, IP e data gravados; por regra, não |
| RF-72 | Nova versão pede novo aceite no próximo login | Sem aceite da vigente, o morador vê a tela de aceite antes do painel | Falta |
| RF-73 | Senha com no mínimo 8 caracteres | Cadastro recusa menos | Feito no servidor |

### M9. Limpeza
| RF | Requisito | Aceite | Estado |
|---|---|---|---|
| RF-80 | Remover `/mac`, link da porta 4000 e formulário de digitar MAC | Tela Internet sem eles | Parcial: `/mac` removida; formulário vira autocadastro na fase de rede |
| RF-81 | Remover o softphone e `/api/softphone/*`; ramal vira informação | Nenhuma rota entrega senha SIP | Falta |
| RF-82 | Tirar a chave PIX pessoal | Todo pagamento é por fatura | Falta |
| RF-83 | Corrigir acentos quebrados | Nenhum "Ã" visível | Feito (nenhum encontrado em `src/` e no servidor) |
| RF-84 | Exportar aparelhos em CSV | Morador, aparelho, MAC, situação, último contato | Parcial: existe sem o último contato |

## 8. API e rotinas (resumo)

Rotas novas no `mac-server`, todas com a autenticação do PRD de origem: `/api/network/*` (token do roteador), `/api/units/:id/convites`, `/api/visitors`, `/api/visits`, `/api/biometria/foto`, `/api/seguranca/*` e `/api/iot/leituras` (token do agente), `/api/incidents/*`, `/api/invoices/*`, e a alteração de `/api/payments/webhook`. Rotinas: gerar faturas (dia 1), carência e suspensão (diária), contestações (diária), saídas do dia, expirar visitas, expurgo, fechamento de consumo (meia-noite do último dia do mês). Contratos detalhados são escritos em cada story.

Telas: Minha unidade, Internet (morador e admin), Faturas, Ocorrências, Aceite do regulamento, Unidades e cobrança (admin), Segurança (admin), Rede (admin), Consumo (morador e admin).

## 9. Requisitos não funcionais

| Tema | Requisito |
|---|---|
| Segredos | Tokens e chaves só no ambiente do servidor (`SUPABASE_SERVICE_ROLE_KEY`, `ASAAS_API_KEY`, `ASAAS_WEBHOOK_SECRET`, `NETWORK_SYNC_TOKEN`, `NETWORK_PORTAL_KEY`, `SECURITY_AGENT_TOKEN`, `IOT_AGENT_TOKEN`). Nunca com prefixo `VITE_`. Comparação em tempo constante |
| Idempotência | Webhooks e eventos do agente têm id único; repetição não duplica (`webhook_events`) |
| Auditoria | Mudança de estado de rede, cobrança, biometria e ocorrência, e toda abertura de imagem, grava em `audit_logs` com autor e hora |
| Armazenamento | Rosto e evidências em bucket privado, URL assinada de curta duração |
| Falha segura | Lista incompleta nunca libera todos; o roteador mantém a última lista válida |
| Tempo de efeito | Estado de rede vale em até 1 minuto |
| Desempenho | Listas respondem em menos de 1 s com 100 moradores e 300 aparelhos |
| Conexões | Roteador e agente só fazem conexões de saída |
| Testes | Automáticos para cálculo da fatura, limites de unidade e visitas, geração das listas e webhook |
| Codificação | UTF-8, sem acentos quebrados |
| Migrações | Um arquivo por mudança, idempotente, com rollback anotado; nada de `.sql` solto na raiz |

## 10. Critérios de aceite do conjunto

1. Com a chave pública e um login de morador, nenhuma escrita sensível passa (teste automatizado).
2. Do dia 1 ao pagamento: uma fatura por unidade, com itens, PIX e baixa pelo webhook, sem intervenção manual.
3. Pagar libera os aparelhos em até 1 minuto; atrasar além da carência os suspende.
4. Ninguém aceita regulamento sem a versão vigente gravada; trocar a versão força novo aceite.
5. Cada multa na fatura tem regra, data e imagem ligadas.
6. Fechar o mês com energia, água, rateio e limpeza por pessoa gera os itens corretos para uma unidade de teste com 2 moradores.

## 11. Dependências

- Conta Asaas com chave de API de produção e webhook configurado.
- Texto final do regulamento (P-5) antes de publicar a versão 2.
- Roteador OpenWrt com o script de sincronização (projeto da rede, etapas iniciais) para o S-3.
- Switch PoE, servidor local e agente para S-5, S-6 e S-8 (`iot/CONSOLIDACAO-REDE-SISTEMA.md`, seção 2).
- Aplicação da migração de fase 1 no banco de produção, com o diagnóstico antes.

## 12. Pendências abertas

| Id | Pendência | Observação |
|---|---|---|
| P-1 | Schema definitivo (`public` ou `custom_moronavila`) e destino de `audit_logs` | O diagnóstico da fase 1 responde; bloqueia US-025 e US-026 |
| P-2 | Dias de carência até suspender a internet | Sem valor |
| P-3 | Prazo de contestação de multa | Sem valor |
| P-4 | Regra de visitas: PRD e site dizem 2 dias por semana por unidade; `docs/regulamento-moronavila.md` diz pernoite até 2 noites por semana e 2 visitantes fixos | Decidir qual vira regra de banco |
| P-5 | Texto único do regulamento (site com 12 regras, repo com 11 seções, PRD de origem com 15) | Vale o site; confirmar valores e o que fica do arquivo do repo (silêncio 22h, pets, luz e água a partir de jan/2027) |
| P-6 | Multa e juros por atraso da fatura | |
| P-7 | Multas por roteador, compartilhamento, e por abrir a porta a pessoa não cadastrada | |
| P-8 | Limite de dB do silêncio; prazos de guarda de imagens, eventos e conexões | |
| P-9 | Estado de rede: derivar de `status`/`habilitado`/`internet_active` ou criar `status_rede` | |
| P-10 | Valor da taxa de limpeza por pessoa e como o simulador do site passa a mostrá-la (hoje "por unidade") | `rooms.cleaning_fee` e `residents.cleaning_fee` já existem |
| P-11 | Modelo do terminal facial e do switch PoE | Fora deste repositório |
| P-12 | Horário em que o visitante pode entrar nos dias agendados | |

## 13. Riscos

| Risco | Mitigação |
|---|---|
| Aplicar o RLS quebra telas que escrevem direto no banco | Mapear as escritas de `src/lib/database.ts` e mover as sensíveis para o servidor na mesma entrega |
| Dois schemas com políticas diferentes | Fechar P-1 antes de qualquer migração nova; aplicar a migração de fase 1 nos dois se ambos tiverem dados |
| Pagamento por fora da fatura (chave pessoal) | Remover a chave do site e avisar; baixa manual pelo admin como exceção auditada |
| Foto de baixa qualidade | Verificação na captura e recadastro no terminal |
| MAC aleatório dos celulares | Portal pede endereço fixo; o morador libera de novo sozinho |
| Regulamento mudar depois das primeiras multas | Aceite por versão com hash; multa só vale para regra da versão aceita |
