// Pagina local com senha (HTTP Basic, usuario "admin") e /api/leituras.
// Serve tambem no modo AP de configuracao (primeiro uso).
// Candidato a ir para a biblioteca comum, ver docs/pendencias.md.
#pragma once

#include <Arduino.h>
#include <ArduinoJson.h>
#include <WebServer.h>

#include <functional>

#include "AguaConfig.h"

namespace agua {

class PaginaLocal {
 public:
  using Leituras = std::function<void(JsonDocument&)>;

  PaginaLocal(WebServer& srv, Config& cfg, Leituras leituras)
      : srv_(srv), cfg_(cfg), leituras_(leituras) {}

  // modo_ap: qualquer endereco desconhecido volta para "/" (portal cativo)
  void begin(bool modo_ap);

 private:
  bool autenticar();
  void raiz();
  void api();
  void configurar();
  void reiniciar();

  WebServer& srv_;
  Config& cfg_;
  Leituras leituras_;
  bool modo_ap_ = false;
};

}  // namespace agua
