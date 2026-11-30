# Medição por unidade (energia e água)

Status: rascunho (relato em 30/11/2026; alinhado ao PRD do sistema e ao projeto da rede na mesma noite, ver `../CONSOLIDACAO-REDE-SISTEMA.md`)

Vale para `energia/` e `agua-consumo/`. Os sensores e as placas são diferentes, mas a forma de falar com o MoronaVila é a mesma.

## Finalidade
Contar o consumo individual de cada residente, de água e de energia, e gerar no fim do mês uma fatura para ele. O residente acompanha o próprio consumo pelo aplicativo durante o mês.

Regra de base (30/11/2026): **a conta é do residente principal do quarto.** É o mesmo papel que o sistema já tem (`residents.unit_role = 'principal'`, criado na migração de fase 1) e que paga o aluguel. Ele responde por tudo: aluguel, consumo do quarto e a parcela das áreas compartilhadas. Se moram duas pessoas, uma delas é a principal. O sistema não controla nem divide valores entre quem mora no mesmo quarto; isso fica entre eles.

## Modelo de dados
O medidor mede um **ponto** (um circuito elétrico ou um ramal de água). O ponto pertence a uma **unidade**, que é um registro de `rooms` no schema em uso (definido pelo diagnóstico da fase 1: `public` ou `custom_moronavila`) (`is_common_area = true` para cozinha e outras áreas comuns). Os residentes chegam à unidade por `residents.room_id`.

```
medidor (placa) ─► ponto de medição ─► unidade (rooms) ─► residentes (residents.room_id)
```

Um medidor pode ter vários pontos (ver "Onde instalar"), e uma unidade pode ter mais de um ponto (ex.: quarto com dois circuitos).

Tabelas novas, no schema em uso (definido pelo diagnóstico da fase 1: `public` ou `custom_moronavila`). O nome `devices` já está em uso para celulares e computadores dos residentes, por isso o prefixo `iot_`:

- `iot_devices`: cada placa instalada (`id`, `tipo` energia/agua, `mac`, `firmware`, `ultimo_contato`, `status`).
- `iot_meter_points`: cada ponto (`id`, `device_id`, `canal`, `room_id`, `grandeza` kwh/litros, `ativo_desde`, `ativo_ate`).
- `iot_readings`: leitura acumulada (`point_id`, `lido_em`, `valor_acumulado`, `extra` jsonb com tensão, corrente, vazão etc.).
- `iot_consumo_diario`: consolidação por dia e por ponto (view materializada ou tabela preenchida por job).
- `utility_tariffs`: tarifa vigente de cada serviço (`servico` energia/agua, `valor` R$/kWh ou R$/m³, `vigente_desde`, `cadastrado_por`). A cobrança usa sempre a mais recente.
- `utility_closings`: fechamento mensal por ponto (`point_id`, `competencia`, `leitura_inicial`, `leitura_final`, `consumo`, `estimado` sim/não, `tarifa_id`).
- Cobrança: **sem tabela de fatura própria.** O consumo entra como itens da fatura mensal da unidade que o PRD já define (`invoices` e `invoice_items`), com três tipos novos em `invoice_items.tipo`: `energia`, `agua` e `rateio_areas`. Cada item guarda a referência ao fechamento e à tarifa usada (`utility_closing_id`, leitura inicial, final, consumo, tarifa).
- Quem é o principal em cada data sai do próprio cadastro (`residents.unit_role`, `entry_date` e a data de saída prevista no PRD). Trocas de principal ficam registradas em `audit_logs`, sem tabela nova.

## Como o medidor envia
- O dispositivo manda sempre o **total acumulado** (kWh desde a instalação, litros desde a instalação), nunca "quanto gastou desde a última vez". Se uma mensagem se perder, a próxima corrige sozinha.
- Envio a cada 5 minutos, mais um envio imediato quando ligar e quando voltar a rede.
- O total fica gravado na memória da placa a cada envio e sobrevive a queda de energia.
- Sem rede, a placa guarda até 7 dias de leituras e reenvia depois.
- Tópico: `moronavila/<energia|agua-consumo>/<id>/telemetria`, com um item por canal:

