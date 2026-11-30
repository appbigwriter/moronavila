# Integração: medidor de água ↔ broker local ↔ sistema

Rev. A, 30/11/2026. Vale para o firmware em `firmware/` (versão `0.1.0-revA`). As regras gerais estão em [../../_comum/medicao-por-unidade.md](../../_comum/medicao-por-unidade.md).

## Conexão

- Broker MQTT no servidor local de segurança (VLAN 40), porta 1883, sem TLS, usuário e senha próprios de cada placa.
- Endereço do broker, usuário, senha, Wi-Fi e NTP são configurados na página da placa (ou no AP do primeiro uso), não no código.
- Hora: a placa sincroniza por NTP. Se o campo NTP ficar vazio, ela usa o próprio endereço do broker, então o servidor local precisa responder NTP (porta 123/UDP). Sem hora certa a placa continua contando, mas manda as leituras sem `ts` e não detecta vazamento de madrugada.
- `<id>` = 6 dígitos hexadecimais tirados do MAC (o mesmo formato da biblioteca comum MoronaIoT).

## Tópicos

| Tópico | Sentido | QoS / retain | Conteúdo |
|---|---|---|---|
| `moronavila/agua-consumo/<id>/telemetria` | placa → broker | 0 / não | leitura completa (abaixo), a cada 5 min, ao ligar e quando a energia volta |
| `moronavila/agua-consumo/<id>/alerta` | placa → broker | 0 / não | alerta de vazamento |
| `moronavila/agua-consumo/<id>/estado` | placa → broker | 1 / sim | `online`; `offline` pela última vontade (LWT) |
| `moronavila/agua-consumo/<id>/cmd` | agente → placa | 1 | `{"acao":"publicar"}` ou `{"acao":"reiniciar"}` |

O PubSubClient só publica com QoS 0. A perda de uma mensagem não perde consumo, porque cada leitura traz o total acumulado. Sem broker, a placa guarda as leituras numa fila em LittleFS (até 7 dias, 2016 leituras) e reenvia na ordem quando ele volta.

### Telemetria

```json
{
  "id": "A1B2C3",
  "nome": "barrilete-1",
  "ts": "2026-11-30T21:05:00-03:00",
  "uptime_s": 86400,
  "energia": true,
  "bateria_v": 4.08,
  "bateria_fraca": false,
  "rssi": -61,
  "canais": [
    {"canal": 1, "acumulado": 15342.000, "pulsos": 568073, "pulsos_por_litro": 37.027, "vazao_lpm": 0.00, "vazamento": false},
    {"canal": 2, "acumulado": 8812.000, "pulsos": 88120, "pulsos_por_litro": 10.000, "vazao_lpm": 1.20, "vazamento": false}
  ]
}
```

- `acumulado`: litros desde a instalação (ou desde o último apagamento da memória da placa). Nunca diminui, a não ser em troca ou reset de placa, que o sistema trata como novo ponto de partida.
- `ts` só existe com hora sincronizada. Leituras que saem da fila trazem o `ts` do momento da medição, não do envio.
- `energia` sai sempre `true` na telemetria, porque sem 5 V o Wi-Fi fica desligado. Na página local ele mostra o estado do momento. As faltas de energia aparecem no sistema como um intervalo sem leituras seguido de uma leitura que traz todo o consumo do período.
- `vazao_lpm`: média do último intervalo do detector (10 min por padrão).
- Só os canais ativos (configurados na página) aparecem.

### Alerta

```json
{"tipo": "vazamento", "canal": 3, "intervalos_seguidos": 6, "intervalo_min": 10, "acumulado": 20155.000, "ts": "2026-12-01T01:00:00-03:00"}
```

Regra: com hora certa, cada intervalo de 10 min com pelo menos 3 pulsos (configurável, para um pulso solto de ruído óptico não contar) conta como "com vazão". Seis intervalos seguidos (1 h) terminando dentro da janela 00:00–05:00 abrem o alerta. O primeiro intervalo abaixo desse mínimo fecha o alerta; o fechamento aparece em `vazamento: false` na telemetria seguinte (não há mensagem própria de fechamento). Janela, intervalo e quantidade são configuráveis na página. Se o alerta abrir durante uma falta de energia, ele é enviado quando a energia voltar.

## Página local e API

- `http://<ip-ou-nome>/` e `http://<ip-ou-nome>/api/leituras`, com HTTP Basic, usuário `admin` e a senha configurada (padrão `moronavila`, que a página pede para trocar).
- `/api/leituras` devolve o mesmo JSON da telemetria mais `firmware`, `ultimo_envio`, `fila` e, por canal, `calibrando` (pulsos contados desde o início da calibração, só quando ela está aberta).
- `POST /config` grava a configuração; `POST /reiniciar` reinicia.
- `POST /calibrar` (`canal`, `acao` = `iniciar`, `concluir` ou `cancelar`, `litros`): calibração do canal. O instalador inicia, passa um volume conhecido pelo hidrômetro, informa os litros e conclui; a placa grava pulsos por litro = pulsos contados ÷ litros (mínimo de 20 pulsos). A água da calibração entra no total normalmente. O sistema deve copiar o fator para `iot_agua_hidrometros.pulsos_por_litro` e `calibrado_em` quando a telemetria chegar com um `pulsos_por_litro` diferente do gravado.
- Primeiro uso, ou botão BOOT segurado por 3 s com a placa ligada: a placa abre o Wi-Fi `MoronaVila-medidor-XXXX` (senha = senha da página) com portal cativo em `http://192.168.4.1/`. Depois de 15 min sem configuração, volta ao modo normal se já tiver uma rede salva.

## Como o agente local grava no banco

Tabelas comuns (criadas por `20261201_iot_energia.sql`, do projeto de energia) e da água (`20261201_iot_agua-consumo.sql`):

| Mensagem | Destino |
|---|---|
| telemetria, cada canal | `iot_readings` (`point_id` do ponto ativo com `device_id` da placa e `canal`; `lido_em` = `ts` ou a hora de chegada; `valor_acumulado` = `acumulado`; `extra` = `{pulsos, vazao_lpm, vazamento}`) |
| telemetria, cabeçalho | `iot_devices.ultimo_contato`, `firmware`; `bateria_v`, `rssi` e `energia` podem ir em `iot_devices` ou no `extra` da leitura (decisão da migração de energia) |
| alerta | `iot_agua_alertas` (fecha o alerta aberto do canal, gravando `fim`, quando a telemetria vier com `vazamento: false`) |
| estado | `iot_devices.status` |

Leitura manual do mostrador: o administrador lança em `iot_agua_leituras_manuais` (m³ do mostrador, com foto opcional) perto do fechamento do mês. O sistema preenche `placa_litros` com a leitura de `iot_readings` mais próxima de `lido_em`, e a view `iot_agua_divergencia` mostra a diferença. Proposta (pendente de decisão): se a diferença passar de 1 % ou de 50 L, o fechamento do mês fica marcado como `estimado` e o administrador decide se cobra pelo mostrador. Nada disso altera as tabelas comuns.
