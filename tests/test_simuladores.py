import pytest

from investe.simuladores import (
    aporte_necessario, base_100, bola_de_neve, com_valor_investido, e_se_comprar, meta_de_renda, numero_magico,
)

import pandas as pd


def test_bola_de_neve_reproduz_a_planilha_classica():
    # Mesmos números da planilha da foto: cota R$ 7,13, dividendo R$ 0,09, 30 anos
    assert numero_magico(7.13, 0.09) == 80
    df, r = bola_de_neve(7.13, 0.09, 360, 80)
    assert r.total_aportado == pytest.approx(570.40)
    linha_340 = df[df["Mês"] == 340].iloc[0]
    assert linha_340["Cotas"] == 5588 and linha_340["Rendimento"] == pytest.approx(502.92)
    assert linha_340["Cotas compradas"] == 71 and linha_340["Sobra"] == pytest.approx(0.74, abs=0.005)
    assert r.cotas_fim == 7182
    assert r.renda_fim == pytest.approx(646.38)
    assert r.patrimonio_fim == pytest.approx(51207.66)
    assert r.multiplicador == pytest.approx(89.8, abs=0.05)


def test_bola_de_neve_com_aporte_inflacao_e_crescimento():
    _, base = bola_de_neve(10.0, 0.1, 120, 100)
    _, com_aporte = bola_de_neve(10.0, 0.1, 120, 100, aporte_mensal=100)
    assert com_aporte.cotas_fim > base.cotas_fim
    assert com_aporte.total_aportado == pytest.approx(1000 + 100 * 120)
    _, com_inf = bola_de_neve(10.0, 0.1, 120, 100, inflacao_aa=5)
    assert com_inf.patrimonio_fim_real < com_inf.patrimonio_fim
    _, cresce = bola_de_neve(10.0, 0.1, 120, 100, valorizacao_aa=3, crescimento_dividendo_aa=3)
    assert cresce.patrimonio_fim > base.patrimonio_fim
    with pytest.raises(ValueError):
        numero_magico(10, 0)


def test_e_se_comprar():
    r = e_se_comprar(
        quantidade=100, preco=10.0, taxas=1.0, proventos_cota_12m_bruto=1.0, proventos_cota_12m_liquido=0.9,
        quantidade_atual=100, custo_atual=800.0, valor_carteira=5000.0, valor_ativo_na_carteira=1000.0,
        renda_anual_carteira=600.0, cdi_aa=12.0,
    )
    assert r.custo_total == pytest.approx(1001.0)
    assert r.preco_medio_antes == pytest.approx(8.0)
    assert r.preco_medio_depois == pytest.approx(1801 / 200)
    assert r.renda_mensal_extra == pytest.approx(7.5)
    assert r.dy_compra == pytest.approx(10.0)
    assert r.peso_antes == pytest.approx(20.0) and r.peso_depois == pytest.approx(2000 / 6000 * 100)
    assert r.renda_mensal_depois == pytest.approx(57.5)
    assert r.anos_para_se_pagar == pytest.approx(10 / 0.9)
    assert r.cdi_mensal_equivalente == pytest.approx(1001 * ((1.12 ** (1 / 12)) - 1) * 0.85)


def test_meta_de_renda_e_aporte_necessario():
    r = meta_de_renda(1000, 0, 1000, 12.0)
    assert r.atingiu and 60 < r.meses < 240
    sem_reinvestir = meta_de_renda(1000, 0, 1000, 12.0, reinvestir=False)
    assert sem_reinvestir.meses > r.meses
    com_inflacao = meta_de_renda(1000, 0, 1000, 12.0, inflacao_aa=5, corrigir_aporte=False)
    assert com_inflacao.meses > r.meses
    impossivel = meta_de_renda(100_000, 0, 10, 1.0, max_anos=5)
    assert not impossivel.atingiu and impossivel.meses is None

    aporte = aporte_necessario(1000, 0, 10, 12.0)
    assert meta_de_renda(1000, 0, aporte, 12.0, max_anos=10).atingiu
    assert not meta_de_renda(1000, 0, aporte - 5, 12.0, max_anos=10).atingiu
    assert aporte_necessario(1000, 1_000_000, 10, 12.0) == 0


def test_comparar_helpers():
    assert com_valor_investido(1000, 9.5, 1.2) == (105, pytest.approx(105 * 1.2 / 12))
    assert com_valor_investido(1000, None, 1.0) == (0, 0.0)
    assert list(base_100(pd.Series([2.0, 3.0, 4.0]))) == [100.0, 150.0, 200.0]
