from agente.biblioteca import Biblioteca
from agente.gravador import GravadorEmArquivos
from agente.modelos import Pessoa


def p(id_, tipo="residente", h="h1"):
    return Pessoa(id_, tipo, foto_hash=h)


def test_sincroniza_adiciona_atualiza_e_remove(tmp_path):
    g = GravadorEmArquivos(tmp_path / "rostos")
    b = Biblioteca(g, tmp_path / "estado.json")
    baixadas = []

    def baixar(i):
        baixadas.append(i)
        return b"jpg-" + i.encode()

    c = b.sincronizar([p("a"), p("v", "visitante")], baixar)
    assert c["adicionadas"] == 2 and g.listar() == {"residente_a", "visitante_v"}

    baixadas.clear()
    b.sincronizar([p("a"), p("v", "visitante")], baixar)
    assert baixadas == []  # nada mudou, nada baixado

    c = b.sincronizar([p("a", h="h2")], baixar)   # foto de "a" mudou, "v" saiu
    assert c["atualizadas"] == 1 and c["removidas"] == 1
    assert g.listar() == {"residente_a"} and baixadas == ["a"]


def test_falha_no_download_nao_marca_como_sincronizado(tmp_path):
    g = GravadorEmArquivos(tmp_path / "rostos")
    b = Biblioteca(g, tmp_path / "estado.json")

    def quebra(_):
        raise OSError("sem rede")

    assert b.sincronizar([p("a")], quebra)["falhas"] == 1
    assert g.listar() == set()
    assert b.sincronizar([p("a")], lambda i: b"x")["adicionadas"] == 1


def test_nao_mexe_em_nomes_que_nao_sao_do_agente(tmp_path):
    g = GravadorEmArquivos(tmp_path / "rostos")
    g.adicionar("alguem_de_fora", b"x")
    Biblioteca(g, tmp_path / "e.json").sincronizar([], lambda i: b"")
    assert g.listar() == {"alguem_de_fora"}


def test_pessoa_sem_foto_nao_entra(tmp_path):
    g = GravadorEmArquivos(tmp_path / "rostos")
    Biblioteca(g, tmp_path / "e.json").sincronizar([p("a", h="")], lambda i: b"x")
    assert g.listar() == set()
