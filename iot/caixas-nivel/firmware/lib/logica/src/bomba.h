// Logica pura de uma bomba: partida, parada, protecoes e conferencia pela corrente.
#pragma once
#include <stdint.h>

namespace cn {

enum class Modo : uint8_t { Auto, ManualLiga, ManualDesliga };

enum class Falha : uint8_t { Nenhuma, NaoPartiu, Seco, Sobrecorrente, TempoMaximoRepetido };

// Motivo da ultima mudanca (vai para iot_bomba_eventos.motivo)
enum class Motivo : uint8_t {
  Nenhum,
  PartidaAuto,       // condicao automatica atendida
  PartidaManual,     // comando do aplicativo
  Concluido,         // destino cheio
  Protecao,          // origem baixa, sensor invalido, boia minima
  SemPermissao,      // sem noticia recente da placa de cima (B1) ou nivel incoerente
  TempoMaximo,       // ligada alem do tempo maximo
  ManualDesliga,     // comando do aplicativo
  ManualFim,         // fim do tempo pedido no comando manual
  FalhaNaoPartiu,    // comando dado e a corrente nao apareceu
  FalhaSeco,         // corrente baixa demais com a bomba ligada (rodando a seco)
  FalhaSobrecorrente,// corrente alta demais (travada)
  RecusadoProtecao,  // pedido manual recusado por protecao
  RecusadoIntervalo, // pedido manual recusado: intervalo minimo entre partidas
  Inibido,           // outra bomba esta partindo ou ligada (intertravamento)
};

struct ConfigBomba {
  uint32_t tempo_max_ms = 30UL * 60 * 1000;
  uint32_t intervalo_min_ms = 5UL * 60 * 1000;  // entre um desligamento e a proxima partida
  float i_parada_a = 0.3f;    // abaixo disto o motor nao esta girando
  float i_seca_a = 0.0f;      // entre i_parada e i_seca por t_anomalia: rodando a seco (0 = desativado)
  float i_max_a = 0.0f;       // acima disto por t_anomalia: travada/sobrecarga (0 = desativado)
  uint32_t t_partida_ms = 5000;   // tempo para a corrente aparecer depois do comando
  uint32_t t_anomalia_ms = 10000; // persistencia de corrente fora da faixa
  uint8_t max_paradas_tempo = 2;  // paradas seguidas por tempo maximo ate travar em falha (0 = desativado)
};

// O que o controle da placa informa a cada passo
struct Condicoes {
  bool quer_ligar = false;    // condicao automatica de partida
  bool deve_parar = false;    // destino cheio (ou pressostato)
  bool protecao = false;      // impede e interrompe; aciona o rele de bloqueio
  bool sem_permissao = false; // impede e interrompe so o automatico; nao aciona bloqueio
  bool inibido = false;       // intertravamento com outra bomba: impede so a partida
  bool corrente_valida = false;
  float corrente_a = 0;
};

struct Saida {
  bool liga = false;      // rele NA (comando)
  bool bloqueia = false;  // rele NF em serie (bloqueio)
};

class Bomba {
 public:
  Bomba() = default;
  void configurar(const ConfigBomba& c) { _cfg = c; }
  const ConfigBomba& config() const { return _cfg; }

  // No boot a bomba conta como "acabou de desligar": respeita o intervalo minimo.
  void iniciar(uint32_t agora);

  Saida passo(const Condicoes& c, uint32_t agora);

  // Comandos do aplicativo
  void comandoLiga(uint32_t agora, uint32_t minutos);
  void comandoDesliga();
  void comandoAuto();
  void resetarFalha();

  bool ligada() const { return _ligada; }
  Modo modo() const { return _modo; }
  Falha falha() const { return _falha; }
  Motivo ultimoMotivo() const { return _motivo; }
  uint32_t ligouEm() const { return _ligou_em; }
  uint32_t desligouEm() const { return _desligou_em; }
  // Muda a cada partida/parada; o chamador usa para gerar eventos.
  uint32_t contadorEventos() const { return _eventos; }
  // Dados da ultima operacao completa (para o evento de desligamento)
  uint32_t ultimaDuracaoMs() const { return _ultima_duracao; }
  float correnteMediaA() const { return _n_corr ? _soma_corr / _n_corr : 0.0f; }

 private:
  void liga(uint32_t agora, Motivo m);
  void desliga(uint32_t agora, Motivo m);

  ConfigBomba _cfg;
  Modo _modo = Modo::Auto;
  Falha _falha = Falha::Nenhuma;
  Motivo _motivo = Motivo::Nenhum;
  bool _ligada = false;
  uint32_t _ligou_em = 0, _desligou_em = 0, _manual_fim = 0;
  uint32_t _anomalia_desde = 0;
  bool _em_anomalia = false;
  uint32_t _eventos = 0, _ultima_duracao = 0;
  uint8_t _tmax_seguidas = 0;  // paradas por tempo maximo sem outra parada no meio
  float _soma_corr = 0;
  uint32_t _n_corr = 0;
};

const char* nomeMotivo(Motivo m);
const char* nomeFalha(Falha f);
const char* nomeModo(Modo m);

}  // namespace cn
