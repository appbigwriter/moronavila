# Requisitos: Registro de entrada e saída por reconhecimento facial

Status: rascunho (relato inicial em 30/11/2026)

## Objetivo
Registrar quem passa pelo corredor de entrada da casa: qual pessoa, em que horário, em que direção (entrando ou saindo) e se ela faz parte do cadastro de residentes. O registro vai para o sistema MoronaVila.

O dispositivo não abre a porta. A fechadura continua sendo acionada pelo ID (tag) que cada residente já usa. Por isso nada fica do lado de fora: a câmera é instalada no corredor, depois do portão.

## Quem usa
- Todos os residentes, na entrada e na saída. A casa tem um único ponto de passagem.
- Pessoas fora do cadastro (visitantes, prestadores) também passam pela câmera e precisam ser tratadas: registrar como "não cadastrado" e decidir o que fazer com a imagem (ver LGPD).

## Condições de operação
- Local: corredor interno logo após o portão, dentro da casa, sem exposição a chuva.
- Grau de proteção: invólucro simples (IP20), com proteção contra poeira na lente.
- Iluminação do corredor à noite: **a definir**.
- Distância até o access point mais próximo: **a definir**.

## Alimentação
- **PoE (decidido em 30/11/2026):** o cabo de rede que já existe no corredor leva energia e dados.
- Padrão IEEE 802.3af (classe 0 a 3). O switch ou injetor precisa ser 802.3af/at, não PoE passivo de 24 V. Confirmar o modelo do switch: **a definir**.
- Módulo PoE isolado de 5 V na placa (Silvertel Ag9905M ou equivalente, até 9 W), com 5 V → 3,3 V por regulador de 1 A.
- USB-C fica na placa só para gravação e bancada (alimenta a placa sem PoE).
- Consumo estimado: 2 a 3 W (ESP32-S3, câmera, W5500 e radar).
- Queda de energia: o equipamento volta sozinho. O switch PoE+ fica no banco de baterias da rede, então o registro continua funcionando durante a queda.

## Arquitetura proposta
1. Um sensor de presença por radar mmWave (HLK-LD2410C) percebe alguém no corredor. Como ele mede a distância, mostra se a pessoa está se aproximando ou se afastando.
2. O ESP32-S3 captura uma rajada curta de fotos (3 a 5 JPEG) com a câmera OV5640.
3. As fotos vão por HTTP para o `servico-reconhecimento/`, um serviço Python em Docker no servidor local de segurança (VLAN 40). Ele detecta o rosto, compara com os residentes cadastrados e entrega o evento ao agente local, que o envia ao sistema por `POST /api/seguranca/eventos` (PRD).
4. O serviço responde pelo MQTT (`moronavila/acesso-facial/<id>/cmd`) e o dispositivo dá o retorno local: bipe e LED verde para residente reconhecido, LED âmbar para pessoa não cadastrada.

O reconhecimento não roda no ESP32. No ESP32-S3 ele é pouco preciso e não distingue um rosto de uma foto. No servidor dá para usar um modelo bom (InsightFace) e trocar o modelo sem mexer na placa.

### Entrada e saída com uma câmera só
Uma câmera vê o rosto de quem anda na direção dela e só as costas de quem se afasta. Instalada no fim do corredor apontando para o portão, ela pega quem entra mas não pega o rosto de quem sai. Opções:
- **A (recomendada):** duas placas iguais, uma em cada ponta do corredor, cada uma apontada para quem vem na sua direção. É a mesma PCB fabricada duas vezes, e o sistema junta os dois registros.
- **B:** uma câmera só, na lateral do corredor, em ângulo. Pega o rosto de perfil nas duas direções, e a precisão cai.
- **C:** uma câmera para a entrada, e a saída registrada só pelo radar, sem identificar quem saiu.

Decisão (30/11/2026): **opção A, duas placas iguais.**
- Placa "entrada": no fim do corredor, do lado de dentro, olhando para o portão. Vê o rosto de quem entra.
- Placa "saída": junto ao portão, olhando para dentro da casa. Vê o rosto de quem sai.
- Mesmo hardware e mesmo firmware nas duas. O papel de cada uma (`entrada`/`saida`) fica gravado na configuração, e o radar confirma o sentido. Se o radar indicar que a pessoa está se afastando, o evento é descartado, porque a outra placa é que vai registrar.
- O serviço junta os eventos das duas placas: a mesma pessoa vista nas duas em menos de 10 s conta como uma passagem só.

## Interfaces
- Câmera: OV5640 (5 MP, autofoco) ou OV2640 (2 MP, mais barata), com lente grande-angular de cerca de 120°.
- Presença e direção: radar mmWave HLK-LD2410C (UART).
- Retorno local: buzzer piezo e LED RGB (ou WS2812).
- Botão de serviço (reset / modo configuração).
- Comunicação: Wi-Fi 2,4 GHz. HTTP para as imagens, MQTT para eventos e comandos (`moronavila/acesso-facial/<id>/...`).
- Gravação e debug pela USB-C nativa do ESP32-S3.

