# Backlog: medidor de consumo de água (rev. A)

Base: [PRD.md](PRD.md) e [pendencias.md](pendencias.md) (a numeração entre parênteses é a de lá). Status: `todo`, `doing`, `done`, `blocked`. Nas stories concluídas, o commit está em `SHA`.

## S-1 Projeto e circuito

### US-01 Circuito em SKiDL
- Descrição: placa com ESP32-C3, 8 entradas de sensor, USB-C e borne de 5 V, carregador, bateria 18650 e regulador, gerando a netlist.
- Aceite: ERC do SKiDL com 0 erros e 0 avisos.
- Dependências: nenhuma.
- Status: done. `0d9ad8f`

### US-02 Pinos não usados como NC e limitação do esquemático
- Descrição: marcar pinos sem uso como NC e documentar que o esquemático gerado não serve.
- Aceite: netlist sem avisos de pino; limitação registrada.
- Dependências: US-01.
- Status: done. `7635c8d`

### US-03 Entradas ópticas TCRT5000 na placa
- Descrição: 8 entradas de 3 vias (3V3, GND, sinal), polyfuse por grupo de 4, regulador AP7361C-33E de 1 A, placa de 112 x 80 mm.
- Aceite: circuito e placa regenerados; regulador sem ultrapassar o limite (240 mA contínuos, 510 mA de pico).
- Dependências: US-01.
- Status: done. `70f5045`

### US-04 Limitar corrente e proteger o trilho dos sensores (segurança)
- Descrição: resistor de 10 Ω / 1 W e TVS de 3,3 V em cada grupo de 4 sensores; um curto no cabo passa a puxar no máximo cerca de 0,3 A (item 27a).
- Aceite: curto no cabo não derruba o 3V3 do ESP32; netlist e placa regenerados.
- Dependências: US-03.
- Status: done. `5198016`

### US-05 Requisitos e projeto da placa para o sensor óptico
- Descrição: hidrômetro comum + TCRT5000 em `requisitos.md` e `projeto-placa.md`, com autonomia recalculada.
- Aceite: documentos coerentes com a placa (3 vias, regulador, bateria).
- Dependências: US-03.
- Status: done. `f6abb37`

### US-06 Esquemático KiCad utilizável
- Descrição: o schematizer gera curtos entre +5V, +3V3 e GND; a placa sai direto da netlist (item 28).
- Aceite: esquemático com ERC sem erros, ou decisão de manter só a netlist.
- Dependências: US-01.
- Status: blocked (limitação do gerador).

## S-2 PCB e fabricação

### US-07 PCB posicionada com zonas de GND
- Descrição: 112 x 80 mm, bornes numerados na borda, proteção colada aos bornes, regulador longe da bateria, U.FL na borda.
- Aceite: DRC sem erros além das conexões não roteadas; pinos na mesma rede da netlist.
- Dependências: US-03.
- Status: done (sem trilhas). `2a58487`

### US-08 BOM, CPL e Gerber de conferência
- Descrição: BOM de 29 linhas e CPL de 83 peças no formato JLCPCB; Gerber marcado "não roteado, não fabricar".
- Aceite: arquivos gerados do PCB; nada enviado a fabricante.
- Dependências: US-07.
- Status: done. `08d7c13`

### US-09 Rotear a placa
- Descrição: `rotear.py` (exportar, Freerouting, importar), DRC, retirar o texto "NAO ROTEADO" e regenerar o Gerber (item 7).
- Aceite: DRC sem erros e sem conexões não roteadas.
- Dependências: US-07; liberação para rodar o Java.
- Status: blocked (execução do Java negada na sessão).

### US-10 Tamanho da placa e caixa IP54
- Descrição: decidir se 112 x 80 mm cabe na caixa ou se a bateria vai em suporte com fios (item 8).
- Aceite: dimensões da caixa conferidas; contorno decidido.
- Dependências: nenhuma.
- Status: blocked (decisão de negócio e medida da caixa IP54 em mãos).

