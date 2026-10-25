from datetime import date

import pytest

from investe.carteira import (
    ErroOperacao,
    calcular_posicoes,
    checar_exclusao,
    checar_nova_operacao,
    quantidade_em,
)
from investe.modelos import BONIFICACAO, COMPRA, DESDOBRAMENTO, GRUPAMENTO, VENDA, Operacao


def op(d, tipo, qtd=0, preco=0, taxas=0, fator=None, ticker="ITSA4", id_=None):
    return Operacao(date.fromisoformat(d), ticker, tipo, qtd, preco, taxas, fator, id=id_)


def test_preco_medio_inclui_taxas():
    ops = [op("2025-01-10", COMPRA, 100, 10.0, 5.0), op("2025-02-10", COMPRA, 100, 12.0, 5.0)]
    p = calcular_posicoes(ops)["ITSA4"]
    assert p.quantidade == 200
    assert p.custo_total == pytest.approx(2210.0)
    assert p.preco_medio == pytest.approx(11.05)


def test_venda_nao_muda_preco_medio_e_gera_lucro():
    ops = [
        op("2025-01-10", COMPRA, 100, 10.0),
        op("2025-02-10", COMPRA, 100, 12.0),
        op("2025-03-10", VENDA, 50, 15.0, 2.0),
    ]
    p = calcular_posicoes(ops)["ITSA4"]
    assert p.quantidade == 150
    assert p.preco_medio == pytest.approx(11.0)
    assert p.lucro_realizado == pytest.approx(50 * 15 - 2 - 50 * 11)


def test_venda_total_zera_posicao():
    ops = [op("2025-01-10", COMPRA, 10, 10.0), op("2025-02-10", VENDA, 10, 8.0)]
    p = calcular_posicoes(ops)["ITSA4"]
    assert not p.aberta and p.custo_total == 0
    assert p.lucro_realizado == pytest.approx(-20.0)


def test_desdobramento_e_grupamento_mantem_custo():
    ops = [
        op("2025-01-10", COMPRA, 100, 20.0),
        op("2025-02-10", DESDOBRAMENTO, fator=2),
        op("2025-03-10", GRUPAMENTO, fator=10),
    ]
    p = calcular_posicoes(ops)["ITSA4"]
    assert p.quantidade == pytest.approx(20)
    assert p.custo_total == pytest.approx(2000)
    assert p.preco_medio == pytest.approx(100)


def test_bonificacao_soma_custo_atribuido():
    ops = [op("2025-01-10", COMPRA, 100, 10.0), op("2025-04-10", BONIFICACAO, 10, 5.0)]
    p = calcular_posicoes(ops)["ITSA4"]
    assert p.quantidade == 110
    assert p.custo_total == pytest.approx(1050)


def test_venda_maior_que_posicao_e_recusada():
    with pytest.raises(ErroOperacao):
        calcular_posicoes([op("2025-01-10", COMPRA, 10, 10.0), op("2025-01-11", VENDA, 11, 10.0)])


def test_compra_e_venda_no_mesmo_dia_processa_compra_primeiro():
    ops = [op("2025-01-10", VENDA, 10, 11.0, id_=1), op("2025-01-10", COMPRA, 10, 10.0, id_=2)]
    p = calcular_posicoes(ops)["ITSA4"]
    assert p.quantidade == 0 and p.lucro_realizado == pytest.approx(10.0)


def test_quantidade_na_data():
    ops = [op("2025-01-10", COMPRA, 100, 10.0), op("2025-03-10", COMPRA, 50, 10.0)]
    assert quantidade_em(ops, "ITSA4", date(2025, 1, 9)) == 0
    assert quantidade_em(ops, "ITSA4", date(2025, 1, 10)) == 100
    assert quantidade_em(ops, "ITSA4", date(2025, 3, 10)) == 150


def test_checar_nova_operacao_valida_campos():
    with pytest.raises(ErroOperacao):
        checar_nova_operacao([], op("2025-01-10", COMPRA, 0, 10.0))
    with pytest.raises(ErroOperacao):
        checar_nova_operacao([], op("2025-01-10", DESDOBRAMENTO, fator=1))
    with pytest.raises(ErroOperacao):
        checar_nova_operacao([op("2025-01-10", COMPRA, 10, 10.0)], op("2025-01-09", VENDA, 5, 10.0))


def test_exclusao_que_quebra_venda_e_recusada():
    ops = [op("2025-01-10", COMPRA, 10, 10.0, id_=1), op("2025-02-10", VENDA, 10, 12.0, id_=2)]
    with pytest.raises(ErroOperacao):
        checar_exclusao(ops, 1)
    checar_exclusao(ops, 2)  # excluir a venda é permitido
