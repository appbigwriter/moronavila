# Relatório da rev. A: mini nobreak 12 V

Execução autônoma de 30/11/2026, branch `iot/nobreak-ap-rev-a` (sem push). As escolhas e o que ficou em aberto estão numerados em [pendencias.md](pendencias.md); aqui vai o resumo e o que precisa de você.

## Situação por etapa

| Etapa | Resultado | Verificação |
|---|---|---|
| 1. Circuito (SKiDL) | `hardware/nobreak.py` → `nobreak.net`, 117 peças | ERC do SKiDL: 0 erros, 2 avisos |
| 2. Esquemático | `nobreak.kicad_sch` só com rótulos (sem fios) | `kicad-cli sch erc`: 0 erros, 131 avisos de formatação |
| 3. PCB | 80 × 60 mm, 2 camadas, peças posicionadas, caminho de potência em zonas, GND nas duas faces | `kicad-cli pcb drc`: 155 ligações não roteadas, nenhum outro erro; 156 avisos de serigrafia |
| 4. Fabricação | BOM e CPL no formato JLCPCB em `hardware/fabricacao/rev-a/` | sem Gerber (DRC com erro de ligação pendente) |
| 5. Firmware | `firmware/`, lógica pura em `lib/NobreakLogica` | `pio run`: sucesso, 0 avisos (build limpo); 30 testes, 0 falhas (MSVC) |
| 6. Integração | `supabase/migrations/20261201_iot_nobreak-ap.sql`, `docs/contrato-mqtt.md` | migration não aplicada e não executada |
| 7. Relatório | este arquivo e `pendencias.md` | |

Uma revisão independente (agente code-reviewer) depois da etapa 6 achou um erro crítico: os PMOS dos dois diodos ideais estavam com fonte e dreno trocados. Com isso o buck carregaria a bateria direto, sem o limite de 1 A, e na queda a bateria realimentaria a entrada. Foi corrigido, e todo o hardware foi regenerado (netlist, esquemático, PCB, BOM, CPL). A mesma revisão levou a mais seis correções no circuito, no firmware e na migration (itens 47 a 49 das pendências).

## Como o circuito ficou

Fonte de 15 V → polyfuse 3 A + TVS → buck TPS54202 a 13,7 V → diodo ideal (LTC4412 + DMP3013SFV) → chave de saída Q3 → J3. O pacote 4S2P entra por um shunt Kelvin de 10 mΩ (INA226) e por um segundo diodo ideal. Enquanto o buck está ligado, o diodo da bateria fica bloqueado pelo pino CTL. O carregador é o BQ24650 (há símbolo na biblioteca do KiCad 10, então o CN3722 não foi preciso), ajustado para 14,22 V (resistores de 0,1 %) e 1 A com os valores do datasheet da TI.

A regra de a saída continuar ligada com o ESP32 travado está no hardware. Q3 é ligado por Q4, que tem a base polarizada por VSYS; o ESP32 só consegue cortar a saída enquanto gera PWM de 10 kHz em IO3 (bomba de carga D7/D8 → Q5). Pino parado em 0, em 1 ou solto deixa a saída ligada. O preço disso é que, depois do corte a 11,6 V, o ESP32 tem de ficar acordado mantendo o PWM.

A carga também tem proteção de temperatura em hardware: o pino TS do BQ24650 usa um segundo NTC no pacote, com janela de 0 a 45 °C, independente do firmware.

## O que precisa de você

1. **Rotear a placa.** O coordenador liberou o Freerouting, mas o sistema de permissões desta sessão negou as três tentativas de rodar o Java (por script e direto pelo Bash). Os comandos estão no item 22 das pendências; depois do roteamento, rodar o DRC e só então gerar Gerber e furação (item 30).
2. **Revisão visual da PCB** antes de rotear: lado de entrada dos bornes, boca do USB-C, polaridade dos diodos, acesso aos botões (item 27).
3. **Decidir o religamento com a rede presente** (item 50): a especificação exige bateria ≥ 12,8 V, o que pode deixar a câmera/AP sem energia com a rede de volta se a bateria não carregar.
4. **Pacote com dois NTC 10k (103AT)**, um para o ESP32 e um para o carregador; sem o segundo, o carregador não carrega (item 4).
5. **Códigos LCSC, rotações na JLCPCB e tensão dos capacitores** (itens 31 a 33); shunt de 4 terminais pode não estar no estoque básico (item 14).
6. **Migration**: rodar primeiro num banco de teste e unificar `iot_devices`/`iot_comandos` com as migrations dos outros projetos de `iot/` (itens 41 e 42).
7. **gcc no PATH** para o `pio test -e native` padrão funcionar; nesta máquina os testes rodaram com o MSVC (item 34).
8. **Preencher `firmware/include/credenciais.h`** com a rede IoT e o usuário/senha MQTT antes de gravar (item 39).

