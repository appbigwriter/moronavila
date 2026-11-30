// Fila de leituras em LittleFS para quando o broker estiver fora (ate 7 dias
// de envios a cada 5 min = 2016 linhas JSON). A linha mais antiga sai primeiro.
// Candidato a ir para a biblioteca comum, ver docs/pendencias.md.
#pragma once

#include <Arduino.h>

#include <functional>

namespace agua {

class FilaLeituras {
 public:
  static constexpr size_t MAX_LINHAS = 7 * 24 * 12;

  bool begin();
  bool adicionar(const String& linha);
  // Envia as linhas da mais antiga para a mais nova; para no primeiro envio
  // que falhar e mantem o que nao foi enviado. Devolve quantas enviou.
  size_t esvaziar(const std::function<bool(const String&)>& enviar);
  size_t tamanho() const { return linhas_; }

 private:
  void cortar_antigas();
  size_t contar();
  bool ok_ = false;
  size_t linhas_ = 0;
};

}  // namespace agua
