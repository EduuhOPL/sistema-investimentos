from datetime import date

import pandas as pd
import pytest

from investe.comparacao import comparar, fluxos_de_caixa, indice_diario, indice_mensal, indice_precos, valor_replicado
from investe.modelos import COMPRA, VENDA, Operacao


def test_fluxos_de_caixa():
    ops = [
        Operacao(date(2026, 1, 5), "A", COMPRA, 10, 10.0, 1.0),
        Operacao(date(2026, 2, 5), "A", VENDA, 5, 12.0, 1.0),
    ]
    assert fluxos_de_caixa(ops, [], date(2026, 3, 1)) == [(date(2026, 1, 5), 101.0), (date(2026, 2, 5), -59.0)]


def test_cdi_rende_apos_o_dia_do_aporte():
    datas = [date(2026, 1, d) for d in (5, 6, 7)]
    ind = indice_diario(pd.Series([1.0, 1.0, 1.0], index=datas))
    # aporte no dia 5: rende dias 6 e 7
    assert valor_replicado([(date(2026, 1, 5), 100.0)], ind) == pytest.approx(100 * 1.01**2)


def test_retirada_reduz_valor_replicado():
    datas = [date(2026, 1, d) for d in (5, 6, 7)]
    ind = indice_diario(pd.Series([1.0, 1.0, 1.0], index=datas))
    v = valor_replicado([(date(2026, 1, 5), 100.0), (date(2026, 1, 6), -50.0)], ind)
    assert v == pytest.approx(100 * 1.01**2 - 50 * 1.01)


def test_ipca_e_ibovespa():
    ipca = indice_mensal(pd.Series([0.5, 0.5], index=[date(2026, 1, 1), date(2026, 2, 1)]))
    assert valor_replicado([(date(2026, 1, 31), 100.0)], ipca) == pytest.approx(100.5)
    hist = pd.DataFrame({"data": [date(2026, 1, 5), date(2026, 1, 6)], "fechamento": [100.0, 110.0]})
    ibov = indice_precos(hist)
    linhas = comparar(120.0, [(date(2026, 1, 5), 100.0)], {"Ibovespa": ibov})
    assert linhas[0].valor_hoje == pytest.approx(110.0)
    assert linhas[0].diferenca_vs_carteira == pytest.approx(10.0)
