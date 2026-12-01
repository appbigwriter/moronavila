# Procedimentos: conferência do kWh, troca de aparelho e perguntas do instalador

Rascunho de 01/12/2026, escrito só com o que está em `guia-instalacao.md`, `requisitos.md`, `rede-tuya.md` e no serviço `integracao-tuya`. Nada foi testado com aparelho real; o que depende de bancada está marcado "a confirmar".

## Conferência de precisão do kWh (teste A1, passo a passo)

O Alpha-705 não se calibra pelo sistema: o que se faz é conferir a leitura contra uma referência e registrar o erro.

1. Escolha uma carga resistiva de potência conhecida (chuveiro desligado do teste, ou aquecedor/lâmpadas somando uns 1000 W) e um medidor de referência (alicate wattímetro ou medidor de tomada de boa classe).
2. Anote o `acumulado` do aparelho (pelo serviço ou pelo `status()` do `tinytuya`) e a leitura da referência.
3. Ligue a carga por um período longo, de pelo menos 2 horas, para o erro de arredondamento do kWh não pesar.
4. Anote os dois totais de novo. Erro = (aparelho − referência) ÷ referência.
5. Compare também `w` instantâneo com a potência da carga e a tensão `v` com um multímetro (aparelho em 127 V).
6. Registre os números em `requisitos.md` junto do critério correspondente. O limite aceitável é decisão a tomar; o PRD não fixa um percentual.
7. Aproveite o teste para anotar o DP de energia, sua escala e se ele é total ou incremento (`tipo_energia`), que o `config.toml` exige.

## Troca de aparelho (queimou, resetou ou foi substituído)

1. Anote o `acumulado` do aparelho velho e a hora, se ele ainda responde.
2. Desenergize o circuito e troque o aparelho (eletricista). Ajuste as proteções para 127 V no app antes de ligar a carga.
3. Pareie o novo com internet liberada só para o MAC dele, na VLAN 40, na conta da administração. Dê o mesmo nome de circuito.
4. Rode `python -m tinytuya wizard`, reserve o IP no DHCP e atualize `dev_id`, IP e `local_key` no `config.toml` do mesmo medidor e canal. Bloqueie a internet de novo.
5. O acumulado do aparelho novo começa perto de zero. O serviço e o sistema tratam total que diminui como novo ponto de partida, sem consumo negativo; o consumo entre o último valor do aparelho velho e a troca fica sem medição (aparece como leitura estimada no fechamento).
6. Se o aparelho novo muda o código do medidor, cadastre-o em `iot_devices` e feche/abra o ponto em `iot_meter_points` (um ponto ativo por canal).
7. Confira o tópico `estado` e uma telemetria com carga conhecida.

## Perguntas do instalador

- **O aparelho desarma ao ligar a carga.** Proteção ainda em 220 V. Ajuste subtensão e sobretensão para 127 V.
- **Posso usar o corte remoto do app para suspender um residente?** Não. É proibido pelos requisitos; o serviço só lê.
- **O chuveiro é 220 V bifásico.** O aparelho não aceita (L+L). Decisão por circuito na US-23.
- **O aparelho sumiu do app depois de bloquear a internet.** Esperado na opção A de `rede-tuya.md`; o sistema lê pela rede local.
- **A `local_key` parou de funcionar.** Ela muda a cada pareamento. Refaça o `wizard`.
- **Sinal fraco dentro do quadro.** A caixa metálica atrapalha o Wi-Fi de 2,4 GHz; ponha um AP perto do quadro.
- **Faltou energia, o total some?** A confirmar no teste A1: se o acumulado sobrevive à queda.
- **Quanto demora a aparecer no sistema?** Uma telemetria a cada 5 minutos.
