# Contrato MQTT do mini nobreak (rev. A)

Firmware `0.1.0-revA`. Broker Mosquitto do servidor local na VLAN 40, porta 1883, usuário e senha por placa, sem TLS (ver `CONSOLIDACAO-REDE-SISTEMA.md`, seção 2).

`<id>` = 6 últimos dígitos hexadecimais do MAC, em maiúsculas (ex.: `A1B2C3`).

| Tópico | Sentido | Conteúdo |
|---|---|---|
| `moronavila/nobreak-ap/<id>/telemetria` | placa → sistema | JSON abaixo, QoS 0 |
| `moronavila/nobreak-ap/<id>/estado` | placa → sistema | `online` / `offline` (retain; `offline` é o last will) |
| `moronavila/nobreak-ap/<id>/cmd` | sistema → placa | JSON de comando, QoS 1 |

## Quando a placa publica

- a cada 1 min com a rede presente;
- a cada 10 s durante a queda;
- na hora, em cada evento (queda, volta, corte, religamento, mudança de alerta, início e fim de teste, carga completa) e quando recebe `{"cmd":"publicar"}`.

Sem conexão com o broker, os eventos ficam guardados na placa e vão juntos, na lista `eventos`, na primeira mensagem depois da reconexão. As leituras do intervalo sem conexão não são guardadas (a placa não tem fila em flash nesta revisão).

## Telemetria

```json
{
  "id": "A1B2C3",
  "fw": "0.1.0-revA",
  "rede": false,
  "bateria_v": 13.08,
  "corrente_a": -0.78,
  "bateria_pct": 72,
  "carga_w": 10.2,
  "temp_c": 31.4,
  "autonomia_min": 118,
  "potencia_ref_w": 10.1,
  "bateria_w": -10.2,
  "capacidade_nominal_wh": 38.4,
  "reserva_wh": 3.8,
  "uptime_s": 86400,
  "rssi_dbm": -61,
  "heap_livre_b": 182340,
  "saida": true,
  "carregador": false,
  "vin_v": 0.0,
  "energia_wh": 27.65,
  "calibrado": true,
  "capacidade_medida_wh": 36.9,
  "wh_carregados": 412.3,
  "wh_descarregados": 398.7,
  "teste": {"ativo": false},
  "alertas": {
    "bateria_baixa": false, "temperatura_alta": false, "saida_cortada": false,
    "trocar_celulas": false, "sensor_temperatura": false, "medidor": false, "sobrecorrente": false
  },
  "eventos": ["queda"],
  "ts_ms": 123456789
}
```

| Campo | Significado |
|---|---|
| `rede` | fonte de 15 V presente (VIN ≥ 13 V por 2 s; queda abaixo de 12 V, sem espera) |
| `bateria_v`, `corrente_a` | INA226 no pacote. Corrente > 0 carregando, < 0 descarregando. `null` se o INA226 não responder |
| `bateria_pct` | contador de carga (Wh). Antes da primeira carga completa vem da tensão (`calibrado: false`) |
| `carga_w` | potência tirada da bateria agora (0 com a rede presente) |
| `temp_c` | NTC do pacote; `null` se aberto ou em curto |
| `autonomia_min` | energia acima da reserva de 10 % ÷ potência média de descarga dos últimos 5 min. Com a rede presente usa `potencia_ref_w`, a média da última descarga ou teste. `null` se ainda não houve descarga |
| `bateria_w` | potência no pacote, com sinal (V × I): > 0 carregando, < 0 descarregando. `null` se o INA226 não responder |
| `capacidade_nominal_wh`, `reserva_wh` | parâmetros do contador de carga (nominal e energia que sobra no corte a 11,6 V). Com `energia_wh` e `calibrado` dão a autonomia sem precisar do firmware |
| `uptime_s` | segundos desde o último reinício da placa (zera no `reiniciar` e no watchdog) |
| `rssi_dbm` | sinal do Wi-Fi em dBm (por volta de -30 é forte, abaixo de -80 é fraco). `null` sem conexão |
| `heap_livre_b` | memória livre do ESP32 em bytes; se cair com o tempo, há vazamento |
| `saida` | J3 ligada. `false` só depois do corte a 11,6 V |
| `carregador` | carga habilitada pelo ESP32 (0–45 °C e fora do teste). O BQ24650 ainda pode estar parado por conta própria (bateria cheia, NTC próprio) |
| `vin_v` | tensão da fonte |
| `energia_wh`, `capacidade_medida_wh` | energia no pacote; capacidade real medida entre 100 % e o corte (só aparece depois da primeira medição) |
| `wh_carregados`, `wh_descarregados` | acumulados desde o último reset da placa |
| `teste` | `{"ativo": true, "decorrido_s": 300, "duracao_s": 1800}` durante o teste de autonomia |
| `alertas` | flags atuais; o sistema abre e fecha os alertas pelas mudanças |
| `eventos` | só aparece quando há evento: `queda`, `volta`, `corte`, `religamento`, `alerta`, `teste_inicio`, `teste_fim`, `carga_completa` |
| `resultado_teste` | só junto de `teste_fim` (abaixo) |
| `teste_recusado` | motivo, quando um pedido de teste foi recusado: `sem_rede`, `bateria_insuficiente` (< 80 %), `duracao_invalida`, `teste_em_andamento` |
| `ts_ms` | `millis()` da placa (o horário vale o do recebimento no agente) |

