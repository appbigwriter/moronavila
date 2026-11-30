from leitor_tuya import acumulado as ac


def test_primeira_leitura_so_marca_base():
    c = ac.Canal()
    assert ac.atualizar(c, 500_000, 60) == ac.Evento.PRIMEIRA_LEITURA
    assert c.total_wh == 0 and c.ultimo_bruto_wh == 500_000


def test_soma_diferencas():
    c = ac.Canal()
    ac.atualizar(c, 1000, 60)
    assert ac.atualizar(c, 1010, 60) == ac.Evento.NORMAL
    assert ac.atualizar(c, 1010, 60) == ac.Evento.NORMAL
    assert ac.atualizar(c, 1050, 60) == ac.Evento.NORMAL
    assert c.total_wh == 50
    assert c.kwh() == 0.05


def test_chuveiro_em_um_minuto_e_plausivel():
    # 127 V x 45 A = 5,7 kW -> 95 Wh em 1 min
    c = ac.Canal()
    ac.atualizar(c, 0, 60)
    assert ac.atualizar(c, 95, 60) == ac.Evento.NORMAL


def test_reset_do_aparelho_nao_gera_consumo_negativo():
    c = ac.Canal()
    ac.atualizar(c, 900_000, 60)
    ac.atualizar(c, 900_030, 60)
    assert ac.atualizar(c, 20, 60) == ac.Evento.CONTADOR_ZEROU  # zerou e já contou 20 Wh
    assert c.total_wh == 50
    assert ac.atualizar(c, 40, 60) == ac.Evento.NORMAL
    assert c.total_wh == 70


def test_aparelho_trocado_com_contador_alto_e_descartado():
    c = ac.Canal()
    ac.atualizar(c, 5000, 60)
    assert ac.atualizar(c, 3000, 60) == ac.Evento.SALTO_DESCARTADO
    assert c.total_wh == 0
    assert ac.atualizar(c, 3010, 60) == ac.Evento.NORMAL
    assert c.total_wh == 10


def test_salto_para_cima_impossivel():
    c = ac.Canal()
    ac.atualizar(c, 0, 60)
    assert ac.atualizar(c, 100_000, 60) == ac.Evento.SALTO_DESCARTADO  # 100 kWh em 1 min
    assert c.total_wh == 0


def test_servico_parado_por_horas_conta_o_que_o_aparelho_mediu():
    c = ac.Canal()
    ac.atualizar(c, 1000, 60)
    assert ac.atualizar(c, 13_000, 6 * 3600) == ac.Evento.NORMAL
    assert ac.atualizar(c, 113_000, ac.SEM_TEMPO) == ac.Evento.NORMAL
    assert c.total_wh == 112_000


def test_limite():
    assert ac.limite_plausivel_wh(0) == 10
    assert ac.limite_plausivel_wh(3600) == 63 * 265 + 10
    assert ac.limite_plausivel_wh(None) == ac.limite_plausivel_wh(ac.TEMPO_MAX_S)
