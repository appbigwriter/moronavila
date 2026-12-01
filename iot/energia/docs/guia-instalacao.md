# Guia de instalação e solução de problemas: medidor de energia (Alpha-705)

Rascunho de 01/12/2026, escrito só com o que está em `requisitos.md`, `rede-tuya.md` e `../integracao-tuya/README.md`. **Nada aqui foi testado com um aparelho real.** O que depende de bancada está marcado com "a confirmar" e deve ser corrigido depois do teste A1 de `pendencias.md`.

Quem faz o quê: o eletricista instala o disjuntor no quadro e confere a coordenação com os disjuntores existentes. A administração faz o pareamento, a rede e o serviço de leitura.

## Antes de começar

- Levantamento dos circuitos feito (US-22): quantos por quarto e nas áreas compartilhadas.
- Teste de bancada com 1 aparelho concluído e os cinco critérios de `requisitos.md` marcados (US-21). Sem isso, não comprar os demais.
- Todo circuito é 127 V fase + neutro. Chuveiro em 220 V bifásico não entra: o aparelho não aceita (L+L).
- Decisão da rede tomada (US-17). O roteiro abaixo supõe a opção A de `rede-tuya.md`.

## Roteiro por aparelho

1. **Instalar no quadro** (eletricista): um Alpha-705 por circuito, ligado em fase e neutro, com o circuito desenergizado.
2. **Liberar a internet** só para o MAC do aparelho, na VLAN 40, por algumas horas.
3. **Parear no app** (Tuya, Smart Life ou Aitek Smart), na conta da administração, não na de um residente. Dar ao circuito um nome que diga a unidade, por exemplo "quarto 3 chuveiro".
4. **Ajustar as proteções para 127 V** no app (subtensão e sobretensão) **antes de ligar a carga**. De fábrica estão em 220 V e o aparelho desarma.
5. **Extrair as chaves**: `python -m tinytuya wizard`. Anotar `dev_id` e `local_key`.
6. **Reservar o IP** do aparelho no DHCP e anotar o MAC.
7. **Preencher o `config.toml`** do serviço (`../integracao-tuya/`, arquivo fora do git): medidor, canal, `dev_id`, IP e `local_key`. Os DPs saem do teste de bancada.
8. **Bloquear de novo** a saída para a internet.
9. **Iniciar o serviço** e conferir o resultado (próxima seção).

Guardar `local_key` e a senha da conta como as demais credenciais de administração.

## Conferir que funcionou

- O tópico `moronavila/energia/<id>/estado` mostra `online` (por exemplo com `mosquitto_sub -t 'moronavila/energia/+/estado' -v`).
- Chega uma telemetria a cada 5 minutos com `acumulado` em kWh.
- Ligar uma carga conhecida no circuito e ver `w` subir. Comparar `w` com o consumo esperado da carga.
- O `acumulado` não diminui entre duas mensagens seguidas.

## Problemas conhecidos

| Sintoma | Causa provável | O que fazer |
|---|---|---|
| O serviço não inicia e reclama dos DPs | DP de energia, escala ou `tipo_energia` em branco | Preencher com os valores confirmados na bancada. Não chutar: um DP errado grava consumo errado |
| Medidor `offline` no tópico `estado` | Aparelho sem Wi-Fi, IP mudou, ou `local_key` velha | Ping no IP; conferir a reserva no DHCP; refazer os passos 2, 5 e 8 se o aparelho foi pareado de novo |
| `local_key` parou de funcionar | O aparelho foi resetado, mudou de Wi-Fi ou de conta: a chave muda a cada pareamento | Liberar a internet só para ele, rodar o `wizard` de novo, atualizar o `config.toml` |
| Aparelho desarma ao ligar a carga | Proteção ainda em 220 V | Ajustar subtensão e sobretensão para 127 V no app |
| Aparelho some do app depois do bloqueio | Esperado na opção A: sem internet o app não o vê | Nada. O sistema lê pela rede local |
| Leitura intermitente, sinal fraco | Caixa metálica do quadro atrapalha o Wi-Fi 2,4 GHz | Pôr um AP perto do quadro. O SSID de IoT hoje só existe em um AP: conferir a cobertura |
| `acumulado` parado enquanto há carga | DP errado ou aparelho sem resposta | Comparar `status()` do `tinytuya` com a carga; conferir `tipo_energia` |
| Salto grande no acumulado | O serviço descarta salto impossível para 63 A; um salto menor mas errado passa | Conferir o DP e a escala. Se a leitura do mês ficou errada, avisar a administração antes do fechamento |
| Acumulado voltou a zero (aparelho trocado ou resetado) | Esperado | O serviço trata total que diminui como novo ponto de partida. Não há consumo negativo |
| Mensagens com `"ts": null` | Fonte de hora sem resposta | O agente usa a hora de chegada. Não é erro de consumo |

Ainda a confirmar com o aparelho: se ele continua medindo e respondendo localmente sem internet por dias, e se o total acumulado sobrevive à falta de energia.

## O que o serviço nunca faz

Só lê. Não manda ligar nem desligar. Não usar o corte remoto do app para suspender residente.
