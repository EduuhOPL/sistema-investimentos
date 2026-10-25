from datetime import date

import pytest

from investe.carteira import ErroOperacao
from investe.ir import COMUM, MESMO_DIA, apurar, listar_vendas, resumo_anual, ultimo_dia_util, vencimento_darf
from investe.modelos import ACAO, BDR, COMPRA, DESDOBRAMENTO, DIVIDENDO, ETF, FII, JCP, VENDA, Operacao, Provento
from investe.proventos import calcular_recebidos


def op(d, ticker, tipo, qtd=0, preco=0, taxas=0, fator=None):
    return Operacao(date.fromisoformat(d), ticker, tipo, qtd, preco, taxas, fator)


CLASSES = {"PETR4": ACAO, "VALE3": ACAO, "BOVA11": ETF, "AAPL34": BDR, "MXRF11": FII}


def mes(meses, m):
    return next(x for x in meses if x.mes == m)


def test_isencao_ate_20_mil(regras):
    ops = [op("2026-01-05", "PETR4", COMPRA, 1000, 15.0), op("2026-03-10", "PETR4", VENDA, 1000, 19.0)]
    m = apurar(ops, CLASSES, regras)[0]
    assert m.isento and m.lucro_isento == pytest.approx(4000) and m.imposto == 0 and m.darf == 0


def test_acima_de_20_mil_paga_15(regras):
    ops = [op("2026-01-05", "PETR4", COMPRA, 1000, 20.0, 10.0), op("2026-03-10", "PETR4", VENDA, 1000, 25.0, 10.0)]
    m = apurar(ops, CLASSES, regras)[0]
    assert not m.isento
    assert m.resultado_comum == pytest.approx(25000 - 10 - 20010)
    irrf = 25000 * 0.00005
    assert m.irrf_estimado == pytest.approx(irrf)
    assert m.darf == pytest.approx(round(4980 * 0.15 - irrf, 2))
    assert m.vencimento == date(2026, 4, 30)


def test_etf_e_bdr_nao_tem_isencao(regras):
    ops = [op("2026-01-05", "BOVA11", COMPRA, 10, 100.0), op("2026-02-10", "BOVA11", VENDA, 10, 120.0)]
    m = apurar(ops, CLASSES, regras)[0]
    assert m.imposto_comum == pytest.approx(200 * 0.15)
    assert m.darf == pytest.approx(30.0)


def test_mesmo_dia_separado_e_20_por_cento(regras):
    ops = [
        op("2026-01-05", "PETR4", COMPRA, 100, 30.0),
        op("2026-02-10", "PETR4", COMPRA, 100, 20.0),
        op("2026-02-10", "PETR4", VENDA, 150, 22.0),
    ]
    vendas = listar_vendas(ops, CLASSES)
    dia = next(v for v in vendas if v.modalidade == MESMO_DIA)
    comum = next(v for v in vendas if v.modalidade == COMUM)
    assert dia.quantidade == 100 and dia.resultado == pytest.approx(200)  # custo do dia: R$ 20
    assert comum.quantidade == 50 and comum.resultado == pytest.approx(50 * 22 - 50 * 30)
    m = apurar(ops, CLASSES, regras)[0]
    assert m.resultado_mesmo_dia == pytest.approx(200)
    assert m.imposto_mesmo_dia == pytest.approx(40)
    assert m.isento and m.resultado_comum == pytest.approx(-400)  # perda em mês isento entra para abater
    assert m.perda_comum_final == pytest.approx(400)


def test_compensacao_de_perdas_e_darf_minimo(regras):
    ops = [
        op("2026-01-05", "BOVA11", COMPRA, 100, 100.0),
        op("2026-02-10", "BOVA11", VENDA, 50, 90.0),   # perda 500
        op("2026-03-10", "BOVA11", VENDA, 50, 112.0),  # lucro 600 → base 100 → R$ 15
        op("2026-03-11", "MXRF11", COMPRA, 100, 10.0),
        op("2026-05-12", "MXRF11", VENDA, 100, 10.2),  # lucro 20 → R$ 4 (abaixo do mínimo)
    ]
    meses = apurar(ops, CLASSES, regras)
    fev, mar, mai = mes(meses, "2026-02"), mes(meses, "2026-03"), mes(meses, "2026-05")
    assert fev.perda_comum_final == pytest.approx(500) and fev.darf == 0
    assert mar.abatido_comum == pytest.approx(500) and mar.imposto_comum == pytest.approx(15)
    assert mar.darf == pytest.approx(15) and mar.acumulado_proximo == 0  # R$ 15 ≥ mínimo de R$ 10
    assert mai.imposto_fii == pytest.approx(4) and mai.darf == 0 and mai.acumulado_proximo == pytest.approx(4)


def test_fii_perda_nao_abate_acoes(regras):
    ops = [
        op("2026-01-05", "MXRF11", COMPRA, 1000, 10.0),
        op("2026-02-10", "MXRF11", VENDA, 1000, 9.0),  # perda 1000 em FII
        op("2026-01-05", "BOVA11", COMPRA, 100, 100.0),
        op("2026-03-10", "BOVA11", VENDA, 100, 110.0),  # lucro 1000 em ETF
    ]
    mar = mes(apurar(ops, CLASSES, regras), "2026-03")
    assert mar.abatido_comum == 0 and mar.imposto_comum == pytest.approx(150)
    assert mar.perda_fii_final == pytest.approx(1000)


def test_desdobramento_e_venda_impossivel(regras):
    ops = [op("2026-01-05", "PETR4", COMPRA, 100, 20.0), op("2026-02-01", "PETR4", DESDOBRAMENTO, fator=2),
           op("2026-03-10", "PETR4", VENDA, 200, 12.0)]
    v = listar_vendas(ops, CLASSES)[0]
    assert v.custo == pytest.approx(2000) and v.resultado == pytest.approx(400)
    with pytest.raises(ErroOperacao):
        listar_vendas([op("2026-01-05", "PETR4", VENDA, 1, 10.0)], CLASSES)


def test_datas_de_vencimento():
    assert ultimo_dia_util(2026, 5) == date(2026, 5, 29)  # 31/05 é domingo
    assert vencimento_darf("2026-12") == date(2027, 1, 29)


def test_resumo_anual(regras):
    ops = [op("2025-06-02", "PETR4", COMPRA, 100, 30.0), op("2026-02-02", "PETR4", COMPRA, 100, 34.0),
           op("2026-06-02", "MXRF11", COMPRA, 50, 10.0)]
    proventos = [Provento("PETR4", DIVIDENDO, date(2026, 3, 2), 1.0, "Yahoo Finance"),
                 Provento("PETR4", JCP, date(2026, 8, 3), 1.0, "Yahoo Finance"),
                 Provento("MXRF11", "RENDIMENTO", date(2026, 7, 1), 0.1, "Yahoo Finance")]
    rec = calcular_recebidos(ops, proventos, regras)
    r = resumo_anual(2026, ops, CLASSES, rec, regras)
    petr = next(b for b in r.bens if b.ticker == "PETR4")
    assert (petr.quantidade_anterior, petr.custo_anterior) == (100, pytest.approx(3000))
    assert (petr.quantidade, petr.custo) == (200, pytest.approx(6400))
    assert r.dividendos["PETR4"] == pytest.approx(200) and r.jcp_liquido["PETR4"] == pytest.approx(170)
    assert r.rendimentos_fii["MXRF11"] == pytest.approx(5)