## Placa (primeira revisão)
- Módulo ESP32-S3-WROOM-1-N16R8 (PSRAM de 8 MB, necessária para a câmera).
- Conector FPC de 24 pinos para a câmera, com reguladores de 2,8 V e 1,5 V para o sensor.
- RJ45 com magnéticos, módulo PoE isolado de 5 V e W5500 (SPI).
- USB-C de 5 V para gravação/bancada, com diodo ideal para não brigar com o PoE. Proteção com fusível PTC e TVS. Regulador de 3,3 V e 1 A.
- Conector de 4 pinos para o radar, buzzer, LED, botão.
- Tamanho-alvo: cerca de 70 × 50 mm, duas camadas. O módulo PoE e o RJ45 aumentam a placa, e a área isolada do PoE precisa de 2 mm de afastamento.

## Rede
O dispositivo precisa estar sempre na rede, porque é o servidor que reconhece.
- **Ethernet com PoE (decidido):** controlador W5500 por SPI, conector RJ45 com magnéticos integrados (HR911105A ou equivalente). Porta do switch na VLAN de IoT, separada da rede dos residentes.
- **Wi-Fi 2,4 GHz como reserva:** se o link Ethernet cair, o firmware tenta o Wi-Fi.
- Sem rede: a placa guarda os eventos (radar e hora) e reenvia quando a conexão volta. As fotos ficam só na memória e são descartadas depois de 2 minutos, para não acumular imagens sem tratamento.

## Integração com o sistema
O dispositivo não acessa o sistema nem o Supabase. Ele só manda fotos para o `servico-reconhecimento/` no servidor local; o agente local, que só faz conexões de saída, envia os eventos ao sistema com o `SECURITY_AGENT_TOKEN` do PRD. Se alguém abrir a placa, não encontra credencial do sistema.

Fluxo:
```
radar → ESP32-S3 → fotos (HTTP) → servico-reconhecimento (servidor local) → agente local → POST /api/seguranca/eventos → sistema → telas
                 ← resultado (MQTT cmd) ←
```

O que chega ao sistema a cada passagem:
```json
{
  "resident_id": "uuid de residents, ou null",
  "direcao": "entrada",
  "ocorrido_em": "2026-11-30T18:42:07-03:00",
  "confianca": 0.94,
  "residente_ativo": true,
  "dispositivo_id": "acesso-facial-A1B2C3"
}
```

Banco, seguindo o PRD:
- `access_events` (PRD): pessoa, porta, sentido, data e hora, resultado; acrescentar `confianca` e `dispositivo_id` para este caso.
- Rostos: `residents.foto_rosto_path` e `biometria_autorizada_em` (PRD). Se a escolha for guardar só o vetor do rosto (ver LGPD abaixo), ele fica no servidor local, não no Supabase.

"Residente cadastrado" é quem tem rosto cadastrado e está com `status = 'Ativo'` e `habilitado = true` em `residents`. Um ex-morador que ainda tem rosto salvo aparece como reconhecido, mas não ativo.

Telas no sistema: quem está em casa agora (última direção de cada residente), histórico por pessoa e alerta de não cadastrado.

## LGPD
Biometria facial é dado pessoal sensível.
- Consentimento por escrito de cada residente no cadastro do rosto.
- Guardar só o vetor do rosto (embedding), não a foto, depois do cadastro. *Diverge do PRD, que guarda a foto em bucket privado (RF-51); ver consolidação, item 3.1.*
- Pessoas não cadastradas: guardar a foto por quanto tempo? **a definir** (sugestão: 7 dias, depois apagar automaticamente).
- Aviso visível de câmera no corredor.

## Custo
- Custo-alvo: **a definir**. Estimativa de componentes: R$ 220 a R$ 330 por placa com PoE, sem contar a fabricação da PCB.
- Quantidade: 1 equipamento com 2 placas iguais (mais 1 de reserva no pedido de fabricação, que costuma vir em lotes de 5).

## Perguntas em aberto
1. Qual é a iluminação do corredor à noite?
2. Qual é o modelo do switch ou injetor PoE (802.3af/at ou passivo)? As duas pontas do corredor têm cabo?
3. O sistema de tags da fechadura tem algum registro ou API? Se tiver, dá para cruzar "tag usada" com "rosto visto".
4. Quantos residentes, mais ou menos, vão ser cadastrados?
5. Fotos de não cadastrados: guardar por quanto tempo?

## Critérios de aceite
- [ ] Reconhece residente cadastrado andando em ritmo normal no corredor, com acerto de pelo menos 95% de dia.
- [ ] Registra direção (entrada/saída) corretamente.
- [ ] Evento aparece no sistema em até 3 s depois da passagem.
- [ ] Pessoa não cadastrada gera evento "não cadastrado", sem falso reconhecimento.
- [ ] Volta a funcionar sozinho depois de queda de energia ou de Wi-Fi.