### US-11 Conferências de datasheet e JLCPCB
- Descrição: pinagem do DMG2305UX e do AP7361C-33E, pinos de boot, posição do U.FL, rotação no CPL, códigos LCSC, furo de 0,2 mm e polyfuse (itens 13, 16, 22 a 26).
- Aceite: BOM com LCSC em todas as linhas; rotações conferidas na prévia.
- Dependências: US-09.
- Status: blocked (depende de US-09, Freerouting bloqueado, e de consulta ao LCSC).

## S-3 Firmware

### US-12 Firmware de contagem, bateria e MQTT
- Descrição: contagem por interrupção, fila de 7 dias, página local com senha, sono leve sem 5 V, alerta de vazamento, MQTT.
- Aceite: `pio run` sem avisos; testes da lógica escritos.
- Dependências: US-01.
- Status: done. `af79850`

### US-13 Fator de pulsos por litro e modo de calibração
- Descrição: fator decimal por canal, total em microlitros, filtro de 3 ms, calibração pela página local.
- Aceite: testes de calibração, fator decimal e estrela a 50 pulsos/s.
- Dependências: US-12, US-03.
- Status: done. `ada433f`

### US-14 Telemetria com o fator de cada canal
- Descrição: enviar `pulsos_por_litro` em toda mensagem, para o sistema saber quando houve calibração.
- Aceite: campo presente na telemetria e em `/api/leituras`.
- Dependências: US-13.
- Status: done. `189e019`

### US-15 Ambiente para os testes nativos
- Descrição: instalar gcc (MinGW-w64) e rodar `pio test -e native` (item 27).
- Aceite: 28 testes passam.
- Dependências: US-13.
- Status: blocked (sem g++/gcc no PC; instalar exige baixar o MinGW-w64, que não foi autorizado).

### US-16 Ajustes antes de instalar
- Descrição: trocar a senha padrão do AP (12), NTP no servidor local (29), extrair `AguaRede` para a biblioteca comum (31).
- Aceite: decisões registradas e aplicadas.
- Dependências: US-12.
- Status: blocked (a senha do AP e o servidor NTP são decisões; a extração de `AguaRede` só se valida com `pio test -e native`, ver US-15).

## S-4 Integração e migração

### US-17 Migration da água e contrato MQTT
- Descrição: hidrômetros, leituras manuais, alertas, view de divergência, RLS e `integracao.md`.
- Aceite: SQL escrito e revisado; contrato descreve tópicos, telemetria, alerta e comandos.
- Dependências: tabelas comuns do projeto de energia.
- Status: done (não aplicada em banco). `9d5a41c`

### US-18 Relatório da rev. A e relatório do sensor óptico
- Descrição: situação por etapa, o que mudou com o TCRT5000 e o que precisa de decisão.
- Aceite: relatório e `pendencias.md` coerentes com a placa.
- Dependências: US-17.
- Status: done. `a8dd31a`, `15d1831`

### US-19 Aplicar a migration depois da comum
- Descrição: aplicar `20261201_iot_energia.sql` e depois a da água em banco de teste e no Supabase.
- Aceite: sem conflito de colunas; falha controlada se a comum faltar.
- Dependências: fase 1 do banco (`mv_is_admin()`); projeto de energia.
- Status: blocked (aplicar migration é proibido nesta rodada).

### US-20 Agente local e rota de ingestão
- Descrição: gravar telemetria em `iot_readings`, alerta em `iot_agua_alertas` e estado em `iot_devices` (mapeamento em `integracao.md`).
- Aceite: leitura publicada aparece no banco; alerta abre e fecha.
- Dependências: US-19, US-23.
- Status: todo (a parte local ampliada está na US-28; falta a rota na VPS e o banco, que dependem da US-19).

### US-21 Regras de correção pelo mostrador e fator padrão
- Descrição: decidir a regra de diferença (proposta: 1 % ou 50 L marca o fechamento como estimado) e usar o ponto só depois de `calibrado_em` (itens 9 e 10); decidir sobre a água da calibração (11).
- Aceite: regras registradas e aplicadas na migration ou no fechamento.
- Dependências: US-19.
- Status: blocked (decisão de negócio sobre a regra de diferença e a água da calibração).

