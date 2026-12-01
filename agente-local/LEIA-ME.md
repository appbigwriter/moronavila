# Agente local de segurança

Roda no servidor de segurança da casa (o que recebe as câmeras e o reconhecimento facial). Só faz conexões de saída para o sistema; a única porta aberta escuta em `127.0.0.1`.

## O que faz

- Busca `GET /api/seguranca/pessoas.json` a cada minuto e deixa a pasta de rostos igual à lista: cadastra, atualiza e remove. Se a resposta vier quebrada, não apaga nada.
- Busca `GET /api/seguranca/comandos`, remove da biblioteca as pessoas que saíram e confirma com `POST /api/seguranca/comandos/:id/ack`.
- Recebe eventos em `POST http://127.0.0.1:8765/evento`, guarda numa fila em disco (`fila.jsonl`) e envia para `/api/seguranca/acessos` ou `/api/seguranca/presenca`. Sem internet, a fila espera e segue na ordem quando voltar. Evento recusado como inválido (4xx) sai da fila para não travar os outros.

## Variáveis

| Variável | Para quê |
|---|---|
| `SISTEMA_URL` | Endereço do sistema, por exemplo `https://moronavila.com` |
| `SECURITY_AGENT_TOKEN` | Mesmo valor configurado no servidor do sistema |
| `PASTA_ROSTOS` | Onde a biblioteca de rostos fica (padrão `dados-agente/rostos`) |
| `PASTA_DADOS` | Onde ficam `biblioteca.json` e `fila.jsonl` (padrão `dados-agente`) |
| `PORTA_LOCAL` | Porta local dos eventos (padrão 8765) |

## Rodar

```
npx tsx agente-local/agente.ts
```

## Formato do evento

```
{ "rota": "/api/seguranca/acessos",
  "corpo": { "eventId": "frigate-123", "tipo": "morador", "pessoaId": "<id>", "porta": "Porta da frente",
             "direcao": "entrada", "metodo": "rosto", "identificado": true,
             "ocorridoEm": "2027-01-10T14:03:00-03:00", "imagem": "data:image/jpeg;base64,..." } }
```

Para presença, use `/api/seguranca/presenca` com `area` no lugar de `porta` e `direcao`. Para pessoa não identificada, `identificado: false` e a imagem: o sistema avisa o administrador por e-mail.

## O que falta confirmar

A pasta de rostos e a forma de entregar os eventos dependem da versão do Frigate. As funções `caminhoDaPessoa`, `gravaRosto` e `removeRosto` em `agente.ts` concentram o formato da pasta; o envio dos eventos é um script do Frigate (ou automação) que chama a porta local.

## Testes

`npm test` cobre a sincronização e a fila em disco (queda da internet, ordem, evento inválido, linha quebrada).
