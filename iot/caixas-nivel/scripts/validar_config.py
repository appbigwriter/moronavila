#!/usr/bin/env python3
"""Valida a configuracao de uma placa do controlador de bombas antes de gravar.

Aceita o JSON que a placa devolve (`configJson`, o "config.json") ou o texto
`chave=valor`, uma por linha, da pagina local / do comando `config`. As regras
espelham `firmware/src/config.cpp` (limites que a placa recusa) e acrescentam
o que a placa aceita calada e depois da problema em campo: `par_mac` que nao
e MAC (a placa cai em broadcast sem avisar), `chave_par` curta, correntes
fora de ordem, mapa que nao combina com o papel, enderecos Modbus repetidos.

Uso:  python scripts/validar_config.py config.json [--papel cima|baixo]
Sai com codigo 1 se houver erro (aviso nao reprova). Nao altera arquivos.
"""
import json
import re
import sys
from pathlib import Path

N_ENTRADAS = 24
BOMBAS = ("b4", "b1", "b2", "b3")
RESERVAS = ("nenhuma", "b1", "b2", "ambas")
CAMPOS_BOMBA = ("tempo_max_min", "i_parada", "i_seca", "i_max")
SEGREDOS = ("wifi_senha", "mqtt_senha", "chave_par", "pagina_senha")
# Funcoes do mapa (mapa.h), por papel: o que a placa le e o que so existe na outra
FUNC_CIMA = {"r15", "r60", "r95", "boia_r", "press_b4"} | {"c%d_%d" % (i, p) for i in range(1, 9) for p in (30, 90)}
FUNC_BAIXO = {"boia_a", "boia_b", "press_b1"}
OBRIGATORIAS = {"cima": {"r15", "r60", "r95"}, "baixo": set()}

CHAVES = (
    {"papel", "mapa", "wifi_ssid", "wifi_senha", "mqtt_host", "mqtt_porta", "mqtt_usuario", "mqtt_senha",
     "pagina_senha", "canal", "par_mac", "grupo", "chave_par", "litros_a", "litros_b", "reserva", "exclusivas"}
    | {"pzem%d" % i for i in range(3)}
    | {"%s_%s" % (b, c) for b in BOMBAS for c in CAMPOS_BOMBA}
)
MAC_RE = re.compile(r"^[0-9A-Fa-f]{2}(:[0-9A-Fa-f]{2}){5}$")


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _para_numero(v):
    """Texto da pagina vira numero; devolve None se nao for numero."""
    if _num(v):
        return v
    if isinstance(v, str):
        try:
            return float(v) if "." in v else int(v)
        except ValueError:
            return None
    return None


def ler_texto(texto):
    """Aceita JSON (config.json) ou linhas chave=valor, e devolve um dict plano."""
    t = texto.strip()
    if t.startswith("{"):
        d = json.loads(t)
        if not isinstance(d, dict):
            raise ValueError("o JSON precisa ser um objeto")
        # b1 = {"tempo_max_min": ..} vira b1_tempo_max_min
        plano = {}
        for k, v in d.items():
            if k in BOMBAS and isinstance(v, dict):
                for c, x in v.items():
                    plano["%s_%s" % (k, c)] = x
            else:
                plano[k] = v
        return plano
    plano = {}
    for n, linha in enumerate(texto.splitlines(), 1):
        linha = linha.strip()
        if not linha or linha.startswith("#"):
            continue
        if "=" not in linha:
            raise ValueError("linha %d: esperado chave=valor" % n)
        k, v = linha.split("=", 1)
        plano[k.strip()] = v.strip()
    return plano


def itens_do_mapa(mapa):
    """Devolve (itens, erro). Mesma regra de mapa.h: 24 itens, "!" inverte, "-" ou vazio = sem uso."""
    partes = [p.strip() for p in mapa.split(",")]
    if len(partes) != N_ENTRADAS:
        return [], "mapa com %d itens (precisa de %d)" % (len(partes), N_ENTRADAS)
    itens = []
    for i, p in enumerate(partes, 1):
        nome = p[1:] if p.startswith("!") else p
        if nome in ("", "-"):
            continue
        if nome not in FUNC_CIMA and nome not in FUNC_BAIXO:
            return [], "mapa, item %d: '%s' desconhecido" % (i, p)
        itens.append((i, nome))
    return itens, ""


