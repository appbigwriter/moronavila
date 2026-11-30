# Leitor local dos disjuntores Tuya (Aitek Alpha-705)

Serviço Python que roda no servidor local de segurança, junto do broker e do agente. Lê cada disjuntor pela rede local (protocolo local Tuya, biblioteca `tinytuya`), soma o total de energia de cada canal e publica no contrato MQTT do sistema (`moronavila/energia/<medidor>/telemetria`, ver `../docs/integracao.md`). A cobrança não depende da nuvem Tuya.

Só lê. Nunca manda ligar ou desligar um disjuntor.

## O que faz
- Lê cada disjuntor a cada 60 s (configurável). Disjuntor que não responde não derruba o serviço; o medidor fica `offline` no tópico `estado`.
- Soma o total por canal com as mesmas regras da placa própria e da migração: total do aparelho que diminui (reset ou troca) vira novo ponto de partida; salto impossível para 63 A é descartado. O total publicado nunca diminui.
- A cada 5 min grava o estado (`dados/estado.json`) e põe uma mensagem por medidor na fila em disco (`dados/fila.sqlite`, até 7 dias por medidor). A fila é enviada em ordem quando o broker está acessível (QoS 1).

## Instalar e testar (venv dentro desta pasta)

```
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m pytest -q
```

No servidor local (Linux): `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`.

## Rodar

```
copy config.exemplo.toml config.toml   (preencher; config.toml fica fora do git)
.venv\Scripts\python.exe -m leitor_tuya config.toml
```

**O serviço se recusa a iniciar** enquanto o DP de energia, a escala e `tipo_energia` não estiverem preenchidos. Esses valores do Alpha-705 não são conhecidos e não foram inventados: precisam ser descobertos na bancada com um aparelho (`python -m tinytuya scan`, `python -m tinytuya wizard` e leituras de `status()` variando a carga). Ver `../docs/rede-tuya.md` e `../docs/pendencias.md`.

## Arquivos
- `leitor_tuya/acumulado.py`: total por canal (reset, salto impossível).
- `leitor_tuya/tuya.py`: leitura e conversão dos DPs.
- `leitor_tuya/persistencia.py`: estado e fila em disco.
- `leitor_tuya/servico.py`: laço de leitura, registro e envio.
- `leitor_tuya/mqtt.py`: publicação MQTT (paho-mqtt).
- `tests/`: 22 testes com respostas simuladas do aparelho (DPs fictícios, só para teste).