Resultado do teste de autonomia:

```json
"resultado_teste": {
  "valido": true, "motivo_fim": "concluido", "duracao_s": 1800,
  "wh_consumidos": 5.02, "potencia_media_w": 10.0,
  "v_inicial": 13.31, "v_final": 13.12, "pct_inicial": 100, "pct_final": 87,
  "autonomia_projetada_min": 207
}
```

`motivo_fim`: `concluido`, `cancelado`, `queda_real` (a rede caiu de verdade durante o teste), `tensao_minima` (12,4 V), `carga_minima` (50 %). `valido` exige ao menos 1 min com carga mensurável.

## Comandos (`cmd`)

| Comando | Efeito |
|---|---|
| `{"cmd":"teste_autonomia","minutos":30}` | desliga o buck (U2) e o carregador por N minutos (1 a 240; padrão 30) e mede a descarga. Só começa com a rede presente e bateria ≥ 80 %. Para sozinho em 12,4 V, 50 % ou queda real |
| `{"cmd":"cancelar_teste"}` | encerra o teste e religa o buck |
| `{"cmd":"publicar"}` | publica a telemetria na hora |
| `{"cmd":"zerar_contador"}` | troca de bateria: apaga energia, `calibrado`, `capacidade_medida_wh` e os totais de Wh (memória e flash), estima a carga pela tensão e publica o estado. Não reinicia nem mexe na saída. Durante um teste de autonomia parte de 0 % |
| `{"cmd":"reiniciar"}` | grava o contador na flash e reinicia a placa (a saída não desliga: o hardware mantém J3 ligada durante o reset) |

O sistema não tem comando para cortar ou religar a saída: essa decisão é só da placa.

## Caminho até o banco

```
placa ──MQTT──► Mosquitto (servidor local) ──► agente local ──HTTPS──► POST /api/iot/leituras (VPS)
                                                                          └─► mv_nobreak_registrar(id, payload)
sistema: iot_comandos ──► GET /api/iot/comandos (agente, ~30 s) ──► publica em .../<id>/cmd
```

Esboço do que o agente e a rota fazem com o nobreak (o agente e a rota ainda não existem; ver `CONSOLIDACAO-REDE-SISTEMA.md`):

1. Agente: assina `moronavila/+/+/telemetria` e `moronavila/+/+/estado` com sessão persistente e QoS 1; guarda em fila no disco enquanto a VPS não responde.
2. Para `nobreak-ap/<id>/telemetria`, envia `{"tipo":"nobreak-ap","id":"<id>","recebido_em":"<ISO>","payload":{...}}` para `POST /api/iot/leituras` com `IOT_AGENT_TOKEN`.
3. A rota chama `mv_nobreak_registrar(id, payload, recebido_em)` com a service_role. A função grava `nobreak_leituras`, abre e fecha `nobreak_quedas` (eventos `queda`/`volta`/`corte`), abre e fecha `nobreak_alertas` pelas flags e grava `nobreak_testes` em `teste_fim`.
4. Para `estado`, a rota chama `mv_iot_estado('nobreak-ap', id, online)`.
5. Alertas novos com `notificado = false` viram aviso ao administrador (canal a definir no PRD) e são marcados.
6. Comandos: o painel do administrador insere em `iot_comandos`; o agente busca os pendentes, publica no `cmd` da placa e marca `entregue`.