```json
{"canais": [{"canal": 1, "acumulado": 1234.567}, {"canal": 2, "acumulado": 88.120}], "ts": "2026-11-30T21:05:00-03:00"}
```

## Cobrança
- Consumo do mês = acumulado no último dia do mês − acumulado no último dia do mês anterior, por ponto, somado por unidade.
- Valor = consumo × tarifa vigente (ver "Decisões").
- Quarto: todo o consumo vai para o residente principal do quarto.
- Áreas compartilhadas: rateio igual por quarto ocupado (ver "Decisões").
- O fechamento do mês gera **itens na fatura mensal da unidade** (a mesma do aluguel, no Asaas, em nome do principal):
  - energia (kWh, leitura inicial, leitura final, tarifa, valor), água (litros, leituras, tarifa, valor) e a parcela das áreas compartilhadas;
  - aparecem no app junto com aluguel, ajustes e multas, e são pagos no mesmo PIX;
  - o fechamento é automático, à meia-noite do último dia do mês, e entra na fatura gerada no dia 1 (vencimento no 5º dia útil, como o aluguel); o administrador pode revisar os itens antes da emissão; depois de emitida, a fatura não muda (correções viram ajuste no mês seguinte).
- Troca de principal no meio do mês (por exemplo, o principal sai e o segundo residente vira principal): o consumo do quarto é dividido pelas leituras acumuladas na data da troca.
- Contrato de locação precisa prever o rateio por medição interna. Os medidores não são aferidos pelo Inmetro; o valor é rateio de custo, não revenda de energia ou água.

## O que o residente vê no aplicativo
- Consumo do mês atual em kWh e litros, e o valor estimado em R$.
- Gráfico por dia do mês e comparação com o mês anterior.
- Histórico dos fechamentos.
- Aviso de consumo fora do normal (ex.: água correndo de madrugada, que pode ser vazamento).

O administrador vê o mesmo por unidade, mais o estado de cada medidor (online, sem contato há X horas).

## Antifraude e manutenção
- Medidor sem contato por mais de 1 hora gera alerta para o administrador.
- Total acumulado que diminui (troca de placa, reset) é tratado como novo ponto de partida, nunca como consumo negativo.
- Medidores instalados em local fechado (quadro, caixa de registro), sem acesso do residente.

## Onde instalar
O local exato ainda não está fechado (30/11/2026). Em princípio cada medidor fica perto da unidade que ele mede. Energia e água são aparelhos separados e podem ficar em lugares diferentes: a energia pode ir para o quadro elétrico, e a água para o barrilete.

Para não depender dessa decisão, cada serviço tem **uma placa modular de 1 a 8 canais**:
- a mesma PCB serve instalada junto a um quarto (1 canal montado) ou centralizada no quadro/barrilete (até 8 canais);
- energia: até 8 PZEM-016 no mesmo barramento RS485, cada um com seu endereço;
- água: até 8 entradas de pulso isoladas, uma por hidrômetro;
- os canais não montados ficam vazios na placa, sem custo de componente.

**Água (30/11/2026):** os hidrômetros ficam nas saídas das 8 caixas de serviço do 3º andar (a nona, a caixa R, é reserva e não abastece unidade), uma saída por unidade. A placa de água fica lá, centralizada (2 placas de 8 canais para 13 unidades). O nível das caixas é lido pela placa de bombas de `caixas-nivel/`, não pela placa de água.

Cuidados por local:
- Quadro elétrico: invólucro em trilho DIN ou caixa fechada ao lado do quadro, fusível na entrada, isolação entre a rede e a lógica.
- Barrilete: costuma ficar no telhado ou em área técnica. Conferir sinal de Wi-Fi e tomada no local, e usar caixa com proteção contra umidade (IP54). Cabo do hidrômetro até a placa pode ter vários metros (pulso de contato seco aguenta bem).

## Rede e acesso pela internet
Revisado na consolidação com o projeto da rede (30/11/2026). Os medidores ficam na **VLAN 40** da casa, que não tem saída para a internet: só o servidor local de segurança sai, e só para o domínio do sistema.

```
medidor (VLAN 40) ──MQTT──► broker no servidor local de segurança ──► agente local ──HTTPS──► sistema na VPS ──► Supabase ──► aplicativo
```

