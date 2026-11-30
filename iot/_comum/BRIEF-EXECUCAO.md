# Brief da execução autônoma (rev. A)

Regras para os agentes que executam os projetos de `iot/` sem o usuário presente. Complementa `iot/ROTEIRO-AUTONOMO.md`.

## Antes de começar
Ler, nesta ordem: `iot/ROTEIRO-AUTONOMO.md`, `iot/CONSOLIDACAO-REDE-SISTEMA.md`, `iot/_comum/medicao-por-unidade.md` (energia e água), e `docs/requisitos.md` e `docs/projeto-placa.md` do projeto.

## Git
- Trabalhar numa branch `iot/<projeto>-rev-a` (criar com `git checkout -b`). Um commit por etapa concluída. Mensagem em inglês, terminando com a linha `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Não fazer push, não fazer merge, não mexer na `main`.

## Arquivos compartilhados (evitar conflito entre projetos)
- **Não editar** nada fora da pasta do próprio projeto, exceto o arquivo de migração indicado abaixo.
- Não editar `iot/_comum/firmware-lib/MoronaIoT`. Se precisar de algo a mais (fila em LittleFS, página local, configuração por AP), escrever em `firmware/lib/` do próprio projeto e registrar em `docs/pendencias.md` como candidato a ir para a biblioteca comum.
- Símbolos e footprints próprios ficam em `hardware/lib/` do projeto, não em `iot/_comum/kicad-lib`.
- Migração: um arquivo por projeto, `supabase/migrations/20261201_iot_<projeto>.sql`. Escrever, nunca aplicar. Usar `CREATE ... IF NOT EXISTS` e checar a existência de tabelas do PRD (`invoices`, `invoice_items`) com `to_regclass` antes de alterá-las. Schema: o mesmo critério da migração `20261125_fase1_01_seguranca_unidades_regulamento.sql` (ler o cabeçalho dela).

## Ferramentas instaladas
- PlatformIO: `C:\Users\OEM\AppData\Local\Python\pythoncore-3.14-64\Scripts\pio.exe` (`pio run`, `pio test -e native`). Testes `native` precisam de gcc, que não está instalado: se falharem por falta de compilador, registrar e seguir.
- KiCad 10.0.8: `C:\Users\OEM\AppData\Local\Programs\KiCad\10.0\bin\kicad-cli.exe`; bibliotecas em `...\KiCad\10.0\share\kicad\symbols` e `\footprints` (variáveis `KICAD10_SYMBOL_DIR` e `KICAD10_FOOTPRINT_DIR` no usuário; num shell novo podem precisar ser definidas na sessão).
- Python 3.14 com SKiDL 3.0, kinet2pcb, easyeda2kicad. Rodar scripts com `py`.
- **Não há Freerouting** (roteador automático). A etapa de PCB vai até: contorno, posicionamento por script, zonas de GND, regras de isolação, e `kicad-cli pcb drc` (reportar o número de conexões não roteadas). O roteamento fica como pendência.
- Não baixar nem instalar ferramentas novas. PlatformIO pode baixar as bibliotecas declaradas em `platformio.ini`. O easyeda2kicad pode buscar o footprint de uma peça LCSC quando a biblioteca do KiCad não tiver.

## Proibido
- Aplicar migração, mexer no Supabase, fazer push, comprar, pedir orçamento, enviar arquivos a fabricantes.
- Inventar pinagem ou dado de componente. Se o datasheet não estiver disponível e o dado for incerto, marcar no esquemático/código e registrar em `docs/pendencias.md`.

## Entregas por projeto
Seguir as etapas do roteiro. Ao final, escrever `docs/relatorio-rev-a.md`: o que foi feito em cada etapa, com o resultado das verificações (ERC, DRC, `pio run`, testes), o que ficou pendente e por quê, e o que precisa de bancada ou de decisão do usuário. Escrever o relatório em português simples.
