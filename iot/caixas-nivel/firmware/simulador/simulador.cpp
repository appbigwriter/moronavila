// Simulador da logica das bombas (placa de baixo: B1, B2, B3) para teste manual no PC.
// Usa a mesma lib/logica do firmware; nada de Arduino, rede ou GPIO.
//
// Uso:  simulador.exe cenarios/b1_enche_a_r.txt      (le o arquivo)
//       simulador.exe                                (le comandos da entrada padrao)
// Comandos (um por linha; "#" comeca comentario):
//   r <abaixo15|15_60|60_95|cheia|incoerente>   nivel da caixa R informado pela placa de cima
//   semcima                                     a placa de cima deixa de dar noticia
//   comcima                                     a placa de cima volta a dar noticia
//   a <pct>   b <pct>                           nivel das cisternas A e B (0-100); "a invalido" = laco aberto
//   boia_a <0|1>   boia_b <0|1>                 boias de nivel minimo (1 = tem agua); passam a valer como mapeadas
//   reserva <nenhuma|b1|b2|ambas>               quem a B3 pode substituir
//   exclusivas <0|1>
//   corrente <b1|b2|b3> <amperes>               corrente do motor quando ligado (padrao 5 A)
//   emperra <b1|b2|b3> <0|1>                    1 = rele liga mas o motor nao gira (corrente 0)
//   liga <b1|b2|b3> <min>                       comando manual do aplicativo (0 = tempo maximo)
//   desliga <b1|b2|b3>    auto <b1|b2|b3>    reset <b1|b2|b3>
//   t <segundos>                                avanca o relogio (passos de 100 ms, como a placa)
//   min <minutos>                               o mesmo, em minutos
//   estado                                      imprime o estado atual
// Cada mudanca de rele, bloqueio ou alerta sai com a hora simulada.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "controle.h"

using namespace cn;

namespace {

const uint32_t PASSO_MS = 100;
const char* const NOME_B[3] = {"B1", "B2", "B3"};

struct Sim {
  ControleBaixo ctl;
  ConfigBaixo cfg;
  EntradasBaixo e;
  bool com_cima = true;
  NivelR r = NivelR::Entre60e95;
  float amperes[3] = {5, 5, 5};
  bool emperrada[3] = {false, false, false};
  uint32_t agora = 10UL * 60 * 1000;  // comeca depois do intervalo de partida do boot
  uint32_t recebido_em = 0;
  Saida saida[3];
  Saida anterior[3];
  uint32_t alertas_anterior = 0;
  uint32_t eventos_anterior[3] = {0, 0, 0};

  Sim() {
    ConfigBomba* todas[3] = {&cfg.b1, &cfg.b2, &cfg.b3};
    for (ConfigBomba* b : todas) {
      b->i_parada_a = 0.5f;
      b->i_seca_a = 3.0f;
      b->i_max_a = 9.0f;
    }
    e.valido = true;
    e.cist_a.valida = e.cist_b.valida = true;
    e.cist_a.pct = e.cist_b.pct = 80;
    for (int i = 0; i < 3; i++) e.corrente_valida[i] = true;
    ctl.configurar(cfg);
    ctl.iniciar(0);
    recebido_em = agora;
  }

  void hora(char* out, size_t n) const {
    unsigned s = agora / 1000;
    snprintf(out, n, "%02u:%02u:%02u", s / 3600, (s / 60) % 60, s % 60);
  }

  static void alertasTexto(uint32_t al, char* out, size_t n) {
    out[0] = 0;
    for (int i = 0; i < N_ALERTAS; i++)
      if (al & (1u << i)) {
        if (out[0]) strncat(out, ",", n - strlen(out) - 1);
        strncat(out, nomeAlerta(i), n - strlen(out) - 1);
      }
    if (!out[0]) snprintf(out, n, "-");
  }

