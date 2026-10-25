from datetime import date

import pandas as pd
import pytest

from investe.importacao import detectar_colunas, interpretar, ler_arquivo, numero, separar_duplicadas, ticker_de
from investe.modelos import COMPRA, VENDA, Operacao


def b3_excel(tmp_path) -> bytes:
    df = pd.DataFrame({
        "Data do Negócio": ["10/03/2026", "12/03/2026", "15/04/2026", "16/04/2026", None],
        "Tipo de Movimentação": ["Compra", "Compra", "Venda", "Compra", None],
        "Mercado": ["Mercado à Vista", "Mercado Fracionário", "Mercado à Vista", "Opção de Compra", None],
        "Prazo/Vencimento": ["-", "-", "-", "15/05/2026", None],
        "Instituição": ["CORRETORA X"] * 4 + [None],
        "Código de Negociação": ["PETR4", "TAEE11F", "PETR4", "PETRE400", "Total"],
        "Quantidade": [100, 7, 50, 100, None],
        "Preço": [37.5, 36.12, 40.0, 0.5, None],
        "Valor": [3750.0, 252.84, 2000.0, 50.0, 6052.84],
    })
    caminho = tmp_path / "negociacao.xlsx"
    df.to_excel(caminho, index=False)
    return caminho.read_bytes()


def test_planilha_de_negociacao_da_b3(tmp_path):
    leitura = interpretar(ler_arquivo("negociacao-2026.xlsx", b3_excel(tmp_path)))
    ops = leitura.operacoes
    assert [(o.ticker, o.tipo, o.quantidade, o.preco) for o in ops] == [
        ("PETR4", COMPRA, 100, 37.5), ("TAEE11", COMPRA, 7, pytest.approx(36.12)), ("PETR4", VENDA, 50, 40.0),
    ]
    assert ops[0].data == date(2026, 3, 10)
    assert len(leitura.ignoradas) == 1 and "Opção" in leitura.ignoradas[0][1]


def test_csv_de_corretora_com_virgula_decimal():
    csv = (
        "Data;C/V;Ativo;Qtd;Valor total;Taxas\n"
        "05/01/2026;C;MXRF11 - MAXI RENDA;100;R$ 1.012,50;R$ 1,20\n"
        "06/01/2026;V;MXRF11;10;102,00;0,30\n"
        "07/01/2026;X;MXRF11;10;102,00;0\n"
    ).encode("latin-1")
    leitura = interpretar(ler_arquivo("extrato.csv", csv))
    a, b = leitura.operacoes
    assert (a.ticker, a.tipo, a.quantidade) == ("MXRF11", COMPRA, 100)
    assert a.preco == pytest.approx(10.125) and a.taxas == pytest.approx(1.2)
    assert b.tipo == VENDA and b.preco == pytest.approx(10.2)
    assert leitura.ignoradas == [(4, "não diz se é compra ou venda")]


def test_csv_simples_em_ingles_de_virgula_e_colunas_faltando():
    csv = b"date,type,ticker,quantity,price\n2026-02-02,compra,AAPL,2,190.5\n"
    with pytest.raises(ValueError, match="compra/venda"):
        interpretar(ler_arquivo("a.csv", csv))  # "type" não é reconhecido
    ok = b"data,operacao,ticker,quantidade,preco,dolar\n2026-02-02,compra,AAPL,2,190.5,5.41\n"
    o = interpretar(ler_arquivo("a.csv", ok)).operacoes[0]
    assert (o.ticker, o.preco, o.cambio) == ("AAPL", 190.5, 5.41)


def test_utilitarios():
    assert numero("R$ 1.234,56") == pytest.approx(1234.56) and numero("1,234.56") == pytest.approx(1234.56)
    assert numero("12") == 12 and numero("") is None and numero("-") is None
    assert ticker_de("PETR4F") == "PETR4" and ticker_de("BBAS3 - BANCO DO BRASIL S/A") == "BBAS3"
    assert detectar_colunas(["Código de Negociação", "Código ISIN"])["ticker"] == "Código de Negociação"


def test_duplicadas_contam_repeticoes():
    d = date(2026, 1, 5)
    existentes = [Operacao(d, "PETR4", COMPRA, 10, 30.0)]
    novas = [Operacao(d, "PETR4", COMPRA, 10, 30.0), Operacao(d, "PETR4", COMPRA, 10, 30.0)]
    ineditas, repetidas = separar_duplicadas(novas, existentes)
    assert len(ineditas) == 1 and len(repetidas) == 1
