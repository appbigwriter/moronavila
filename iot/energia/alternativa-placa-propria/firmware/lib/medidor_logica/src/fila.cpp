#include "fila.h"

namespace fila {

bool Fila::iniciar() {
  Cabecalho lido{};
  if (_meio.lerCabecalho(lido) && lido.magica == MAGICA && lido.capacidade == _capacidade &&
      lido.inicio < _capacidade && lido.quantidade <= _capacidade) {
    _cab = lido;
    return true;
  }
  _cab = Cabecalho{MAGICA, _capacidade, 0, 0};
  return _meio.gravarCabecalho(_cab);
}

bool Fila::inserir(const Registro& r) {
  if (_capacidade == 0) return false;
  uint32_t fim = (_cab.inicio + _cab.quantidade) % _capacidade;
  if (!_meio.gravarRegistro(fim, r)) return false;
  if (_cab.quantidade == _capacidade) {
    _cab.inicio = (_cab.inicio + 1) % _capacidade;  // sobrescreveu o mais antigo
    _descartados++;
  } else {
    _cab.quantidade++;
  }
  return _meio.gravarCabecalho(_cab);
}

bool Fila::frente(Registro& r) {
  if (_cab.quantidade == 0) return false;
  return _meio.lerRegistro(_cab.inicio, r);
}

bool Fila::remover() {
  if (_cab.quantidade == 0) return false;
  _cab.inicio = (_cab.inicio + 1) % _capacidade;
  _cab.quantidade--;
  return _meio.gravarCabecalho(_cab);
}

}  // namespace fila
