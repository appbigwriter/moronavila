// Fila circular de envios (lógica pura). Guarda até 7 dias de registros de 5 em 5 min
// enquanto o broker estiver fora; quando cheia, o mais antigo é descartado.
// O meio físico (arquivo no LittleFS, memória nos testes) fica atrás de Armazenamento.
#pragma once

#include <stdint.h>

namespace fila {

constexpr uint8_t MAX_CANAIS = 8;
constexpr uint32_t CAPACIDADE_7_DIAS = 7u * 24u * 12u;  // 2016 registros de 5 min
constexpr uint32_t MAGICA = 0x46494C41u;                 // "FILA"

struct Registro {
  uint32_t ts;      // hora (epoch, UTC); 0 = placa ainda sem hora certa
  uint8_t ativos;   // bit i = canal i+1 configurado
  uint8_t reservado[3];
  int64_t wh[MAX_CANAIS];  // total acumulado de cada canal, Wh
};

struct Cabecalho {
  uint32_t magica;
  uint32_t capacidade;
  uint32_t inicio;      // posição do registro mais antigo
  uint32_t quantidade;  // registros guardados
};

class Armazenamento {
 public:
  virtual ~Armazenamento() = default;
  virtual bool lerCabecalho(Cabecalho& c) = 0;
  virtual bool gravarCabecalho(const Cabecalho& c) = 0;
  virtual bool lerRegistro(uint32_t posicao, Registro& r) = 0;
  virtual bool gravarRegistro(uint32_t posicao, const Registro& r) = 0;
};

class Fila {
 public:
  Fila(Armazenamento& meio, uint32_t capacidade) : _meio(meio), _capacidade(capacidade) {}

  // Lê o cabeçalho; se não existir ou não bater com a capacidade, começa vazia.
  bool iniciar();
  // Põe no fim. Cheia: descarta o mais antigo. Retorna false só se o meio falhar.
  bool inserir(const Registro& r);
  // Mais antigo, sem tirar.
  bool frente(Registro& r);
  // Tira o mais antigo (depois de enviado).
  bool remover();

  uint32_t tamanho() const { return _cab.quantidade; }
  uint32_t capacidade() const { return _capacidade; }
  bool vazia() const { return _cab.quantidade == 0; }
  uint32_t descartados() const { return _descartados; }

 private:
  Armazenamento& _meio;
  uint32_t _capacidade;
  Cabecalho _cab{MAGICA, 0, 0, 0};
  uint32_t _descartados = 0;
};

}  // namespace fila
