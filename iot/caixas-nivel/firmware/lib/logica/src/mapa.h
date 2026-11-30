// Mapa das 24 entradas digitais (fica na NVS como texto, editavel na pagina local).
//
// Formato: 24 itens separados por virgula, na ordem das entradas 1..24.
//   c1_30 .. c8_30   sensor de 30% da caixa de servico 1..8
//   c1_90 .. c8_90   sensor de 90% da caixa de servico 1..8
//   r15 r60 r95      sensores da caixa R
//   boia_r           boia de nivel minimo da caixa R (cima)
//   press_b4         pressostato da saida da B4 (cima)
//   boia_a boia_b    boias de nivel minimo das cisternas (baixo)
//   press_b1         pressostato da saida da B1 (baixo)
//   -                entrada sem uso
// Prefixo "!" inverte a entrada. Sem prefixo, nivel baixo no pino (coletor
// aberto do XKC-Y25 NPN conduzindo, ou contato fechado) = verdadeiro, ou seja,
// "tem agua" para sensores e boias e "pressao alta" para pressostatos.
#pragma once
#include <stdint.h>
#include <string.h>

namespace cn {

constexpr int N_ENTRADAS = 24;

enum class Func : uint8_t {
  Nenhuma, Caixa30, Caixa90, R15, R60, R95, BoiaR, PressB4, BoiaA, BoiaB, PressB1
};

struct ItemMapa {
  Func func = Func::Nenhuma;
  uint8_t caixa = 0;     // 0..7 para Caixa30/Caixa90
  bool invertida = false;
};

// Mapas padrao do projeto-placa.md
static const char* const MAPA_PADRAO_CIMA =
    "c1_30,c1_90,c2_30,c2_90,c3_30,c3_90,c4_30,c4_90,c5_30,c5_90,c6_30,c6_90,"
    "c7_30,c7_90,c8_30,c8_90,r15,r60,r95,boia_r,press_b4,-,-,-";
static const char* const MAPA_PADRAO_BAIXO =
    "boia_a,boia_b,press_b1,-,-,-,-,-,-,-,-,-,-,-,-,-,-,-,-,-,-,-,-,-";

inline bool itemDeTexto(const char* t, size_t n, ItemMapa& it) {
  it = ItemMapa();
  if (n && t[0] == '!') {
    it.invertida = true;
    t++;
    n--;
  }
  auto ig = [&](const char* s) { return strlen(s) == n && strncmp(t, s, n) == 0; };
  if (n == 0 || ig("-")) return true;
  if (n == 5 && t[0] == 'c' && t[1] >= '1' && t[1] <= '8' && t[2] == '_') {
    it.caixa = (uint8_t)(t[1] - '1');
    if (t[3] == '3' && t[4] == '0') { it.func = Func::Caixa30; return true; }
    if (t[3] == '9' && t[4] == '0') { it.func = Func::Caixa90; return true; }
    return false;
  }
  if (ig("r15")) it.func = Func::R15;
  else if (ig("r60")) it.func = Func::R60;
  else if (ig("r95")) it.func = Func::R95;
  else if (ig("boia_r")) it.func = Func::BoiaR;
  else if (ig("press_b4")) it.func = Func::PressB4;
  else if (ig("boia_a")) it.func = Func::BoiaA;
  else if (ig("boia_b")) it.func = Func::BoiaB;
  else if (ig("press_b1")) it.func = Func::PressB1;
  else return false;
  return true;
}

// Retorna false (e nao altera 'mapa') se o texto tiver item desconhecido ou
// quantidade diferente de 24.
inline bool lerMapa(const char* texto, ItemMapa mapa[N_ENTRADAS]) {
  ItemMapa tmp[N_ENTRADAS];
  int i = 0;
  const char* p = texto;
  while (true) {
    const char* fim = strchr(p, ',');
    size_t n = fim ? (size_t)(fim - p) : strlen(p);
    while (n && (*p == ' ')) { p++; n--; }
    while (n && p[n - 1] == ' ') n--;
    if (i >= N_ENTRADAS || !itemDeTexto(p, n, tmp[i])) return false;
    i++;
    if (!fim) break;
    p = fim + 1;
  }
  if (i != N_ENTRADAS) return false;
  for (int k = 0; k < N_ENTRADAS; k++) mapa[k] = tmp[k];
  return true;
}

}  // namespace cn
