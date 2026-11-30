# Mosquitto

Em produção, o broker roda no **servidor local de segurança** previsto no projeto da rede (VLAN 40), não na VPS: a VLAN 40 não tem saída para a internet, e só o servidor local fala com o sistema. Este diretório serve para a bancada e de modelo para esse servidor.

`mosquitto.conf` está em modo de desenvolvimento: aceita conexões anônimas na porta 1883 sem TLS. Serve para a bancada e a rede interna de testes.

Antes de instalar dispositivos de verdade:
- criar usuários com `mosquitto_passwd` e trocar `allow_anonymous true` por `password_file`;
- definir ACL por dispositivo (cada um só publica no próprio tópico);
- os ESP32 ficam na VLAN 40, separada das redes de moradores e de visitantes;
- o agente local assina com sessão persistente e QoS 1, para não perder leituras.
