from datetime import date

import pandas as pd
import pytest

from investe import alertas as al
from investe.dados.tesouro import interpretar_csv, nome_simples
from investe.modelos import DIVIDENDO, Provento
from investe.screener import BUSCAS, Criterios, filtrar
from investe.textos import TERMOS, ajuda


def test_filtro_de_ativos():
    df = pd.DataFrame([
        {"ticker": "A", "preco": 10, "dy": 9.0, "pagamentos": 12, "pl": 8, "pvp": 0.9, "roe": 15, "volume": 1},
        {"ticker": "B", "preco": 50, "dy": 4.0, "pagamentos": 2, "pl": -3, "pvp": 0.5, "roe": -2, "volume": 2},
        {"ticker": "C", "preco": 12, "dy": 35.0, "pagamentos": 12, "pl": None, "pvp": None, "roe": None, "volume": 3},
    ])
    assert list(filtrar(df, BUSCAS["renda_mensal"].criterios)["ticker"]) == ["A"]  # C: retorno alto demais
    assert list(filtrar(df, Criterios(pvp_max=1, lucro_positivo=True))["ticker"]) == ["A"]
    assert list(filtrar(df, Criterios())["ticker"]) == ["C", "A", "B"]  # ordena por retorno
    assert "retorno em proventos de pelo menos 8% ao ano" in BUSCAS["renda_mensal"].criterios.descrever()


def test_alertas_disparam_uma_vez():
    a1, a2, a3 = al.novo("petr4", al.PRECO_ABAIXO, 30), al.novo("VALE3", al.PRECO_ACIMA, 70), al.novo("MXRF11", al.DY_ACIMA, 12)
    lista = [a1, a2, a3]
    novos = al.verificar(lista, {"PETR4": 29.5, "VALE3": 60.0}, {"MXRF11": 12.5})
    assert {a.ticker for a in novos} == {"PETR4", "MXRF11"} and a2.status == al.ATIVO
    assert al.verificar(lista, {"PETR4": 20.0}, {}) == []  # já disparado não repete
    with pytest.raises(ValueError):
        al.novo("PETR4", al.PRECO_ABAIXO, 0)


def test_proventos_novos(banco):
    hoje = date(2026, 10, 23)
    banco.salvar_provento(Provento("TAEE11", DIVIDENDO, date(2026, 9, 1), 0.5, "Yahoo Finance"))
    assert al.proventos_novos(banco, "ana", {"TAEE11"}, hoje) == []  # 1ª vez: só marca
    banco.salvar_provento(Provento("TAEE11", DIVIDENDO, date(2026, 10, 30), 0.6, "Yahoo Finance"))
    banco.salvar_provento(Provento("PETR4", DIVIDENDO, date(2026, 10, 30), 0.6, "Yahoo Finance"))
    novos = al.proventos_novos(banco, "ana", {"TAEE11"}, hoje)
    assert [(p.ticker, p.valor_por_cota) for p in novos] == [("TAEE11", 0.6)]
    assert al.proventos_novos(banco, "ana", {"TAEE11"}, hoje) == []


def test_tesouro_csv():
    csv = (
        "Tipo Titulo;Data Vencimento;Data Base;Taxa Compra Manha;Taxa Venda Manha;PU Compra Manha;PU Venda Manha;PU Base Manha\n"
        "Tesouro IPCA+;15/05/2035;22/10/2026;7,10;7,22;2300,10;2280,00;2279,00\n"
        "Tesouro Selic;01/03/2029;22/10/2026;0,08;0,09;16500,00;16490,00;16490,00\n"
        "Tesouro Selic;01/03/2029;21/10/2026;0,07;0,08;16490,00;16480,00;16480,00\n"
    ).encode("latin-1")
    df = interpretar_csv(csv)
    assert len(df) == 2 and set(df["data_base"]) == {date(2026, 10, 22)}
    assert df.loc[df["tipo"] == "Tesouro IPCA+", "taxa_compra"].iloc[0] == pytest.approx(7.10)
    assert nome_simples("Tesouro IPCA+ com Juros Semestrais") == "Tesouro IPCA+ (paga juros a cada 6 meses)"


def test_dicionario_completo():
    for chave, t in TERMOS.items():
        assert t.simples and len(t.explicacao) > 20, chave
        assert t.explicacao in ajuda(chave)