### US-26 Núcleo do agente de ingestão (lógica e fila)
- Descrição: `iot/infra/agente-ingestao/`, compartilhado com o projeto de energia: converte telemetria, estado e alerta para o formato da rota, fila em disco, alerta de placa sem contato por mais de 1 hora, envio HTTP. Parte local da US-20.
- Aceite: 15 testes `pytest` passam. Rota na VPS e gravação em banco continuam na US-20.
- Dependências: nenhuma.
- Status: done. `567922f`

### US-28 Rota de teste, banco em memória e retry com backoff
- Descrição: no agente compartilhado, `rota_local.py` (HTTP em 127.0.0.1), `banco_memoria.py` (formato do Supabase, idempotência, `numeric(14,3)`) e `backoff.py` ligado ao laço de envio; fila ignora linha que é JSON válido mas não é item.
- Aceite: 26 testes `pytest` passam, incluindo envio de ponta a ponta contra a rota local, reenvio sem duplicar, queda no meio da gravação e contador acima do limite.
- Dependências: US-26.
- Status: done. `SHA_US28`

### US-27 Guia de instalação e solução de problemas
- Descrição: `guia-instalacao.md`, roteiro por aparelho e tabela de sintomas, só com o que já estava documentado.
- Aceite: guia escrito; itens de bancada marcados "a confirmar".
- Dependências: nenhuma.
- Status: done. `f6f79b6`

## S-5 Pendências e bancada

### US-22 Teste do hidrômetro e do sensor (antes de fabricar)
- Descrição: com o modelo que será comprado, conferir estrela, pulsos por litro, leitura através do vidro, luz ambiente e trimpot; projetar a fixação do sensor (itens 1 e 2).
- Aceite: fator e posição do sensor registrados; decisão de fabricar.
- Dependências: nenhuma.
- Status: blocked (bancada com hidrômetro e sensor reais).

### US-23 Gravação e credenciais da placa
- Descrição: gravar o firmware, configurar rede, broker, usuário e senha pela página, conferir AP, `/api/leituras` e MQTT.
- Aceite: placa online no broker.
- Dependências: US-16.
- Status: blocked (precisa da placa montada e das credenciais reais).

### US-24 Bancada da placa montada
- Descrição: consumo na bateria com 8 sensores, queda nos 10 Ω com a medida do polyfuse, cabo de até 10 m, wake por nível nos 9 pinos, leitura da bateria contra multímetro (itens 3 a 6, 27a).
- Aceite: medidas registradas em `pendencias.md`; resistor trocado por 4,7 Ω se a queda ficar justa.
- Dependências: US-09, US-22.
- Status: blocked (bancada da placa montada).

### US-25 Cotação e custo por ponto
- Descrição: cotar hidrômetro comum, módulo TCRT5000 e placa.
- Aceite: custo por ponto registrado em `requisitos.md`.
- Dependências: US-22.
- Status: blocked (cotação com fornecedores, depende da US-22).

### US-29 Procedimentos: calibração, troca de placa e perguntas do instalador
- Descrição: `procedimentos.md` com a calibração passo a passo, a troca de placa e o FAQ do instalador, só com o que o firmware e `integracao.md` já fazem.
- Aceite: documento escrito; itens de bancada marcados "a confirmar".
- Dependências: US-27.
- Status: done. `SHA_US29`

### US-30 Revisão do firmware com `-Wall -Wextra` em todo o código
- Descrição: `pio run` com `PLATFORMIO_BUILD_FLAGS="-Wall -Wextra"` (aplica também às bibliotecas locais, que o `build_src_flags` não alcança).
- Aceite: zero avisos nos arquivos do projeto; uso de memória registrado.
- Dependências: US-12.
- Status: done. 0 avisos; RAM 12,3 %, flash 85,7 % da partição de aplicação (1,25 MB), margem curta para crescer. Sem alteração de código, por isso sem commit de código; registrado em `SHA_US30`.
