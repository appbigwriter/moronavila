"""Confere a configuração do agente antes de ele subir (e, a pedido, de um arquivo .env).

Recusa o que deixaria o agente inseguro ou mudo sem avisar: segredo de exemplo ("TROCAR"),
token curto, SISTEMA_URL em http fora da máquina (o token viajaria em claro), métricas expostas
fora do loopback sem token, números inválidos. O que é só estranho vira aviso.

Uso:  python -m agente.configuracao caminho/do/.env     (sai com 1 se houver erro)
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Mapping
from urllib.parse import urlparse

LOOPBACK = {"localhost", "127.0.0.1", "::1"}
EXEMPLOS = {"", "TROCAR", "changeme", "senha", "password", "admin", "1234"}
TOKEN_MIN = 16
NIVEIS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}


def _inteiro(env: Mapping[str, str], nome: str, lo: int, hi: int, erros: list[str]) -> int | None:
    bruto = env.get(nome)
    if bruto in (None, ""):
        return None
    try:
        v = int(bruto)
    except ValueError:
        erros.append(f"{nome}={bruto!r} não é um número inteiro")
        return None
    if not lo <= v <= hi:
        erros.append(f"{nome}={v} fora de {lo} a {hi}")
        return None
    return v


def verificar(env: Mapping[str, str]) -> tuple[list[str], list[str]]:
    """Devolve (erros, avisos)."""
    erros: list[str] = []
    avisos: list[str] = []

    url = env.get("SISTEMA_URL", "")
    if not url or "SEU-DOMINIO" in url:
        erros.append("SISTEMA_URL não definida (ou ainda é a do exemplo)")
    else:
        p = urlparse(url)
        if p.scheme not in ("http", "https") or not p.hostname:
            erros.append(f"SISTEMA_URL={url!r} não é uma URL http(s)")
        elif p.scheme == "http":
            if p.hostname in LOOPBACK:
                avisos.append("SISTEMA_URL em http (só aceitável em teste local)")
            else:
                erros.append("SISTEMA_URL em http fora da máquina: o token do agente viajaria em claro; use https")

    token = env.get("SECURITY_AGENT_TOKEN", "")
    if token.strip() in EXEMPLOS:
        erros.append("SECURITY_AGENT_TOKEN vazio ou de exemplo")
    elif len(token) < TOKEN_MIN:
        erros.append(f"SECURITY_AGENT_TOKEN com menos de {TOKEN_MIN} caracteres")

    if env.get("MQTT_USUARIO", ""):
        if env.get("MQTT_SENHA", "").strip() in EXEMPLOS:
            erros.append("MQTT_SENHA vazia ou de exemplo, com MQTT_USUARIO definido")
    else:
        avisos.append("MQTT sem usuário: o broker aceita qualquer cliente (ver US-07, usuário e senha no Mosquitto)")
    _inteiro(env, "MQTT_PORTA", 1, 65535, erros)

    porta = _inteiro(env, "METRICAS_PORTA", 0, 65535, erros)
    mtoken = env.get("METRICAS_TOKEN", "")
    if mtoken and len(mtoken) < TOKEN_MIN:
        erros.append(f"METRICAS_TOKEN com menos de {TOKEN_MIN} caracteres")
    if porta and env.get("METRICAS_HOST", "127.0.0.1") not in LOOPBACK and not mtoken:
        erros.append("métricas expostas fora do loopback (METRICAS_HOST) sem METRICAS_TOKEN")

    _inteiro(env, "SINCRONIZAR_A_CADA_S", 10, 86400, erros)
    _inteiro(env, "FILA_MAX", 0, 10_000_000, erros)

    if env.get("LOG_FORMATO", "json").lower() not in ("json", "texto"):
        avisos.append(f"LOG_FORMATO={env.get('LOG_FORMATO')!r} desconhecido: vale texto")
    if env.get("LOG_NIVEL", "INFO").upper() not in NIVEIS:
        avisos.append(f"LOG_NIVEL={env.get('LOG_NIVEL')!r} desconhecido: vale INFO")

    if env.get("GRAVADOR", "frigate") != "arquivos":
        faltam = [n for n in ("FRIGATE_ROSTOS_LISTAR", "FRIGATE_ROSTOS_ADICIONAR", "FRIGATE_ROSTOS_REMOVER")
                  if not env.get(n)]
        if faltam:
            avisos.append("API de rostos do Frigate sem configurar (" + ", ".join(faltam) +
                          "): a sincronização da biblioteca vai falhar até confirmar a versão instalada")
    return erros, avisos


def ler_env(texto: str) -> dict[str, str]:
    """Lê um arquivo no formato do agente.exemplo.env (CHAVE=valor, # comentário)."""
    env: dict[str, str] = {}
    for linha in texto.splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        k, v = linha.split("=", 1)
        env[k.strip()] = v.strip().strip("\"'")
    return env


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print(__doc__.split("\n\n")[-1].strip(), file=sys.stderr)
        return 2
    try:
        env = ler_env(Path(argv[0]).read_text(encoding="utf-8"))
    except OSError as e:
        print(f"não consegui ler {argv[0]}: {e}", file=sys.stderr)
        return 2
    erros, avisos = verificar(env)
    for e in erros:
        print("ERRO:  " + e)
    for a in avisos:
        print("aviso: " + a)
    print(f"{len(env)} variável(is); {len(erros)} erro(s), {len(avisos)} aviso(s)")
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main())
