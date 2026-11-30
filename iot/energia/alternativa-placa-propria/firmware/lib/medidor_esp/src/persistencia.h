// Persistência no LittleFS: estado dos canais (total acumulado) e a fila de 7 dias.
#pragma once

#include <Arduino.h>
#include <acumulado.h>
#include <fila.h>

namespace persistencia {

constexpr uint8_t N_CANAIS = fila::MAX_CANAIS;

struct Estado {
  acumulado::Canal canais[N_CANAIS];
  uint32_t epochGravacao = 0;  // hora da última gravação (0 = sem hora)
};

bool iniciar();  // monta o LittleFS (formata na primeira vez)

// Gravação atômica (arquivo temporário + rename): uma queda no meio não perde o anterior.
bool gravarEstado(const Estado& e);
bool lerEstado(Estado& e);

// Fila num arquivo de tamanho fixo: cabeçalho + capacidade x registro.
class ArquivoFila : public fila::Armazenamento {
 public:
  explicit ArquivoFila(const char* caminho) : _caminho(caminho) {}
  bool lerCabecalho(fila::Cabecalho& c) override;
  bool gravarCabecalho(const fila::Cabecalho& c) override;
  bool lerRegistro(uint32_t posicao, fila::Registro& r) override;
  bool gravarRegistro(uint32_t posicao, const fila::Registro& r) override;

 private:
  bool escrever(size_t deslocamento, const void* dados, size_t n);
  bool ler(size_t deslocamento, void* dados, size_t n);
  const char* _caminho;
};

}  // namespace persistencia