## O que só a bancada resolve

- Se a carga chega a 14,2 V com fonte de 15 V: há o diodo SS34, o sensor de 40 mΩ e o MOSFET no caminho, e sobra cerca de 0,5 V (item 11). Se não chegar, fonte de 16 a 19 V e TVS maior.
- Calibração do INA226 e do divisor de VIN; leitura do NTC de -10 a 60 °C no ADC do C3.
- Comportamento na troca rede → bateria: até o CTL do LTC4412 baixar, a carga passa pelo diodo de corpo de Q2 (cerca de 0,7 V a menos por alguns milissegundos); conferir no osciloscópio que câmera e AP não reiniciam.
- Aquecimento das faixas de potência e de Q1, Q2 e Q3 a 2 A contínuos e em picos de 5 A; decidir 1 oz ou 2 oz (item 24).
- Teste de autonomia real com a carga de cada local, para confirmar 4S2P ou passar a 4S3P.
- Alcance do Wi-Fi com o módulo no canto da caixa IP65.

## Fora da pasta do projeto

Só `supabase/migrations/20261201_iot_nobreak-ap.sql`. O arquivo `iot/_comum/BRIEF-EXECUCAO.md` citado na ordem de serviço não existe no repositório; segui as regras repetidas na ordem e no `ROTEIRO-AUTONOMO.md`.

## Atualização: trabalho sem bancada (01/12/2026)

- Testes da lógica: de 35 para 54 casos, todos passando no MSVC sem avisos.
- Calibração por arquivo (`calibracao.json`), com validação no gerador e `static_assert` de segurança no firmware. `pio run` compila com e sem o arquivo.
- `scripts/validar_telemetria.py` (telemetria contra o contrato MQTT) e `scripts/validar_backlog.py`.
- `guia-instalacao.md` e `troubleshooting-faq.md`, em rascunho.
- Continua parado, por depender do usuário, da bancada ou do Freerouting: roteamento, revisão visual, Gerber, LCSC, medições de potência e de autonomia, decisões de religamento e de deep sleep, migration, agente local, credenciais e gcc.

- Testes da lógica: 58 casos, com 4 cenários encadeados de regressão (US-33). Passam no MSVC, sem avisos.

- Testes da lógica: 61 casos, com o anel de histórico de 24 h (US-34). Passam no MSVC, sem avisos. `pio run` compila sem avisos.
- Telemetria com `bateria_w`, `capacidade_nominal_wh`, `reserva_wh`, `uptime_s`, `rssi_dbm` e `heap_livre_b` (US-35). Para caber, o buffer MQTT da `MoronaIoT` (pasta `_comum`, compartilhada) subiu de 1 KB para 2 KB; a mensagem de `teste_fim` já passava de 900 bytes e podia ser descartada em silêncio. As outras placas que usam a biblioteca ganham 1 KB de RAM.
- `procedimento-troca-bateria.md` e mais seis perguntas no FAQ (US-36, US-37). Ao escrever a troca descobri que não há como zerar o contador sem apagar a flash; ficou como US-38.

- Comando MQTT `zerar_contador` (US-38): apaga energia, `calibrado`, capacidade medida e totais de Wh, sem regravar o firmware, para a troca da bateria. 65 testes da lógica passam no MSVC; `pio run` compila. Contrato, procedimento de troca e FAQ atualizados; a pendência do procedimento saiu.
- Compatibilidade da lib comum (US-39): o buffer de 2 KB da `MoronaIoT` foi conferido compilando energia e agua-consumo contra ela (`pio run`, sucesso nos dois; as cópias dessas placas nos outros worktrees ainda trazem a lib de 1 KB e só pegam os 2 KB quando a branch da lib for integrada). `scripts/test_buffer_mqtt.py` garante margem de 25 % para a pior telemetria do nobreak.