- O medidor só fala com o broker local, por MQTT na porta 1883 com usuário e senha próprios (sem TLS dentro da VLAN 40). O broker e o agente local rodam no servidor de segurança previsto no projeto da rede (mini PC no banco de baterias).
- O agente local repassa as leituras ao sistema (rota sugerida `POST /api/iot/leituras`, com `IOT_AGENT_TOKEN`, no mesmo padrão das rotas `/api/seguranca/*` do PRD).
- Ninguém abre porta no roteador; o agente só faz conexões de saída.
- Comandos do sistema (OTA, reinício) chegam pelo agente, que consulta o sistema a cada ~30 s e publica no tópico `cmd` da placa. O firmware é servido pelo servidor local.
- Se a internet cair, o agente local guarda as leituras (sessão persistente com QoS 1 e fila própria em disco) e envia quando ela voltar. Se o servidor local cair, cada medidor guarda até 7 dias. Como o envio é sempre do total acumulado, não se perde consumo.
- As placas ficam registradas em `iot_devices`. A lista branca de MAC do roteador só controla a internet, que a VLAN 40 não tem; o cadastro em `devices` como "Infraestrutura" só será preciso se isso mudar (ver consolidação, linha "Controle por MAC").
- Wi-Fi: o SSID de IoT (`CAMERAS`, VLAN 40, 2,4 GHz) hoje só existe no AP Positivo 2 (área externa). Para medidores no quadro elétrico e no 3º andar, ligar o mesmo SSID no AP Positivo 1 ou conferir a cobertura.

## Acesso direto ao sensor pelo Wi-Fi
Requisito do usuário (30/11/2026): cada sensor, de água ou de energia, tem Wi-Fi próprio e pode ser acessado diretamente.
- Cada placa é um ESP32 com Wi-Fi. Não há gateway nem hub no meio.
- Primeira instalação: se a placa não conhece nenhuma rede, ela cria um Wi-Fi próprio (`MoronaVila-medidor-XXXX`). Pelo celular, abre-se uma página para escolher a rede da casa e dar nome ao ponto.
- Na rede da casa, cada placa tem uma página própria (nome fixo no DNS do roteador, por exemplo `http://medidor-energia-1.casa`, aberta a partir da rede de administração), protegida por senha, com: leitura atual e total acumulado de cada canal, intensidade do sinal Wi-Fi, último envio ao sistema, versão do firmware e botão de reiniciar.
- De fora da casa, o acesso é pelo sistema MoronaVila (VPS), que mostra os mesmos dados. A página própria de cada placa só abre de dentro da rede de administração (VLAN 10).
- A página local também tem uma API simples (`/api/leituras` em JSON), útil para testes e para outros sistemas.

## Decisões (30/11/2026)

**Unidades medidas.** Existem dois tipos de unidade:
- **Quarto:** tudo o que fica dentro do quarto, incluindo o banheiro do quarto, é medido individualmente e cobrado do residente principal.
- **Áreas compartilhadas:** uma unidade única que reúne tudo o que qualquer pessoa da casa pode usar: cozinha, sala, dependências externas, lavanderia, corredores. Ela tem medidor próprio de energia e de água, que mede só essas áreas.

**Tamanho da primeira fase (30/11/2026):** 12 quartos, todos com chuveiro elétrico e banheiro, mais a unidade "Áreas compartilhadas". São 13 unidades em energia e 13 em água.

| Serviço | Pontos | Placas se ficar junto a cada unidade | Placas se centralizar |
|---|---|---|---|
| Energia | 12 quartos (1 ou 2 circuitos cada, conforme o chuveiro) + áreas compartilhadas (1 a 3 circuitos) | 13 placas de 1 a 2 canais | 2 a 4 placas de 8 canais no quadro |
| Água | 12 hidrômetros de quarto + 1 a 3 das áreas compartilhadas | 13 placas de 1 canal | 2 placas de 8 canais no barrilete |

Ainda não se sabe se o chuveiro de cada quarto tem circuito próprio no quadro. Se tiver, o quarto vira 2 canais de energia somados na mesma unidade. O chuveiro de 127 V puxa até cerca de 45 A, dentro da faixa do medidor (100 A).