  void imprimeEstado() const {
    char h[16], al[256];
    hora(h, sizeof h);
    alertasTexto(ctl.alertas(), al, sizeof al);
    const FuncaoB3 f = ctl.funcaoB3();
    printf("[%s] estado: R=%s A=%.0f%% B=%.0f%% noticia=%s B3=%s\n", h, nomeNivelR(r), e.cist_a.pct, e.cist_b.pct,
           ctl.noticiaRecente() ? "sim" : "nao",
           f == FuncaoB3::ComoB1 ? "como B1" : f == FuncaoB3::ComoB2 ? "como B2" : "parada");
    for (int i = 0; i < 3; i++)
      printf("           %s: %s bloqueio=%s modo=%s falha=%s ultimo=%s\n", NOME_B[i],
             saida[i].liga ? "LIGADA" : "desligada", saida[i].bloqueia ? "sim" : "nao", nomeModo(ctl.b[i].modo()),
             nomeFalha(ctl.b[i].falha()), nomeMotivo(ctl.b[i].ultimoMotivo()));
    printf("           alertas: %s\n", al);
  }

  void passo() {
    if (com_cima) recebido_em = agora;
    e.cima.recebida = true;
    e.cima.recebido_em = recebido_em;
    e.cima.r = r;
    for (int i = 0; i < 3; i++) e.corrente[i] = (ctl.b[i].ligada() && !emperrada[i]) ? amperes[i] : 0.0f;
    ctl.passo(e, agora, saida);
    char h[16];
    hora(h, sizeof h);
    for (int i = 0; i < 3; i++) {
      if (ctl.b[i].contadorEventos() != eventos_anterior[i] || saida[i].liga != anterior[i].liga ||
          saida[i].bloqueia != anterior[i].bloqueia) {
        const bool falhou = ctl.b[i].falha() != Falha::Nenhuma;
        if (ctl.b[i].contadorEventos() == eventos_anterior[i] && saida[i].liga == anterior[i].liga) {
          printf("[%s] %s bloqueio NF %s\n", h, NOME_B[i], saida[i].bloqueia ? "acionado" : "liberado");
          anterior[i] = saida[i];
          continue;
        }
        printf("[%s] %s %s%s  motivo=%s%s%s\n", h, NOME_B[i], saida[i].liga ? "LIGOU" : "desligou",
               saida[i].bloqueia ? " (bloqueio NF acionado)" : "", nomeMotivo(ctl.b[i].ultimoMotivo()),
               falhou ? " falha=" : "", falhou ? nomeFalha(ctl.b[i].falha()) : "");
        eventos_anterior[i] = ctl.b[i].contadorEventos();
        anterior[i] = saida[i];
      }
    }
    if (ctl.alertas() != alertas_anterior) {
      char al[256];
      alertasTexto(ctl.alertas(), al, sizeof al);
      printf("[%s] alertas: %s\n", h, al);
      alertas_anterior = ctl.alertas();
    }
    agora += PASSO_MS;
  }

