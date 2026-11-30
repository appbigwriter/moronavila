# Registro de entrada e saída por reconhecimento facial

Câmeras IP PoE comuns ao longo do corredor de acesso (jardim e lateral da casa), com reconhecimento facial no servidor local de segurança. Registram quem entra e quem sai, residente ou visitante, e confirmam a identidade com duas câmeras por sentido. Não abrem a porta: a fechadura continua com a tag dos residentes.

| Item | Definição |
|---|---|
| Hardware | 4 câmeras IP PoE externas 4 MP (2 por sentido); sem placa própria |
| Alimentação | PoE pelo switch do rack, no banco de baterias / no-break do rack |
| Reconhecimento | gravador (Frigate) no servidor local de segurança |
| Integração | agente local → `POST /api/seguranca/eventos` (PRD) |

Requisitos: [docs/requisitos.md](docs/requisitos.md). A versão anterior, com placas ESP32-S3 próprias, foi descartada e está em `docs/descartado/`.

As pastas `firmware/` e `hardware/` deste projeto não são mais usadas; ficam até o usuário decidir apagá-las.

## Cuidados

Biometria é dado sensível (LGPD). Aviso de câmera no corredor e prazo curto para imagens de pessoas não identificadas.
