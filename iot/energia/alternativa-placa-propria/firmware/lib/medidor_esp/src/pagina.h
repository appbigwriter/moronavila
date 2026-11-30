// Página local da placa (porta 80) e configuração por AP no primeiro uso.
//  - Modo AP (sem configuração ou botão BOOT segurado): formulário aberto na rede
//    "MoronaVila-medidor-XXXX", com portal cativo.
//  - Modo normal: tudo pede usuário "admin" e a senha da página.
//    GET  /               leituras, sinal, último envio, versão, botões
//    GET  /api/leituras   o mesmo em JSON
//    GET  /config         formulário (senhas em branco = manter as atuais)
//    POST /salvar         grava e reinicia
//    POST /reiniciar
//    GET  /pzem           modo instalação (gravar endereço, UM PZEM no barramento)
//    POST /pzem/endereco  novo=N
#pragma once

#include <Arduino.h>
#include <WebServer.h>
#include <fila.h>
#include <functional>
#include <modbus_pzem.h>

#include "config.h"
#include "persistencia.h"

struct CanalAoVivo {
  bool ok = false;
  pzem::Leitura leitura{};
  pzem::Erro erro = pzem::Erro::CURTA;
  uint32_t lidoEmMs = 0;
  uint32_t falhas = 0;
};

struct Situacao {
  String id;
  const char* versao = "";
  Config* cfg = nullptr;
  persistencia::Estado* estado = nullptr;
  CanalAoVivo* vivo = nullptr;  // N_CANAIS
  fila::Fila* fila = nullptr;
  bool modoAp = false;
  bool mqttConectado = false;
  bool redePresente = false;
  uint32_t ultimoEnvioEpoch = 0;
  uint32_t ultimoEnvioMs = 0;
};

struct Acoes {
  std::function<void(const Config&)> salvarEReiniciar;
  std::function<void()> reiniciar;
  std::function<pzem::Erro(uint8_t)> trocarEndereco;
};

void iniciarPagina(WebServer& srv, Situacao& sit, Acoes& acoes);

// JSON de /api/leituras (também usado no log serial)
String jsonLeituras(const Situacao& sit);