  void avanca(uint32_t ms) {
    for (uint32_t t = 0; t < ms; t += PASSO_MS) passo();
  }
};

int indiceBomba(const char* s) {
  if (!strcmp(s, "b1")) return 0;
  if (!strcmp(s, "b2")) return 1;
  if (!strcmp(s, "b3")) return 2;
  return -1;
}

bool lerNivelR(const char* s, NivelR& out) {
  struct P {
    const char* n;
    NivelR v;
  };
  const P tab[] = {{"abaixo15", NivelR::Abaixo15}, {"15_60", NivelR::Entre15e60}, {"60_95", NivelR::Entre60e95},
                   {"cheia", NivelR::Cheia},       {"incoerente", NivelR::Incoerente}};
  for (const P& p : tab)
    if (!strcmp(s, p.n)) {
      out = p.v;
      return true;
    }
  return false;
}

bool erro(int num, const char* m) {
  printf("linha %d: %s\n", num, m);
  return false;
}

bool executa(Sim& s, char* linha, int num) {
  char* c = strchr(linha, '#');
  if (c) *c = 0;
  char cmd[32] = "", a1[32] = "", a2[32] = "";
  const int n = sscanf(linha, "%31s %31s %31s", cmd, a1, a2);
  if (n <= 0) return true;
  const int b = (n >= 2) ? indiceBomba(a1) : -1;

  if (!strcmp(cmd, "r")) {
    if (n < 2 || !lerNivelR(a1, s.r)) return erro(num, "r: abaixo15, 15_60, 60_95, cheia ou incoerente");
  } else if (!strcmp(cmd, "semcima")) {
    s.com_cima = false;
  } else if (!strcmp(cmd, "comcima")) {
    s.com_cima = true;
  } else if (!strcmp(cmd, "a") || !strcmp(cmd, "b")) {
    LeituraNivel& l = cmd[0] == 'a' ? s.e.cist_a : s.e.cist_b;
    if (n < 2) return erro(num, "a/b: informe o percentual ou 'invalido'");
    if (!strcmp(a1, "invalido")) {
      l.valida = false;
    } else {
      l.valida = true;
      l.pct = (float)atof(a1);
    }
  } else if (!strcmp(cmd, "boia_a") || !strcmp(cmd, "boia_b")) {
    if (n < 2) return erro(num, "boia: 0 ou 1");
    const bool tem = atoi(a1) != 0;
    if (cmd[5] == 'a') {
      s.e.boia_a_mapeada = true;
      s.e.boia_a_tem_agua = tem;
    } else {
      s.e.boia_b_mapeada = true;
      s.e.boia_b_tem_agua = tem;
    }
  } else if (!strcmp(cmd, "reserva")) {
    if (n < 2) return erro(num, "reserva: nenhuma, b1, b2 ou ambas");
    s.cfg.reserva = !strcmp(a1, "b1")      ? Reserva::SoB1
                    : !strcmp(a1, "b2")    ? Reserva::SoB2
                    : !strcmp(a1, "ambas") ? Reserva::Ambas
                                           : Reserva::Nenhuma;
    s.ctl.configurar(s.cfg);
  } else if (!strcmp(cmd, "exclusivas")) {
    s.cfg.exclusivas = n >= 2 && atoi(a1) != 0;
    s.ctl.configurar(s.cfg);
  } else if (!strcmp(cmd, "corrente")) {
    if (b < 0 || n < 3) return erro(num, "corrente <b1|b2|b3> <amperes>");
    s.amperes[b] = (float)atof(a2);
  } else if (!strcmp(cmd, "emperra")) {
    if (b < 0 || n < 3) return erro(num, "emperra <b1|b2|b3> <0|1>");
    s.emperrada[b] = atoi(a2) != 0;
  } else if (!strcmp(cmd, "liga")) {
    if (b < 0 || n < 3) return erro(num, "liga <b1|b2|b3> <min>");
    s.ctl.b[b].comandoLiga(s.agora, (uint32_t)atoi(a2));
  } else if (!strcmp(cmd, "desliga")) {
    if (b < 0) return erro(num, "desliga <b1|b2|b3>");
    s.ctl.b[b].comandoDesliga();
  } else if (!strcmp(cmd, "auto")) {
    if (b < 0) return erro(num, "auto <b1|b2|b3>");
    s.ctl.b[b].comandoAuto();
  } else if (!strcmp(cmd, "reset")) {
    if (b < 0) return erro(num, "reset <b1|b2|b3>");
    s.ctl.b[b].resetarFalha();
  } else if (!strcmp(cmd, "t")) {
    if (n < 2) return erro(num, "t <segundos>");
    s.avanca((uint32_t)(atof(a1) * 1000));
  } else if (!strcmp(cmd, "min")) {
    if (n < 2) return erro(num, "min <minutos>");
    s.avanca((uint32_t)(atof(a1) * 60000));
  } else if (!strcmp(cmd, "estado")) {
    s.passo();
    s.imprimeEstado();
  } else {
    return erro(num, "comando desconhecido");
  }
  return true;
}

}  // namespace

int main(int argc, char** argv) {
  FILE* f = stdin;
  if (argc > 1) {
    f = fopen(argv[1], "r");
    if (!f) {
      fprintf(stderr, "nao abriu %s\n", argv[1]);
      return 2;
    }
  }
  Sim s;
  char linha[256];
  int num = 0, erros = 0;
  while (fgets(linha, sizeof linha, f)) {
    num++;
    if (!executa(s, linha, num)) erros++;
  }
  if (f != stdin) fclose(f);
  return erros ? 1 : 0;
}
