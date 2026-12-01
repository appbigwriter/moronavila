"""Camada isolada da biblioteca de rostos do gravador.

O resto do agente só conhece `GravadorRostos`. Trocar de Frigate por outro
serviço (ex.: InsightFace) é escrever outro adaptador.
"""
from __future__ import annotations

import json
import logging
import re
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Protocol

from .modelos import nome_rosto_valido

NOME_SEGURO = re.compile(r"[A-Za-z0-9_-]{1,100}")

log = logging.getLogger(__name__)


class GravadorRostos(Protocol):
    def listar(self) -> set[str]:
        """Nomes de rosto hoje na biblioteca do gravador."""

    def adicionar(self, nome: str, imagem: bytes) -> None:
        """Cadastra (ou acrescenta) uma foto para o nome."""

    def remover(self, nome: str) -> None:
        """Apaga o nome e suas fotos (RF-54)."""


class AdaptadorNaoConfigurado(RuntimeError):
    pass


def _exigir_nome_valido(nome: str) -> None:
    if not nome_rosto_valido(nome):
        raise ValueError(f"nome de rosto fora do padrão: {nome!r}")


def _exigir_nome_seguro(nome: str) -> None:
    """Para o gravador em pastas: o nome vira nome de pasta, então só o charset seguro."""
    if not (isinstance(nome, str) and NOME_SEGURO.fullmatch(nome)):
        raise ValueError(f"nome de rosto inseguro: {nome!r}")


def nomes_da_resposta(corpo) -> set[str]:
    """Extrai os nomes de rosto da resposta de "listar".

    Aceita as formas prováveis (A CONFIRMAR qual a versão instalada usa): objeto
    cujas chaves são os nomes, lista de nomes, lista de objetos com `name`/`nome`,
    ou objeto com a lista dentro de `faces`/`rostos`.
    """
    if isinstance(corpo, dict):
        for chave in ("faces", "rostos"):
            if chave in corpo and isinstance(corpo[chave], (dict, list)):
                return nomes_da_resposta(corpo[chave])
        return {str(k) for k in corpo}
    if isinstance(corpo, list):
        nomes: set[str] = set()
        for item in corpo:
            if isinstance(item, str):
                nomes.add(item)
            elif isinstance(item, dict) and isinstance(item.get("name") or item.get("nome"), str):
                nomes.add(item.get("name") or item.get("nome"))
            else:
                raise ValueError(f"item da lista de rostos não reconhecido: {item!r}")
        return nomes
    raise ValueError(f"resposta de rostos não reconhecida: {type(corpo).__name__}")


def corpo_multipart(campo: str, nome_arquivo: str, imagem: bytes, limite: str) -> bytes:
    """Corpo multipart/form-data com um arquivo JPEG. `nome_arquivo` já vem validado."""
    cabecalho = (f"--{limite}\r\nContent-Disposition: form-data; name=\"{campo}\"; "
                 f"filename=\"{nome_arquivo}.jpg\"\r\nContent-Type: image/jpeg\r\n\r\n")
    return cabecalho.encode() + imagem + f"\r\n--{limite}--\r\n".encode()


class FrigateRostosAConfirmar:
    """ADAPTADOR A CONFIRMAR.

    A API de rostos do Frigate muda entre versões e não foi verificada contra
    a versão que será instalada. Por isso nenhum caminho está embutido: as três
    rotas vêm de variáveis de ambiente (FRIGATE_ROSTOS_LISTAR, _ADICIONAR,
    _REMOVER), com `{nome}` como marcador, e o formato de envio/resposta abaixo
    é uma suposição. Confirmar na documentação e no /api/docs da versão
    instalada (ver docs/pendencias.md) antes de ligar em produção.

    Ajustes que não exigem mudar código quando a versão for diferente:
      - `metodo_remover` (FRIGATE_ROSTOS_REMOVER_METODO): "POST" (padrão) ou "DELETE";
      - `campo_arquivo` (FRIGATE_ROSTOS_CAMPO_ARQUIVO): nome do campo multipart da foto ("file");
      - a resposta de "listar" pode ser objeto, lista de nomes ou lista de objetos
        (ver `nomes_da_resposta`).
    O nome do rosto é sempre validado (letras, números, "_" e "-") e codificado
    na URL, então um id estranho vindo do sistema não vira caminho nem cabeçalho.
    """

    def __init__(self, base_url: str, listar: str, adicionar: str, remover: str,
                 timeout: float = 20.0, metodo_remover: str = "POST",
                 campo_arquivo: str = "file"):
        if not (listar and adicionar and remover):
            raise AdaptadorNaoConfigurado(
                "Defina FRIGATE_ROSTOS_LISTAR, FRIGATE_ROSTOS_ADICIONAR e "
                "FRIGATE_ROSTOS_REMOVER depois de confirmar a API na versão instalada.")
        metodo = (metodo_remover or "POST").upper()
        if metodo not in ("POST", "DELETE"):
            raise AdaptadorNaoConfigurado(f"FRIGATE_ROSTOS_REMOVER_METODO deve ser POST ou DELETE, não {metodo!r}")
        if not campo_arquivo.isidentifier():
            raise AdaptadorNaoConfigurado(f"campo do arquivo inválido: {campo_arquivo!r}")
        self.base = base_url.rstrip("/")
        self.listar_path, self.add_path, self.rm_path = listar, adicionar, remover
        self.timeout = timeout
        self.metodo_remover = metodo
        self.campo_arquivo = campo_arquivo

    def _url(self, caminho: str, nome: str | None = None) -> str:
        if nome is not None:
            caminho = caminho.format(nome=urllib.parse.quote(nome, safe=""))
        return self.base + caminho

    def listar(self) -> set[str]:
        with urllib.request.urlopen(self._url(self.listar_path), timeout=self.timeout) as r:
            return nomes_da_resposta(json.load(r))

    def adicionar(self, nome: str, imagem: bytes) -> None:
        _exigir_nome_valido(nome)
        # SUPOSIÇÃO: multipart com um campo de arquivo. Confirmar.
        limite = "----mvagente"
        req = urllib.request.Request(
            self._url(self.add_path, nome), method="POST",
            data=corpo_multipart(self.campo_arquivo, nome, imagem, limite),
            headers={"Content-Type": f"multipart/form-data; boundary={limite}"})
        urllib.request.urlopen(req, timeout=self.timeout).close()

    def remover(self, nome: str) -> None:
        _exigir_nome_valido(nome)
        # SUPOSIÇÃO: sem corpo. Confirmar (pode pedir corpo JSON).
        req = urllib.request.Request(self._url(self.rm_path, nome),
                                     data=b"" if self.metodo_remover == "POST" else None,
                                     method=self.metodo_remover)
        urllib.request.urlopen(req, timeout=self.timeout).close()


class GravadorEmArquivos:
    """Substituto para teste sem Frigate: guarda as fotos em uma pasta."""

    def __init__(self, pasta: str | Path):
        self.pasta = Path(pasta)
        self.pasta.mkdir(parents=True, exist_ok=True)

    def listar(self) -> set[str]:
        return {p.name for p in self.pasta.iterdir() if p.is_dir()}

    def adicionar(self, nome: str, imagem: bytes) -> None:
        _exigir_nome_seguro(nome)
        d = self.pasta / nome
        d.mkdir(exist_ok=True)
        (d / f"{len(list(d.iterdir()))}.jpg").write_bytes(imagem)

    def remover(self, nome: str) -> None:
        _exigir_nome_seguro(nome)
        d = self.pasta / nome
        if d.is_dir():
            for f in d.iterdir():
                f.unlink()
            d.rmdir()
