"""servidor/setup.sh com um `docker` falso no PATH (não precisa de Docker nem de rede)."""
import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]  # iot/acesso-facial
BASH = shutil.which("bash")
if BASH and "system32" in BASH.lower():  # bash.exe do WSL não serve para este teste
    BASH = None

pytestmark = pytest.mark.skipif(not BASH, reason="bash não encontrado")

DOCKER_FALSO = """#!/usr/bin/env bash
echo "$@" >> "$FAKE_LOG"
case "$1 $2" in
  "compose version") [ "${FAKE_SEM_COMPOSE:-0}" = 1 ] && exit 1 || exit 0 ;;
  "compose config") [ "${FAKE_COMPOSE_RUIM:-0}" = 1 ] && { echo "erro de yaml" >&2; exit 1; } || exit 0 ;;
  "compose up") exit 0 ;;
  "network inspect") [ "${FAKE_REDE:-0}" = 1 ] && exit 0 || exit 1 ;;
  "network create") exit 0 ;;
esac
[ "$1" = info ] && { [ "${FAKE_SEM_DAEMON:-0}" = 1 ] && exit 1 || exit 0; }
exit 0
"""


@pytest.fixture
def ambiente(tmp_path):
    proj = tmp_path / "acesso-facial"
    (proj / "servidor").mkdir(parents=True)
    (proj / "agente").mkdir()
    for nome in ("setup.sh", "frigate.env.exemplo", "frigate.config.exemplo.yml", "docker-compose.yml"):
        shutil.copy(RAIZ / "servidor" / nome, proj / "servidor" / nome)
    shutil.copy(RAIZ / "agente" / "agente.exemplo.env", proj / "agente" / "agente.exemplo.env")
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    d = bin_ / "docker"
    d.write_bytes(DOCKER_FALSO.encode())
    d.chmod(d.stat().st_mode | stat.S_IEXEC)
    log = tmp_path / "docker.log"
    log.write_text("")

    def rodar(*args, **env):
        e = dict(os.environ, FAKE_LOG=str(log), PATH=f"{bin_}{os.pathsep}{os.environ['PATH']}")
        e.update({k: str(v) for k, v in env.items()})
        p = subprocess.run([BASH, str(proj / "servidor" / "setup.sh"), *args], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", env=e, timeout=60)
        return p.returncode, p.stdout + p.stderr, log.read_text()

    return proj, rodar


def test_sintaxe_do_script():
    assert subprocess.run([BASH, "-n", str(RAIZ / "servidor" / "setup.sh")]).returncode == 0


def test_primeira_execucao_cria_arquivos_e_aponta_o_que_falta(ambiente):
    proj, rodar = ambiente
    cod, saida, _ = rodar(FAKE_REDE=1)
    assert cod == 1
    assert (proj / "servidor" / "frigate.env").exists()
    assert (proj / "servidor" / "config" / "config.yml").exists()
    assert (proj / "servidor" / "gravacoes").is_dir()
    assert (proj / "agente" / "agente.env").exists()
    assert "preencher valores de exemplo em frigate.env" in saida
    assert "SENHA_DAS_CAMERAS" not in saida  # não imprime os valores, só os números das linhas
    assert "Ainda falta algo" in saida


def test_nao_sobrescreve_arquivo_existente(ambiente):
    proj, rodar = ambiente
    (proj / "servidor").joinpath("frigate.env").write_text("FRIGATE_RTSP_USUARIO=meu\n")
    rodar(FAKE_REDE=1)
    assert (proj / "servidor" / "frigate.env").read_text() == "FRIGATE_RTSP_USUARIO=meu\n"


def _preencher(proj):
    (proj / "servidor" / "frigate.env").write_text("FRIGATE_RTSP_USUARIO=u\nFRIGATE_IP_C1=10.0.0.1\n")
    (proj / "agente" / "agente.env").write_text("SISTEMA_URL=https://x.example\nGRAVADOR=arquivos\n")


def test_tudo_preenchido_passa_e_nao_sobe_sem_pedir(ambiente):
    proj, rodar = ambiente
    _preencher(proj)
    cod, saida, log = rodar(FAKE_REDE=1)
    assert cod == 0 and "Tudo pronto" in saida
    assert "compose up" not in log


def test_subir_roda_compose_up(ambiente):
    proj, rodar = ambiente
    _preencher(proj)
    cod, _, log = rodar("--subir", FAKE_REDE=1)
    assert cod == 0 and "compose up -d" in log


def test_rede_ausente_falha_e_criar_rede_resolve(ambiente):
    proj, rodar = ambiente
    _preencher(proj)
    cod, saida, _ = rodar(FAKE_REDE=0)
    assert cod == 1 and "rede moronavila_iot não existe" in saida
    cod, _, log = rodar("--criar-rede", FAKE_REDE=0)
    assert cod == 0 and "network create moronavila_iot" in log


def test_compose_invalido_e_reportado(ambiente):
    proj, rodar = ambiente
    _preencher(proj)
    cod, saida, _ = rodar(FAKE_REDE=1, FAKE_COMPOSE_RUIM=1)
    assert cod == 1 and "docker compose config falhou" in saida and "erro de yaml" in saida


def test_docker_sem_daemon_ou_sem_compose_sai_com_2(ambiente):
    _, rodar = ambiente
    assert rodar(FAKE_SEM_DAEMON=1)[0] == 2
    assert rodar(FAKE_SEM_COMPOSE=1)[0] == 2


def test_opcao_desconhecida(ambiente):
    _, rodar = ambiente
    assert rodar("--foo")[0] == 2