No banco, "Áreas compartilhadas" é um registro em `rooms` com `is_common_area = true`. Se a energia ou a água das áreas compartilhadas sair por mais de um circuito ou ramal, cada um vira um canal da placa e todos são somados nessa mesma unidade.

**Rede elétrica.** Primeira versão para 127 V monofásico. Os chuveiros elétricos podem passar para 220 V bifásico depois. O PZEM-016 mede de 80 a 260 V, então o mesmo medidor atende os dois casos; no 220 V bifásico a tensão é ligada entre as duas fases e o TC passa por uma delas.

**Tarifa.** Parâmetro cadastrado pelo administrador no módulo financeiro: R$/kWh da conta mais recente da concessionária de energia e R$/m³ da conta mais recente da concessionária de água. O fechamento do mês usa a tarifa vigente naquele momento e a grava no fechamento, então mudar a tarifa depois não altera meses já faturados.

**Quem paga o quarto.** Os quartos são individuais e cada um tem um residente principal, o mesmo que paga o aluguel. Todo o consumo do quarto vai para a fatura dele, mesmo que mais pessoas morem ali. Não existe controle financeiro por pessoa dentro do quarto, nem agora nem como plano futuro.

**Tudo da unidade vai para o principal (confirmado após a consolidação).** Todas as unidades são individuais, com um residente principal que recebe todas as cobranças: aluguel, multas, energia, água e taxa de limpeza. Se morarem duas pessoas, as cobranças das duas vão para o principal.

**Taxa de limpeza por pessoa.** A taxa de limpeza cobre as áreas compartilhadas e passa a ser cobrada **por pessoa cadastrada na unidade**: unidade com 2 residentes paga 2 taxas, ambas na fatura do principal. Item `limpeza` em `invoice_items`, um por pessoa. Quem entra no meio do mês paga a taxa do mês inteiro, sem proporcional. (A energia e a água das áreas compartilhadas continuam rateadas por quarto ocupado.)

**Áreas compartilhadas.** O consumo da unidade "Áreas compartilhadas" é rateado igualmente **por quarto ocupado** no mês (decidido e confirmado em 30/11/2026), não por pessoa. Cada quarto ocupado recebe uma parcela igual, independentemente de quantas pessoas morem nele, e essa parcela vai para a fatura do residente principal do quarto. Quarto ocupado só parte do mês paga proporcional aos dias ocupados. Quarto vago ou bloqueado para reforma (`is_blocked_for_repairs`) não entra no rateio.

Exemplo: áreas compartilhadas gastaram 300 kWh no mês e havia 10 quartos ocupados o mês inteiro → 30 kWh na fatura de cada unidade.

**Fechamento no último dia do mês (decidido pelo usuário após a consolidação de 30/11/2026).** A cobrança é do consumo efetivo de cada unidade e **não depende mais da data de leitura da concessionária**:
- O mês de consumo vai do dia 1 ao último dia do mês, sempre.
- À meia-noite do último dia do mês (23:59:59, horário de Brasília), o sistema registra o total acumulado de cada ponto. A diferença para o registro do mês anterior é o consumo do mês.
- Se não houver leitura exatamente nesse horário (placa sem rede, por exemplo), o sistema usa a última leitura antes e a primeira depois e calcula o valor proporcional àquele horário, marcando o fechamento como **estimado** para o administrador ver.
- Valor = consumo do mês × tarifa vigente (a última cadastrada a partir da conta da concessionária).
- O consumo de novembro entra na fatura da unidade gerada em 1º de dezembro, com vencimento no 5º dia útil, junto com o aluguel, as multas e a taxa de limpeza. Uma fatura e um PIX por unidade.
- A conta da concessionária passa a servir só para atualizar a tarifa. A diferença entre o que a concessionária cobra da casa e a soma cobrada das unidades (perdas, áreas não medidas, diferença de datas) fica com a administração e pode ser acompanhada num relatório.

**Residente principal no banco.** Já existe: `residents.unit_role` (`principal` ou `segundo`), da migração `20261125_fase1_01_seguranca_unidades_regulamento.sql`. Nada novo a criar para isso.

## Perguntas em aberto
1. Local de cada medidor (quadro, barrilete ou junto ao quarto). Não trava o projeto da placa, que é modular; define só a quantidade de placas e o invólucro.
