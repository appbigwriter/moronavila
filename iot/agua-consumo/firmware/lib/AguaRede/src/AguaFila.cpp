#include "AguaFila.h"

#include <LittleFS.h>

namespace agua {

namespace {
const char* ARQ = "/fila.jsonl";
const char* TMP = "/fila.tmp";
// corta em lote para nao reescrever o arquivo a cada linha nova
constexpr size_t FOLGA = 100;
}  // namespace

bool FilaLeituras::begin() {
  ok_ = LittleFS.begin(true);
  linhas_ = ok_ ? contar() : 0;
  return ok_;
}

size_t FilaLeituras::contar() {
  File f = LittleFS.open(ARQ, "r");
  if (!f) return 0;
  size_t n = 0;
  while (f.available()) {
    if (f.read() == '\n') n++;
  }
  f.close();
  return n;
}

bool FilaLeituras::adicionar(const String& linha) {
  if (!ok_) return false;
  File f = LittleFS.open(ARQ, "a");
  if (!f) return false;
  f.print(linha);
  f.print('\n');
  f.close();
  linhas_++;
  if (linhas_ > MAX_LINHAS + FOLGA) cortar_antigas();
  return true;
}

void FilaLeituras::cortar_antigas() {
  size_t pular = linhas_ > MAX_LINHAS ? linhas_ - MAX_LINHAS : 0;
  File in = LittleFS.open(ARQ, "r");
  File out = LittleFS.open(TMP, "w");
  if (!in || !out) return;
  size_t n = 0;
  while (in.available()) {
    String l = in.readStringUntil('\n');
    if (n++ >= pular && l.length()) {
      out.print(l);
      out.print('\n');
    }
  }
  in.close();
  out.close();
  LittleFS.remove(ARQ);
  LittleFS.rename(TMP, ARQ);
  linhas_ = contar();
}

size_t FilaLeituras::esvaziar(const std::function<bool(const String&)>& enviar) {
  if (!ok_ || linhas_ == 0) return 0;
  File in = LittleFS.open(ARQ, "r");
  if (!in) return 0;
  size_t enviadas = 0;
  bool falhou = false;
  File out;
  while (in.available()) {
    String l = in.readStringUntil('\n');
    if (!l.length()) continue;
    if (!falhou && enviar(l)) {
      enviadas++;
      continue;
    }
    if (!falhou) {
      falhou = true;
      out = LittleFS.open(TMP, "w");
    }
    if (out) {
      out.print(l);
      out.print('\n');
    }
  }
  in.close();
  if (falhou) {
    if (out) out.close();
    LittleFS.remove(ARQ);
    LittleFS.rename(TMP, ARQ);
  } else {
    LittleFS.remove(ARQ);
  }
  linhas_ = falhou ? contar() : 0;
  return enviadas;
}

}  // namespace agua
