from datetime import date

import pytest

from investe.carteira import calcular_posicoes
from investe.comparacao import fluxos_de_caixa
from investe.dados.agregador import Dados
from investe.ir import apurar, resumo_anual
from investe.modelos import ACAO, ACAO_EXT, COMPRA, DIVIDENDO, EXTERIOR, VENDA, Operacao, Provento, e_da_b3, novo_ativo
from investe.projecoes import projetar
from investe.proventos import calcular_recebidos


def test_reconhece_codigos():
    assert e_da_b3("PETR4") and e_da_b3("taee11") and e_da_b3("AAPL34") and e_da_b3("PETR4F")
    assert not e_da_b3("AAPL") and not e_da_b3("VOO") and not e_da_b3("BRK-B")
    a = novo_ativo("aapl")
    assert (a.ticker, a.classe, a.bolsa, a.moeda) == ("AAPL", ACAO_EXT, EXTERIOR, "USD")


def test_custo_e_lucro_em_reais_pelo_cambio_de_cada_dia():
    ops = [
        Operacao(date(2025, 1, 10), "AAPL", COMPRA, 10, 100.0, 0, cambio=5.0),
        Operacao(date(2025, 6, 10), "AAPL", COMPRA, 10, 120.0, 0, cambio=5.5),
        Operacao(date(2026, 3, 10), "AAPL", VENDA, 10, 150.0, 0, cambio=6.0),
    ]
    p = calcular_posicoes(ops)["AAPL"]
    assert p.preco_medio == pytest.approx(110.0)  # em dólar
    custo_total_brl = 10 * 100 * 5.0 + 10 * 120 * 5.5  # 11.600
    assert p.custo_brl == pytest.approx(custo_total_brl / 2)
    assert p.lucro_realizado_brl == pytest.approx(10 * 150 * 6.0 - custo_total_brl / 2)
    assert fluxos_de_caixa(ops, [], date(2026, 4, 1))[0] == (date(2025, 1, 10), 5000.0)


def test_proventos_de_fora_em_reais_com_imposto_dos_eua(regras):
    ops = [Operacao(date(2025, 1, 10), "AAPL", COMPRA, 100, 100.0, cambio=5.0)]
    prov = [Provento("AAPL", DIVIDENDO, date(2026, 2, 9), 0.25, "Yahoo Finance", moeda="USD")]
    r = calcular_recebidos(ops, prov, regras, {"USD": 5.4})[0]
    assert r.valor_bruto == pytest.approx(100 * 0.25 * 5.4)
    assert r.imposto_retido == pytest.approx(r.valor_bruto * 0.30)
    assert calcular_recebidos(ops, prov, regras) == []  # sem câmbio, fica de fora em vez de somar dólar como real


def test_projecao_em_reais(regras):
    ops = [Operacao(date(2025, 1, 10), "AAPL", COMPRA, 100, 100.0, cambio=5.0)]
    prov = [Provento("AAPL", DIVIDENDO, date(2026, 2, 9), 1.0, "Yahoo Finance", data_ex=date(2026, 2, 10), moeda="USD")]
    proj = projetar(calcular_posicoes(ops), {"AAPL": ACAO_EXT}, {"AAPL": 200.0}, prov, regras, date(2026, 10, 23), {"AAPL": 5.0})[0]
    assert proj.valor_mercado == pytest.approx(100 * 200 * 5.0)
    assert proj.renda_anual == pytest.approx(100 * 1.0 * 0.70 * 5.0)
    assert proj.dy_12m == pytest.approx(0.5)


def test_exterior_fora_do_darf_e_no_resumo_anual(regras):
    classes = {"AAPL": ACAO_EXT, "PETR4": ACAO}
    ops = [
        Operacao(date(2025, 1, 10), "AAPL", COMPRA, 10, 100.0, cambio=5.0),
        Operacao(date(2026, 3, 10), "AAPL", VENDA, 10, 150.0, cambio=6.0),
    ]
    assert apurar(ops, classes, regras) == []
    prov = [Provento("AAPL", DIVIDENDO, date(2026, 2, 9), 1.0, "Yahoo Finance", moeda="USD")]
    rec = calcular_recebidos(ops, prov, regras, {"USD": 5.0})
    r = resumo_anual(2026, ops, classes, rec, regras)
    e = r.exterior
    assert e.lucro_vendas == pytest.approx(10 * 150 * 6 - 10 * 100 * 5)
    assert e.proventos_brutos == pytest.approx(50.0) and e.retido_fora == pytest.approx(15.0)
    assert e.imposto_estimado == pytest.approx((4000 + 50) * 0.15 - 15)
    assert r.dividendos == {}


def test_cambio_do_dia_e_de_hoje(banco):
    d = Dados.exemplo(banco, hoje=date(2026, 10, 23))
    assert d.cambio("BRL").valor == 1.0
    assert d.cambio("USD").valor == pytest.approx(5.4, rel=0.3)
    assert d.cambio_em("USD", date(2026, 10, 18)).valor == pytest.approx(5.42)  # PTAX (sábado → sexta)
    assert d.cambio_em("EUR", date(2026, 10, 20)).valor == pytest.approx(5.9)
