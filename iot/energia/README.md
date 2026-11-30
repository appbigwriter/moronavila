# Medidor de consumo de energia

Medir o consumo (kWh) de cada circuito do quadro elétrico e enviar ao sistema para a cobrança por unidade e para alertas de consumo.

| Item | Definição |
|---|---|
| Medidor | Disjuntor inteligente Aitek Alpha-705 (63 A, trilho DIN, Wi-Fi 2,4 GHz), um por circuito |
| Ligação | Fase + neutro (L+N), 127 V; proteções de tensão ajustadas no app para 127 V antes de ligar a carga |
| Leitura pelo sistema | Serviço `integracao-tuya/` no servidor local, protocolo local Tuya (`tinytuya`), sem depender da nuvem para cobrar |
| Tópico MQTT | `moronavila/energia/<id>/telemetria` |
| Banco | `supabase/migrations/20261201_iot_energia.sql` (migração comum de medição, energia e água) |

## Pastas

- `docs/`: requisitos, rede e pareamento dos aparelhos Tuya (`rede-tuya.md`), integração, pendências e o relatório da revisão A.
- `integracao-tuya/`: serviço Python que lê os disjuntores e publica no MQTT.
- `alternativa-placa-propria/`: placa ESP32-C3 + PZEM-016 e firmware, guardados caso o Alpha-705 não sirva (precisão, leitura local ou 220 V bifásico).

## Cuidados

- Instalação no quadro elétrico por eletricista.
- O Alpha-705 não aceita fase + fase: chuveiro em 220 V bifásico precisa de outro medidor.
- Não usar o corte remoto do disjuntor para suspender residente.
- Testar 1 aparelho na bancada antes de comprar os demais (`docs/pendencias.md`).
