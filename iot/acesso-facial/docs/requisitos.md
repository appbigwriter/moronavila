# Requisitos: Registro de entrada e saída por reconhecimento facial

Status: decidido pelo usuário após a consolidação de 30/11/2026. Substitui a versão com placas ESP32-S3 próprias, guardada em `descartado/`.

## Objetivo
Registrar quem passa pelo corredor de acesso à casa: qual pessoa, em que horário, em que direção (entrando ou saindo) e se é residente ou visitante cadastrado. O registro vai para o sistema MoronaVila.

O sistema não abre a porta. A fechadura continua com o ID (tag) de cada residente.

## Solução escolhida
Câmeras IP PoE comuns, instaladas ao longo do corredor, e o reconhecimento facial feito no **servidor local de segurança** (o mesmo das câmeras das áreas comuns, previsto no projeto da rede). Não há placa própria para fabricar.

```
câmeras IP PoE no corredor ──RTSP──► gravador com reconhecimento facial (Frigate) no servidor local
                                            │
                                            └─► agente local ──► POST /api/seguranca/eventos ──► sistema ──► telas
```

## Quantas câmeras e onde

O acesso à casa é um só, mas o corredor é longo: passa pelo jardim e pela lateral da casa. Isso permite pôr câmeras em vários pontos e usar mais de uma para confirmar quem passou.

Uma câmera só vê o rosto de quem anda na direção dela. Quem se afasta aparece de costas. Por isso:
- para registrar a **entrada**, a câmera fica virada para o portão e vê o rosto de quem chega;
- para registrar a **saída**, ela fica virada para a casa e vê o rosto de quem sai.

Proposta: **4 câmeras, 2 em cada sentido**, em pontos diferentes do corredor:

| Câmera | Ponto do corredor | Virada para | Vê o rosto de quem |
|---|---|---|---|
| C1 | logo depois do portão | a casa | sai (última confirmação de saída) |
| C2 | meio do corredor, no jardim | o portão | entra (primeira identificação) |
| C3 | meio do corredor, na lateral | a casa | sai (primeira identificação) |
| C4 | perto da porta da casa | o portão | entra (confirmação de entrada) |

Com 2 câmeras por sentido:
- **Confirmação:** a passagem só é registrada como "confirmada" quando as duas câmeras daquele sentido reconhecem a mesma pessoa em até 60 s. Uma só reconhecendo vira "provável", e o administrador vê a diferença.
- **Direção:** a ordem em que as câmeras veem a pessoa confirma o sentido (C2 antes de C4 = entrada; C3 antes de C1 = saída).
- **Falhas de ângulo:** boné, contraluz ou rosto de lado numa câmera ainda podem ser cobertos pela outra.

Mínimo possível: 2 câmeras (uma por sentido), sem confirmação dupla. O número final depende do comprimento do corredor e da iluminação; definir na visita ao local.

## Quem é reconhecido
- **Residentes:** foto do rosto tirada no app no cadastro (PRD, RF-50), guardada no armazenamento privado (`residents.foto_rosto_path`, RF-51). O agente local baixa as fotos e alimenta a biblioteca de rostos do gravador.
- **Visitantes cadastrados:** mesmo processo, com a foto enviada pelo residente principal (PRD, RF-40). O sistema sabe em quais dias o visitante está agendado.
- **Não cadastrados:** registrados como "pessoa não identificada", com alerta ao administrador e imagem guardada pelo prazo definido.

O que o sistema faz com cada passagem:

| Quem passou | Registro | Alerta |
|---|---|---|
| Residente ativo | entrada ou saída confirmada | não |
| Visitante no dia agendado | entrada ou saída, ligada à visita | não |
| Visitante fora do dia agendado | entrada ou saída | sim, ao administrador e ao residente principal da unidade |
| Ex-residente ou residente bloqueado | entrada ou saída | sim |
| Não identificado | evento sem pessoa, com imagem | sim |

Como a porta abre por tag, o sistema **avisa** mas não **impede** a entrada de visitante fora do dia (o requisito RF-44 do PRD, "visitante só entra nos dias agendados", passa a ser cumprido por alerta e multa, não pela porta).

## Câmeras
- Câmera IP PoE externa, 4 MP, H.265, RTSP e ONVIF, IP66 (o corredor passa pelo jardim).
- Lente que enquadre o rosto a 2–4 m de distância; altura de instalação perto da altura do rosto (cerca de 1,8 a 2,2 m), nunca no alto do muro olhando para baixo.
- Iluminação: o reconhecimento à noite piora muito com infravermelho (imagem em preto e branco). Preferir **luz branca no corredor acionada por presença** ou câmera com luz branca integrada ("full color").
- Cabo externo Cat6 com proteção contra surto (DPS RJ45) junto do switch.

## Alimentação (PoE concentrado)
Decisão do usuário: as câmeras são PoE, e a energia fica concentrada num ponto com no-break próprio.
- Todas as câmeras do corredor recebem energia pelo cabo de rede, a partir do **switch PoE+ gerenciável no rack**, que fica no banco de baterias da rede (ou num no-break dedicado ao rack). Nenhuma câmera precisa de fonte ou no-break no local.
- Limite do cabo: 100 m do switch até a câmera. Se algum ponto do corredor passar disso, usar um extensor PoE ou um switch PoE pequeno no meio do caminho, alimentado pelo próprio PoE.
- Consumo: cerca de 5 a 7 W por câmera (mais com a luz integrada). 4 câmeras somam até ~30 W do orçamento PoE do switch (120 W ou mais, previsto no projeto da rede).

## Integração com o sistema (segue o PRD)
- Eventos: `access_events` (pessoa, porta/ponto, sentido, data e hora, resultado), com `confianca`, `camera` e `confirmado` (duas câmeras) a mais.
- Rotas: `GET /api/seguranca/pessoas.json` e `GET /api/seguranca/fotos/:id` para o agente montar a biblioteca de rostos; `POST /api/seguranca/eventos` para enviar as passagens (todas com `SECURITY_AGENT_TOKEN`).
- Telas: quem está em casa agora (último sentido de cada pessoa), histórico por pessoa e por dia, alertas.
- Saída do residente e remoção do visitante: o agente apaga o rosto da biblioteca do gravador (PRD, RF-54).

## Servidor local
- O gravador sugerido no projeto da rede é o **Frigate**, que grava, detecta pessoas e, nas versões recentes, também faz reconhecimento facial. Confirmar na versão instalada; se não atender, usar um serviço de reconhecimento à parte (InsightFace em Docker) lendo os eventos do Frigate.
- O agente local junta as detecções das câmeras do corredor, aplica a regra de confirmação (2 câmeras em 60 s) e a ordem para decidir o sentido.

## LGPD
Biometria facial é dado sensível. O termo do regulamento (regra 15) já prevê a coleta da foto e o registro de entradas e saídas. A parte jurídica fica com o usuário.
- Aviso visível de câmera no corredor.
- Imagens de não identificados: prazo de guarda **a definir** (sugestão: 7 dias).

## Perguntas em aberto
1. Comprimento do corredor e distância do rack até o ponto mais longe (define cabo, extensor PoE e número de câmeras).
2. Iluminação do corredor à noite (luz com sensor de presença ou câmera com luz branca).
3. Modelo do switch PoE+ e das câmeras.
