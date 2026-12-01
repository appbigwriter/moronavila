#!/usr/bin/env bash
# Prepara o servidor de segurança (Frigate + agente) para subir com Docker.
#
# Uso:  ./setup.sh [--criar-rede] [--subir]
#   (sem opções)   confere o Docker, cria as pastas e copia os arquivos de exemplo que faltam,
#                  valida o docker-compose.yml e lista o que ainda precisa ser preenchido.
#   --criar-rede   cria a rede externa `moronavila_iot` se ela não existir (só para testar
#                  isolado; em produção a rede é a do Mosquitto de iot/infra/mosquitto).
#   --subir        depois de tudo certo, roda `docker compose up -d`.
#
# Nunca sobrescreve arquivo existente, nunca gera senha nem token: quem preenche é você.
# Sai com 0 se está pronto, 1 se falta algo (o que falta é impresso), 2 se o Docker não serve.
set -u

AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AGENTE="$AQUI/../agente"
REDE="${IOT_REDE:-moronavila_iot}"
CRIAR_REDE=0
SUBIR=0
for a in "$@"; do
  case "$a" in
    --criar-rede) CRIAR_REDE=1 ;;
    --subir) SUBIR=1 ;;
    -h|--help) sed -n '2,13p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "opção desconhecida: $a (use --help)" >&2; exit 2 ;;
  esac
done

PENDENTE=0
ok()   { echo "[ok]    $*"; }
falta() { echo "[falta] $*"; PENDENTE=1; }
info() { echo "[info]  $*"; }

# 1. Docker e Compose
if ! command -v docker >/dev/null 2>&1; then
  echo "[erro]  docker não encontrado no PATH. Instale o Docker Engine e o plugin compose." >&2
  exit 2
fi
if ! docker compose version >/dev/null 2>&1; then
  echo "[erro]  o plugin 'docker compose' não responde (Compose v2 é necessário)." >&2
  exit 2
fi
if ! docker info >/dev/null 2>&1; then
  echo "[erro]  o serviço do Docker não responde. Inicie-o e tente de novo." >&2
  exit 2
fi
ok "docker e compose respondem"

# 2. Pastas
mkdir -p "$AQUI/config" "$AQUI/gravacoes"
ok "pastas config/ e gravacoes/ prontas (gravacoes: aponte FRIGATE_GRAVACOES para o HD de 4 TB)"

# 3. Arquivos de exemplo (só copia se o destino não existir)
copiar() {
  local origem="$1" destino="$2"
  if [ -e "$destino" ]; then
    ok "$(basename "$destino") já existe (mantido)"
  else
    cp "$origem" "$destino" && info "criado $(basename "$destino") a partir do exemplo"
  fi
}
copiar "$AQUI/frigate.env.exemplo" "$AQUI/frigate.env"
copiar "$AQUI/frigate.config.exemplo.yml" "$AQUI/config/config.yml"
copiar "$AGENTE/agente.exemplo.env" "$AGENTE/agente.env"

# 4. Valores que ainda são de exemplo
marcadores() {
  # imprime as linhas não comentadas que ainda trazem TROCAR, SEU-, USUARIO_DAS, SENHA_DAS ou IP_DA_CAMERA (os exemplos)
  grep -nE '^[A-Za-z_]+=.*(TROCAR|SEU-|USUARIO_DAS|SENHA_DAS|IP_DA_CAMERA)' "$1" 2>/dev/null | grep -v '^[0-9]*:#'
}
for f in "$AQUI/frigate.env" "$AGENTE/agente.env"; do
  m="$(marcadores "$f")"
  if [ -n "$m" ]; then
    falta "preencher valores de exemplo em ${f#"$AQUI"/}:"
    echo "$m" | sed 's/=.*/=.../; s/^/          linha /'
  else
    ok "$(basename "$f") sem valores de exemplo"
  fi
done
if grep -q "FRIGATE_ROSTOS_LISTAR=$" "$AGENTE/agente.env" 2>/dev/null && ! grep -q "^GRAVADOR=arquivos" "$AGENTE/agente.env"; then
  falta "agente.env: FRIGATE_ROSTOS_LISTAR/ADICIONAR/REMOVER vazios (confira a API de rostos do Frigate instalado)"
fi

# 5. Rede
if docker network inspect "$REDE" >/dev/null 2>&1; then
  ok "rede $REDE existe"
elif [ "$CRIAR_REDE" = 1 ]; then
  docker network create "$REDE" >/dev/null && info "rede $REDE criada (modo de teste isolado)"
else
  falta "rede $REDE não existe: suba o Mosquitto de iot/infra/mosquitto ou rode com --criar-rede para testar isolado"
fi

# 6. O compose enxerga tudo?
if (cd "$AQUI" && docker compose config -q >/dev/null 2>"$AQUI/.compose-erro.tmp"); then
  ok "docker-compose.yml válido"
else
  falta "docker compose config falhou: $(head -c 400 "$AQUI/.compose-erro.tmp" | tr '\n' ' ')"
fi
rm -f "$AQUI/.compose-erro.tmp"

# 7. Resultado
if [ "$PENDENTE" != 0 ]; then
  echo
  echo "Ainda falta algo (veja acima). Corrija e rode ./setup.sh de novo."
  exit 1
fi
echo
echo "Tudo pronto."
if [ "$SUBIR" = 1 ]; then
  (cd "$AQUI" && docker compose up -d) || exit 1
  info "no ar. Logs: docker compose logs -f agente   |   interface do Frigate: http://127.0.0.1:5000"
else
  info "para subir: ./setup.sh --subir   (ou: docker compose up -d)"
fi
exit 0
