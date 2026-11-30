"""Camada isolada da biblioteca de rostos do gravador.

O resto do agente só conhece `GravadorRostos`. Trocar de Frigate por outro
serviço (ex.: InsightFace) é escrever outro adaptador.
"""
from __future__ import annotations

import json
import logging
import urllib.request
from pathlib import Path
from typing import Protocol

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


class FrigateRostosAConfirmar:
    """ADAPTADOR A CONFIRMAR.

    A API de rostos do Frigate muda entre versões e não foi verificada contra
    a versão que será instalada. Por isso nenhum caminho está embutido: as três
    rotas vêm de variáveis de ambiente (FRIGATE_ROSTOS_LISTAR, _ADICIONAR,
    _REMOVER), com `{nome}` como marcador, e o formato de envio/resposta abaixo
    é uma suposição. Confirmar na documentação e no /api/docs da versão
    instalada (ver docs/pendencias.md) antes de ligar em produção.
    """

    def __init__(self, base_url: str, listar: str, adicionar: str, remover: str,
                 timeout: float = 20.0):
        if not (listar and adicionar and remover):
            raise AdaptadorNaoConfigurado(
                "Defina FRIGATE_ROSTOS_LISTAR, FRIGATE_ROSTOS_ADICIONAR e "
                "FRIGATE_ROSTOS_REMOVER depois de confirmar a API na versão instalada.")
        self.base = base_url.rstrip("/")
        self.listar_path, self.add_path, self.rm_path = listar, adicionar, remover
        self.timeout = timeout

    def listar(self) -> set[str]:
        with urllib.request.urlopen(self.base + self.listar_path, timeout=self.timeout) as r:
            corpo = json.load(r)
        # SUPOSIÇÃO: objeto cujas chaves são os nomes, ou lista de nomes.
        return set(corpo.keys() if isinstance(corpo, dict) else corpo)

    def adicionar(self, nome: str, imagem: bytes) -> None:
        # SUPOSIÇÃO: multipart com campo "file". Confirmar.
        limite = "----mvagente"
        corpo = (f"--{limite}\r\nContent-Disposition: form-data; name=\"file\"; "
                 f"filename=\"{nome}.jpg\"\r\nContent-Type: image/jpeg\r\n\r\n").encode() \
            + imagem + f"\r\n--{limite}--\r\n".encode()
        req = urllib.request.Request(
            self.base + self.add_path.format(nome=nome), data=corpo, method="POST",
            headers={"Content-Type": f"multipart/form-data; boundary={limite}"})
        urllib.request.urlopen(req, timeout=self.timeout).close()

    def remover(self, nome: str) -> None:
        # SUPOSIÇÃO: POST sem corpo. Confirmar (pode ser DELETE ou corpo JSON).
        req = urllib.request.Request(self.base + self.rm_path.format(nome=nome),
                                     data=b"", method="POST")
        urllib.request.urlopen(req, timeout=self.timeout).close()


class GravadorEmArquivos:
    """Substituto para teste sem Frigate: guarda as fotos em uma pasta."""

    def __init__(self, pasta: str | Path):
        self.pasta = Path(pasta)
        self.pasta.mkdir(parents=True, exist_ok=True)

    def listar(self) -> set[str]:
        return {p.name for p in self.pasta.iterdir() if p.is_dir()}

    def adicionar(self, nome: str, imagem: bytes) -> None:
        d = self.pasta / nome
        d.mkdir(exist_ok=True)
        (d / f"{len(list(d.iterdir()))}.jpg").write_bytes(imagem)

    def remover(self, nome: str) -> None:
        d = self.pasta / nome
        if d.is_dir():
            for f in d.iterdir():
                f.unlink()
            d.rmdir()
