from datetime import date

import pytest

from investe.impostos import verificar_limite_dividendos
from investe.modelos import ACAO, COMPRA, DIVIDENDO, FII, FONTE_MANUAL, JCP, RENDIMENTO, Operacao, Provento
from investe.projecoes import calcular_meta, por_cota_12m, projetar, resumir
from investe.carteira import calcular_posicoes
from investe.proventos import calcular_recebidos, consolidar, por_mes, separar_pagos, total_liquido


def compra(d, ticker, qtd, preco=10.0):
    return Operacao(date.fromisoformat(d), ticker, COMPRA, qtd, preco)


def prov(ticker, tipo, data_com, vpc, fonte="Yahoo Finance", pagamento=None, data_ex=None):
    return Provento(
        ticker, tipo, date.fromisoformat(data_com), vpc, fonte,
        data_ex=date.fromisoformat(data_ex) if data_ex else None,
        data_pagamento=date.fromisoformat(pagamento) if pagamento else None,
    )


def test_so_recebe_quem_tinha_na_data_com(regras):
    ops = [compra("2026-03-10", "TAEE11", 100), compra("2026-03-12", "TAEE11", 100)]
    proventos = [prov("TAEE11", DIVIDENDO, "2026-03-10", 1.0), prov("TAEE11", DIVIDENDO, "2026-03-09", 5.0)]
    rec = calcular_recebidos(ops, proventos, regras)
    assert len(rec) == 1
    assert rec[0].quantidade == 100 and rec[0].valor_bruto == pytest.approx(100)


def test_jcp_tem_15_por_cento_retido(regras):
    ops = [compra("2026-01-05", "ITUB4", 1000)]
    rec = calcular_recebidos(ops, [prov("ITUB4", JCP, "2026-02-02", 0.5)], regras)
    assert rec[0].imposto_retido == pytest.approx(75.0)
    assert rec[0].valor_liquido == pytest.approx(425.0)


def test_manual_substitui_automatico_proximo(regras):
    lista = [
        prov("ITUB4", DIVIDENDO, "2026-02-02", 0.5),
        prov("ITUB4", JCP, "2026-02-03", 0.5, fonte=FONTE_MANUAL),
        prov("ITUB4", DIVIDENDO, "2026-05-02", 0.4),
    ]
    c = consolidar(lista)
    assert [p.fonte for p in c] == [FONTE_MANUAL, "Yahoo Finance"]


def test_separar_pagos_e_por_mes(regras):
    ops = [compra("2026-01-05", "MXRF11", 100)]
    proventos = [
        prov("MXRF11", RENDIMENTO, "2026-09-30", 0.10, pagamento="2026-10-14"),
        prov("MXRF11", RENDIMENTO, "2026-10-30", 0.10, pagamento="2026-11-14"),
    ]
    rec = calcular_recebidos(ops, proventos, regras)
    pagos, futuros = separar_pagos(rec, date(2026, 10, 23))
    assert len(pagos) == 1 and len(futuros) == 1
    assert por_mes(rec) == {"2026-10": pytest.approx(10.0), "2026-11": pytest.approx(10.0)}
    assert total_liquido(rec, desde=date(2026, 11, 1)) == pytest.approx(10.0)


def test_limite_de_dividendos_por_empresa_e_mes(regras):
    ops = [compra("2025-01-02", "PETR4", 100_000), compra("2025-01-02", "PETR3", 100_000)]
    proventos = [
        prov("PETR4", DIVIDENDO, "2026-03-02", 0.30, pagamento="2026-03-20"),
        prov("PETR3", DIVIDENDO, "2026-03-02", 0.30, pagamento="2026-03-20"),
        prov("PETR4", DIVIDENDO, "2026-06-01", 0.10, pagamento="2026-06-20"),
    ]
    rec = calcular_recebidos(ops, proventos, regras)
    alertas = verificar_limite_dividendos(rec, {"PETR4": ACAO, "PETR3": ACAO}, regras)
    assert len(alertas) == 1
    a = alertas[0]
    assert a.empresa == "PETR" and a.mes == "2026-03" and a.excedeu
    assert a.total == pytest.approx(60_000)
    assert a.imposto_estimado == pytest.approx(6_000)  # 10% sobre o total


def test_limite_ignora_fii(regras):
    ops = [compra("2025-01-02", "HGLG11", 100_000)]
    rec = calcular_recebidos(ops, [prov("HGLG11", DIVIDENDO, "2026-03-02", 1.0)], regras)
    assert verificar_limite_dividendos(rec, {"HGLG11": FII}, regras) == []


def test_projecao_dy_yoc_e_meta(regras, hoje):
    ops = [compra("2025-01-02", "TAEE11", 200, preco=30.0)]
    proventos = [
        prov("TAEE11", DIVIDENDO, "2026-03-10", 1.00, data_ex="2026-03-11"),
        prov("TAEE11", JCP, "2026-09-10", 1.00, data_ex="2026-09-11"),
        prov("TAEE11", DIVIDENDO, "2025-06-10", 9.00, data_ex="2025-06-11"),  # fora dos 12 meses
    ]
    bruto, liquido, n = por_cota_12m(proventos, "TAEE11", hoje, regras)
    assert (bruto, n) == (pytest.approx(2.0), 2)
    assert liquido == pytest.approx(1.85)

    proj = projetar(calcular_posicoes(ops), {"TAEE11": ACAO}, {"TAEE11": 40.0}, proventos, regras, hoje)[0]
    assert proj.dy_12m == pytest.approx(5.0)
    assert proj.yield_on_cost == pytest.approx(2.0 / 30 * 100)
    assert proj.renda_anual == pytest.approx(370.0)

    r = resumir([proj])
    assert r.valor_mercado == pytest.approx(8000)
    assert r.rendimento_liquido_carteira == pytest.approx(370 / 8000 * 100)

    meta = calcular_meta(1000, 8.0, 50_000)
    assert meta.capital_necessario == pytest.approx(150_000)
    assert meta.falta == pytest.approx(100_000)
    with pytest.raises(ValueError):
        calcular_meta(1000, 0, 0)
