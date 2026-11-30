"""Configuração do serviço (arquivo TOML; ver config.exemplo.toml)."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

GRANDEZAS = ("energia", "potencia", "corrente", "tensao")


class ConfigInvalida(ValueError):
    pass


@dataclass
class DP:
    """Um data point do aparelho: número e casas decimais (valor bruto / 10**escala)."""

    dp: str | None
    escala: int | None
    unidade: str = ""

    @property
    def definido(self) -> bool:
        return self.dp is not None and self.escala is not None


@dataclass
class Disjuntor:
    medidor: str        # id no tópico MQTT (moronavila/energia/<medidor>/...)
    canal: int          # 1 a 8, como em iot_meter_points.canal
    dev_id: str
    ip: str
    local_key: str
    versao: float = 3.3
    nome: str = ""


@dataclass
class Config:
    mqtt_host: str
    mqtt_porta: int
    mqtt_usuario: str
    mqtt_senha: str
    intervalo_leitura_s: int
    intervalo_envio_s: int
    pasta_dados: Path
    tipo_energia: str
    dps: dict[str, DP]
    atualizar_dps: list[int]
    disjuntores: list[Disjuntor] = field(default_factory=list)


def _dp(bruto: dict, nome: str) -> DP:
    d = bruto.get(nome, {})
    dp = d.get("dp")
    escala = d.get("escala")
    return DP(str(dp) if dp not in (None, "") else None, int(escala) if escala not in (None, "") else None,
              d.get("unidade", ""))


def carregar(caminho: str | Path) -> Config:
    with open(caminho, "rb") as f:
        b = tomllib.load(f)
    mqtt = b.get("mqtt", {})
    srv = b.get("servico", {})
    ap = b.get("aparelho", {})
    dps = {n: _dp(ap.get("dps", {}), n) for n in GRANDEZAS}
    disj = [
        Disjuntor(
            medidor=str(d["medidor"]), canal=int(d.get("canal", 1)), dev_id=str(d["dev_id"]), ip=str(d["ip"]),
            local_key=str(d["local_key"]), versao=float(d.get("versao", 3.3)), nome=str(d.get("nome", "")),
        )
        for d in b.get("disjuntor", [])
    ]
    cfg = Config(
        mqtt_host=str(mqtt.get("host", "")), mqtt_porta=int(mqtt.get("porta", 1883)),
        mqtt_usuario=str(mqtt.get("usuario", "")), mqtt_senha=str(mqtt.get("senha", "")),
        intervalo_leitura_s=int(srv.get("intervalo_leitura_s", 60)),
        intervalo_envio_s=int(srv.get("intervalo_envio_s", 300)),
        pasta_dados=Path(srv.get("pasta_dados", "dados")),
        tipo_energia=str(ap.get("tipo_energia", "")),
        dps=dps,
        atualizar_dps=[int(x) for x in ap.get("atualizar_dps", [])],
        disjuntores=disj,
    )
    validar(cfg)
    return cfg


def validar(cfg: Config) -> None:
    erros = []
    if not cfg.mqtt_host:
        erros.append("mqtt.host vazio")
    if not cfg.dps["energia"].definido:
        erros.append("aparelho.dps.energia sem dp/escala: confirmar com o aparelho (docs/pendencias.md)")
    if cfg.tipo_energia != "total":
        erros.append(
            "aparelho.tipo_energia precisa ser 'total' (o DP de energia é o total acumulado do aparelho). "
            "Se o Alpha-705 só informar incrementos, o serviço precisa mudar: ver docs/pendencias.md")
    vistos = set()
    for d in cfg.disjuntores:
        if not 1 <= d.canal <= 8:
            erros.append(f"{d.dev_id}: canal {d.canal} fora de 1..8")
        if (d.medidor, d.canal) in vistos:
            erros.append(f"medidor {d.medidor} canal {d.canal} repetido")
        vistos.add((d.medidor, d.canal))
    if not cfg.disjuntores:
        erros.append("nenhum [[disjuntor]] configurado")
    if erros:
        raise ConfigInvalida("; ".join(erros))
