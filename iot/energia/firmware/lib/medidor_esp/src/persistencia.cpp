#include "persistencia.h"

#include <LittleFS.h>
#include <modbus_pzem.h>

namespace persistencia {

namespace {

constexpr const char* ARQ_ESTADO = "/estado.bin";
constexpr const char* ARQ_ESTADO_TMP = "/estado.tmp";
constexpr uint32_t MAGICA_ESTADO = 0x45535431u;  // "EST1"

struct Envelope {
  uint32_t magica;
  uint32_t tamanho;
  Estado estado;
  uint16_t crc;
};

uint16_t crcEstado(const Estado& e) {
  return pzem::crc16(reinterpret_cast<const uint8_t*>(&e), sizeof(Estado));
}

}  // namespace

bool iniciar() { return LittleFS.begin(true); }

bool gravarEstado(const Estado& e) {
  Envelope env{};
  env.magica = MAGICA_ESTADO;
  env.tamanho = sizeof(Estado);
  env.estado = e;
  env.crc = crcEstado(e);
  File f = LittleFS.open(ARQ_ESTADO_TMP, "w");
  if (!f) return false;
  size_t n = f.write(reinterpret_cast<const uint8_t*>(&env), sizeof(env));
  f.close();
  if (n != sizeof(env)) return false;
  LittleFS.remove(ARQ_ESTADO);
  return LittleFS.rename(ARQ_ESTADO_TMP, ARQ_ESTADO);
}

bool lerEstado(Estado& e) {
  const char* caminho = LittleFS.exists(ARQ_ESTADO) ? ARQ_ESTADO : ARQ_ESTADO_TMP;
  File f = LittleFS.open(caminho, "r");
  if (!f) return false;
  Envelope env{};
  size_t n = f.read(reinterpret_cast<uint8_t*>(&env), sizeof(env));
  f.close();
  if (n != sizeof(env) || env.magica != MAGICA_ESTADO || env.tamanho != sizeof(Estado) ||
      env.crc != crcEstado(env.estado)) {
    return false;
  }
  e = env.estado;
  return true;
}

// ------------------------------------------------------------------ fila em arquivo

bool ArquivoFila::escrever(size_t deslocamento, const void* dados, size_t n) {
  if (!LittleFS.exists(_caminho)) {
    File novo = LittleFS.open(_caminho, "w");
    if (!novo) return false;
    novo.close();
  }
  File f = LittleFS.open(_caminho, "r+");
  if (!f) return false;
  // estende o arquivo com zeros até o ponto de escrita, se preciso
  if (f.size() < deslocamento) {
    f.seek(f.size());
    uint8_t zeros[32] = {0};
    size_t falta = deslocamento - f.size();
    while (falta > 0) {
      size_t pedaco = falta < sizeof(zeros) ? falta : sizeof(zeros);
      if (f.write(zeros, pedaco) != pedaco) {
        f.close();
        return false;
      }
      falta -= pedaco;
    }
  }
  bool ok = f.seek(deslocamento) && f.write(static_cast<const uint8_t*>(dados), n) == n;
  f.close();
  return ok;
}

bool ArquivoFila::ler(size_t deslocamento, void* dados, size_t n) {
  File f = LittleFS.open(_caminho, "r");
  if (!f) return false;
  bool ok = f.size() >= deslocamento + n && f.seek(deslocamento) &&
            f.read(static_cast<uint8_t*>(dados), n) == n;
  f.close();
  return ok;
}

bool ArquivoFila::lerCabecalho(fila::Cabecalho& c) { return ler(0, &c, sizeof(c)); }

bool ArquivoFila::gravarCabecalho(const fila::Cabecalho& c) { return escrever(0, &c, sizeof(c)); }

bool ArquivoFila::lerRegistro(uint32_t posicao, fila::Registro& r) {
  return ler(sizeof(fila::Cabecalho) + static_cast<size_t>(posicao) * sizeof(fila::Registro), &r, sizeof(r));
}

bool ArquivoFila::gravarRegistro(uint32_t posicao, const fila::Registro& r) {
  return escrever(sizeof(fila::Cabecalho) + static_cast<size_t>(posicao) * sizeof(fila::Registro), &r,
                  sizeof(r));
}

}  // namespace persistencia