def validar(cfg, papel_esperado=None):
    """Devolve (erros, avisos) de um dict plano de configuracao."""
    erros, avisos = [], []

    for k in cfg:
        if k not in CHAVES:
            erros.append("chave desconhecida: '%s'" % k)

    def faixa_inteira(chave, lo, hi, obrigatoria=False):
        if chave not in cfg:
            if obrigatoria:
                erros.append("falta '%s'" % chave)
            return None
        v = _para_numero(cfg[chave])
        if v is None or v != int(v):
            erros.append("'%s' precisa ser um inteiro (veio %r)" % (chave, cfg[chave]))
            return None
        if not lo <= v <= hi:
            erros.append("'%s'=%s fora de %d a %d" % (chave, cfg[chave], lo, hi))
            return None
        return int(v)

    papel = cfg.get("papel")
    if papel is None:
        erros.append("falta 'papel'")
    elif papel not in ("cima", "baixo"):
        erros.append("'papel' deve ser cima ou baixo (veio %r)" % papel)
        papel = None
    if papel_esperado and papel and papel != papel_esperado:
        erros.append("'papel' e %s, mas esta placa deveria ser %s" % (papel, papel_esperado))

    # Rede
    if not cfg.get("wifi_ssid"):
        avisos.append("'wifi_ssid' vazio: a placa fica so no ponto de acesso e nao fala com o broker")
    host = cfg.get("mqtt_host")
    if host is not None and not str(host).strip():
        erros.append("'mqtt_host' vazio")
    faixa_inteira("mqtt_porta", 1, 65535)
    canal = faixa_inteira("canal", 1, 13)
    if canal is None and "canal" not in cfg:
        avisos.append("sem 'canal': vale o padrao 1; o AP precisa estar no mesmo canal")
    faixa_inteira("grupo", 0, 65535)

    mac = cfg.get("par_mac", "")
    if not mac:
        avisos.append("'par_mac' vazio: ESP-NOW em broadcast (qualquer placa do mesmo grupo e chave serve)")
    elif not MAC_RE.match(str(mac)):
        erros.append("'par_mac' %r nao e um MAC aa:bb:cc:dd:ee:ff (a placa cairia em broadcast sem avisar)" % mac)

    if "chave_par" in cfg:
        if len(str(cfg["chave_par"])) < 16:
            erros.append("'chave_par' com menos de 16 caracteres")
    else:
        avisos.append("config sem segredos ('chave_par'): conferir a chave a parte, nas duas placas")
    if "pagina_senha" in cfg and not str(cfg["pagina_senha"]):
        erros.append("'pagina_senha' vazia: a pagina fica so de leitura")
    for s in SEGREDOS:
        if s in cfg and str(cfg[s]) in ("moronavila", "admin", "1234", "senha"):
            erros.append("'%s' usa um valor padrao conhecido" % s)

    # Cisternas
    for k in ("litros_a", "litros_b"):
        if k in cfg:
            v = _para_numero(cfg[k])
            if v is None or not 0 < v <= 1_000_000:
                erros.append("'%s' precisa ser maior que 0 e ate 1000000 litros (veio %r)" % (k, cfg[k]))

    # Bombas
    if "reserva" in cfg and cfg["reserva"] not in RESERVAS:
        erros.append("'reserva' deve ser nenhuma, b1, b2 ou ambas (veio %r)" % cfg["reserva"])
    if "exclusivas" in cfg and not isinstance(cfg["exclusivas"], bool) and str(cfg["exclusivas"]) not in (
        "1", "0", "true", "false", "sim", "nao"
    ):
        erros.append("'exclusivas' deve ser sim/nao (veio %r)" % cfg["exclusivas"])
    if cfg.get("reserva") not in (None, "nenhuma") and str(cfg.get("exclusivas")).lower() in ("false", "0", "nao"):
        avisos.append("reserva ligada com exclusivas desligadas: a B3 pode rodar junto com a B1 ou a B2")

    for b in BOMBAS:
        if papel == "cima" and b != "b4" and any("%s_%s" % (b, c) in cfg for c in CAMPOS_BOMBA):
            avisos.append("'%s_*' configurado numa placa de cima (so a B4 existe la)" % b)
        if papel == "baixo" and b == "b4" and any("b4_%s" % c in cfg for c in CAMPOS_BOMBA):
            avisos.append("'b4_*' configurado numa placa de baixo (a B4 fica na de cima)")
        tmax = faixa_inteira("%s_tempo_max_min" % b, 1, 600)
        v = {}
        for c in ("i_parada", "i_seca", "i_max"):
            k = "%s_%s" % (b, c)
            if k in cfg:
                x = _para_numero(cfg[k])
                if x is None or not 0 <= x <= 100:
                    erros.append("'%s' precisa estar entre 0 e 100 A (veio %r)" % (k, cfg[k]))
                else:
                    v[c] = float(x)
        ip, isec, imax = v.get("i_parada"), v.get("i_seca"), v.get("i_max")
        if ip is not None and ip <= 0:
            erros.append("'%s_i_parada' precisa ser maior que 0 (e o limite de \"nao partiu\")" % b)
        if isec and ip is not None and isec <= ip:
            erros.append("'%s_i_seca'=%s precisa ser maior que i_parada=%s" % (b, isec, ip))
        if imax and isec and imax <= isec:
            erros.append("'%s_i_max'=%s precisa ser maior que i_seca=%s" % (b, imax, isec))
        if imax and ip is not None and imax <= ip:
            erros.append("'%s_i_max'=%s precisa ser maior que i_parada=%s" % (b, imax, ip))
        if tmax is not None and tmax > 240:
            avisos.append("'%s_tempo_max_min'=%d: mais de 4 h seguidas; so a B2 (cisterna a cisterna) justifica" % (b, tmax))

    # Medidores PZEM
    enderecos = []
    for i in range(3):
        e = faixa_inteira("pzem%d" % i, 1, 247)
        if e is not None:
            enderecos.append(e)
    usados = enderecos[:1] if papel == "cima" else enderecos
    if len(set(usados)) != len(usados):
        erros.append("enderecos Modbus repetidos em pzem0..pzem2: %s" % usados)

    # Mapa de entradas
    if "mapa" in cfg:
        itens, erro = itens_do_mapa(str(cfg["mapa"]))
        if erro:
            erros.append(erro)
        else:
            vistos = {}
            for i, nome in itens:
                if nome in vistos:
                    erros.append("mapa: '%s' aparece nas entradas %d e %d" % (nome, vistos[nome], i))
                vistos[nome] = i
            if papel:
                alheias = FUNC_BAIXO if papel == "cima" else FUNC_CIMA
                for i, nome in itens:
                    if nome in alheias:
                        erros.append("mapa: '%s' (entrada %d) e da placa de %s, mas o papel e %s"
                                     % (nome, i, "baixo" if papel == "cima" else "cima", papel))
                faltam = OBRIGATORIAS[papel] - set(vistos)
                if faltam:
                    erros.append("mapa da placa de %s sem %s" % (papel, ", ".join(sorted(faltam))))
                if papel == "cima" and not any(n.startswith("c") and n[1:2].isdigit() for n in vistos):
                    avisos.append("mapa da placa de cima sem nenhuma caixa de servico (c1_30...): a B4 nunca parte")
    return erros, avisos


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    papel = None
    if "--papel" in argv:
        i = argv.index("--papel")
        papel = argv[i + 1] if i + 1 < len(argv) else None
        del argv[i:i + 2]
    if len(argv) != 1 or papel not in (None, "cima", "baixo"):
        print(__doc__.split("\n\n")[-1].strip(), file=sys.stderr)
        return 2
    try:
        cfg = ler_texto(Path(argv[0]).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print("erro ao ler %s: %s" % (argv[0], e), file=sys.stderr)
        return 2
    erros, avisos = validar(cfg, papel)
    for e in erros:
        print("ERRO:  " + e)
    for a in avisos:
        print("aviso: " + a)
    print("%d chave(s); %d erro(s), %d aviso(s)" % (len(cfg), len(erros), len(avisos)))
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main())
