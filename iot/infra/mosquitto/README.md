# Mosquitto

`mosquitto.conf` está em modo de desenvolvimento: aceita conexões anônimas na porta 1883 sem TLS. Serve para a bancada e a rede interna de testes.

Antes de instalar dispositivos de verdade:
- criar usuários com `mosquitto_passwd` e trocar `allow_anonymous true` por `password_file`;
- definir ACL por dispositivo (cada um só publica no próprio tópico);
- colocar os ESP32 numa rede/VLAN separada da rede de hóspedes.
