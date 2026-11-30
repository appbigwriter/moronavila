#include "hora.h"

#include <stdio.h>

namespace hora {

namespace {

// Dias desde 1970-01-01 -> ano, mês, dia (algoritmo de Howard Hinnant, calendário civil).
void civil(int64_t dias, int& ano, unsigned& mes, unsigned& dia) {
  dias += 719468;
  const int64_t era = (dias >= 0 ? dias : dias - 146096) / 146097;
  const unsigned doe = static_cast<unsigned>(dias - era * 146097);
  const unsigned yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
  const unsigned doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
  const unsigned mp = (5 * doy + 2) / 153;
  dia = doy - (153 * mp + 2) / 5 + 1;
  mes = mp < 10 ? mp + 3 : mp - 9;
  ano = static_cast<int>(static_cast<int64_t>(yoe) + era * 400 + (mes <= 2 ? 1 : 0));
}

}  // namespace

bool formatarBrasilia(uint32_t epochUtc, char* buf, size_t tam) {
  if (!horaValida(epochUtc) || tam < 26) return false;
  const int64_t local = static_cast<int64_t>(epochUtc) + FUSO_BRASILIA_S;
  const int64_t dias = local / 86400;
  const unsigned seg = static_cast<unsigned>(local % 86400);
  int ano;
  unsigned mes, dia;
  civil(dias, ano, mes, dia);
  snprintf(buf, tam, "%04d-%02u-%02uT%02u:%02u:%02u-03:00", ano, mes, dia, seg / 3600, (seg / 60) % 60,
           seg % 60);
  return true;
}

}  // namespace hora
