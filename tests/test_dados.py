from datetime import date, datetime, timedelta, timezone

import pandas as pd
import pytest

from investe.dados.agregador import Dados
from investe.dados.base import ErroFonte, Provedor, dia_util_anterior, simbolo_yahoo
from investe.dados.bcb import interpretar_sgs
from investe.dados.brapi import Brapi, interpretar_cotacao
from investe.dados.base import SemCobertura
from investe.dados.exemplo import Exemplo
from investe.dados.yahoo import converter_dividendos_yahoo, converter_info_yahoo, normalizar_historico_yahoo
from investe.modelos import ACAO, COMPRA, DIVIDENDO, FII, FONTE_MANUAL, JCP, RENDIMENTO, Ativo, Cotacao, Operacao, Provento


class Relogio:
    def __init__(self):
        self.agora = datetime(2026, 10, 23, 15, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.agora


class FonteFalsa(Provedor):
    def __init__(self, nome, preco=None, falhar=False):
        self.nome, self.preco, self.falhar, self.chamadas = nome, preco, falhar, 0

    def cotacao(self, ticker, bolsa="B3"):
        self.chamadas += 1
        if self.falhar:
            raise ErroFonte("fora do ar")
        return Cotacao(ticker, self.preco, "BRL", self.nome, datetime(2026, 10, 23, 14, 0, tzinfo=timezone.utc))


def montar(banco, fontes, relogio):
    ex = Exemplo(date(2026, 10, 23))
    return Dados(banco, fontes, [ex], [ex], [ex], ex, relogio=relogio)


def test_fallback_para_segunda_fonte_e_cache(banco):
    relogio = Relogio()
    f1, f2 = FonteFalsa("A", falhar=True), FonteFalsa("B", preco=10.0)
    dados = montar(banco, [f1, f2], relogio)
    ativo = Ativo("ITSA4", ACAO)

    r = dados.cotacao(ativo)
    assert r.valor.preco == 10.0 and r.fonte == "B" and r.aviso is None

    # dentro de 15 min: usa o cache, sem chamar as fontes
    relogio.agora += timedelta(minutes=5)
    r = dados.cotacao(ativo)
    assert r.valor.preco == 10.0 and f2.chamadas == 1

    # passado o TTL, com tudo fora do ar: mostra o salvo com aviso
    f2.falhar = True
    relogio.agora += timedelta(minutes=30)
    r = dados.cotacao(ativo)
    assert r.valor.preco == 10.0 and r.aviso and "salvo" in r.aviso


def test_sem_nada_salvo_e_tudo_fora_devolve_aviso(banco):
    dados = montar(banco, [FonteFalsa("A", falhar=True)], Relogio())
    r = dados.cotacao(Ativo("XPTO3", ACAO))
    assert not r.ok and "Não foi possível" in r.aviso


def test_historico_proventos_e_macro_com_fonte_exemplo(banco):
    dados = Dados.exemplo(banco, hoje=date(2026, 10, 23))
    ativo = Ativo("HGLG11", FII)
    h = dados.historico("HGLG11", "B3", date(2026, 1, 1))
    assert h.ok and len(h.valor) > 150
    # segunda chamada vem do banco
    h2 = dados.historico("HGLG11", "B3", date(2026, 6, 1))
    assert h2.ok and h2.valor["data"].min() >= date(2026, 6, 1)

    r = dados.sincronizar_proventos(ativo, date(2025, 1, 1))
    assert r.ok and r.valor > 10
    salvos = banco.listar_proventos(None, "HGLG11")
    assert len(salvos) == r.valor and all(p.tipo == RENDIMENTO for p in salvos)

    cdi = dados.serie_macro("CDI", date(2026, 1, 1))
    assert cdi.ok and len(cdi.valor) > 100
    cdi2 = dados.serie_macro("CDI", date(2026, 1, 1))  # do cache
    assert len(cdi2.valor) == len(cdi.valor)


def test_correcao_de_provento_vale_so_para_quem_corrigiu(banco):
    p = Provento("ITUB4", DIVIDENDO, date(2026, 2, 2), 0.5, "Yahoo Finance", data_ex=date(2026, 2, 3))
    id_ = banco.salvar_provento(p)
    banco.atualizar_provento("ana", id_, JCP, date(2026, 3, 1))
    p.valor_por_cota = 0.55
    assert banco.salvar_provento(p) == id_  # nova sincronização só atualiza o valor
    ana, bia = banco.listar_proventos("ana", "ITUB4"), banco.listar_proventos("bia", "ITUB4")
    assert len(ana) == len(bia) == 1
    assert ana[0].tipo == JCP and ana[0].data_pagamento == date(2026, 3, 1) and ana[0].valor_por_cota == 0.55
    assert bia[0].tipo == DIVIDENDO and bia[0].data_pagamento is None
    # manual pertence a quem cadastrou
    banco.salvar_provento(Provento("ITUB4", JCP, date(2026, 2, 2), 0.5, FONTE_MANUAL), "ana")
    assert len(banco.listar_proventos("ana", "ITUB4")) == 2
    assert len(banco.listar_proventos("bia", "ITUB4")) == 1
    assert len(banco.listar_proventos(None, "ITUB4")) == 1  # só dados de mercado
    with pytest.raises(ValueError):
        banco.salvar_provento(Provento("ITUB4", JCP, date(2026, 2, 2), 0.5, FONTE_MANUAL))


def test_brapi_interpreta_v2_e_v1():
    v2 = {"results": [{"symbol": "PETR4", "data": {
        "shortName": "PETROBRAS PN", "currency": "BRL", "regularMarketPrice": 37.5,
        "regularMarketChangePercent": 1.2, "regularMarketTime": "2026-06-14T17:08:02.000Z"}}]}
    c = interpretar_cotacao(v2, "PETR4")
    assert c.preco == 37.5 and c.horario.tzinfo is not None and c.nome == "PETROBRAS PN"
    v1 = {"results": [{"symbol": "PETR4", "regularMarketPrice": 36.0, "regularMarketTime": "2026-06-14T17:08:02.000Z"}]}
    assert interpretar_cotacao(v1, "PETR4").preco == 36.0
    with pytest.raises(ErroFonte):
        interpretar_cotacao({"results": []}, "PETR4")


def test_brapi_sem_token_pula_ativos_nao_gratuitos():
    with pytest.raises(SemCobertura):
        Brapi(None).cotacao("TAEE11")


def test_conversoes_yahoo():
    idx = pd.DatetimeIndex(["2026-03-11", "2026-09-11"], tz="America/Sao_Paulo")
    lista = converter_dividendos_yahoo(pd.Series([0.5, 0.6], index=idx), "taee11", ACAO, date(2026, 6, 1), "BRL")
    assert len(lista) == 1
    assert lista[0].data_ex == date(2026, 9, 11) and lista[0].data_com == date(2026, 9, 10)
    assert lista[0].tipo == DIVIDENDO and lista[0].ticker == "TAEE11"

    h = pd.DataFrame({"Open": [1.0], "High": [2.0], "Low": [0.5], "Close": [1.5], "Adj Close": [1.4], "Volume": [10]},
                     index=pd.DatetimeIndex(["2026-01-05"], tz="America/Sao_Paulo"))
    df = normalizar_historico_yahoo(h)
    assert df.iloc[0]["fechamento_ajustado"] == 1.4 and df.iloc[0]["data"] == date(2026, 1, 5)

    f = converter_info_yahoo({"trailingPE": 5.0, "returnOnEquity": 0.2, "payoutRatio": 0.5})
    assert f["pl"] == 5.0 and f["roe"] == pytest.approx(20) and f["payout"] == pytest.approx(50)


def test_utilitarios():
    assert simbolo_yahoo("petr4") == "PETR4.SA"
    assert simbolo_yahoo("IBOV") == "^BVSP"
    assert simbolo_yahoo("AAPL", "NASDAQ") == "AAPL"
    assert dia_util_anterior(date(2026, 10, 26)) == date(2026, 10, 23)  # segunda → sexta
    s = interpretar_sgs([{"data": "02/01/2026", "valor": "0.055131"}])
    assert s.loc[date(2026, 1, 2)] == pytest.approx(0.055131)


def test_provento_automatico_excluido_nao_volta(banco):
    p = Provento("TAEE11", DIVIDENDO, date(2026, 5, 4), 0.8, "Yahoo Finance", data_ex=date(2026, 5, 5))
    id_ = banco.salvar_provento(p)
    banco.excluir_provento("ana", id_)
    banco.salvar_provento(p)  # nova sincronização da fonte
    assert banco.listar_proventos("ana", "TAEE11") == []
    assert len(banco.listar_proventos("bia", "TAEE11")) == 1
    m = banco.salvar_provento(Provento("TAEE11", DIVIDENDO, date(2026, 5, 4), 0.8, FONTE_MANUAL), "ana")
    with pytest.raises(PermissionError):
        banco.excluir_provento("bia", m)
    banco.excluir_provento("ana", m)
    assert banco.listar_proventos("ana", "TAEE11") == []


def test_operacoes_e_preferencias_separadas_por_pessoa(banco):
    banco.salvar_ativo(Ativo("PETR4", ACAO))
    banco.adicionar_operacao("ana", Operacao(date(2026, 1, 5), "PETR4", COMPRA, 10, 30.0))
    id_bia = banco.adicionar_operacao("bia", Operacao(date(2026, 1, 6), "PETR4", COMPRA, 5, 31.0))
    assert [o.quantidade for o in banco.listar_operacoes("ana")] == [10]
    banco.excluir_operacao("ana", id_bia)  # não apaga operação de outra pessoa
    assert len(banco.listar_operacoes("bia")) == 1
    banco.pref_gravar("ana", "acompanho", ["PETR4"])
    assert banco.pref_ler("ana", "acompanho") == ["PETR4"]
    assert banco.pref_ler("bia", "acompanho", ["X"]) == ["X"]
    banco.pref_gravar("ana", "acompanho", ["VALE3"])
    assert banco.pref_ler("ana", "acompanho") == ["VALE3"]


def test_transferir_e_excluir_dados(banco):
    banco.salvar_ativo(Ativo("PETR4", ACAO))
    banco.adicionar_operacao("local", Operacao(date(2026, 1, 5), "PETR4", COMPRA, 10, 30.0))
    banco.salvar_provento(Provento("PETR4", JCP, date(2026, 2, 2), 0.5, FONTE_MANUAL), "local")
    banco.pref_gravar("local", "acompanho", ["PETR4"])
    banco.pref_gravar("ana", "acompanho", ["VALE3"])
    assert banco.transferir_dados("local", "ana") == 1
    assert banco.contar_operacoes("local") == 0 and banco.contar_operacoes("ana") == 1
    assert banco.pref_ler("ana", "acompanho") == ["PETR4"]
    assert banco.transferir_dados("local", "ana") == 0
    banco.excluir_dados_usuario("ana")
    assert banco.contar_operacoes("ana") == 0
    assert banco.listar_proventos("ana") == [] and banco.pref_ler("ana", "acompanho") is None


def test_migra_banco_da_versao_anterior(tmp_path):
    import sqlite3

    caminho = tmp_path / "antigo.db"
    con = sqlite3.connect(caminho)
    con.executescript("""
        CREATE TABLE ativos (ticker TEXT PRIMARY KEY, nome TEXT, classe TEXT NOT NULL, bolsa TEXT NOT NULL DEFAULT 'B3',
                             moeda TEXT NOT NULL DEFAULT 'BRL', fuso TEXT NOT NULL DEFAULT 'America/Sao_Paulo');
        CREATE TABLE operacoes (id INTEGER PRIMARY KEY AUTOINCREMENT, data TEXT NOT NULL, ticker TEXT NOT NULL,
                                tipo TEXT NOT NULL, quantidade REAL NOT NULL DEFAULT 0, preco REAL NOT NULL DEFAULT 0,
                                taxas REAL NOT NULL DEFAULT 0, fator REAL, observacao TEXT, criado_em TEXT NOT NULL);
        CREATE TABLE proventos (id INTEGER PRIMARY KEY AUTOINCREMENT, ticker TEXT NOT NULL, tipo TEXT NOT NULL,
                                data_com TEXT NOT NULL, data_ex TEXT, data_pagamento TEXT, valor_por_cota REAL NOT NULL,
                                moeda TEXT NOT NULL DEFAULT 'BRL', fonte TEXT NOT NULL, atualizado_em TEXT NOT NULL);
        INSERT INTO ativos (ticker, classe) VALUES ('PETR4', 'ACAO');
        INSERT INTO operacoes (data, ticker, tipo, quantidade, preco, criado_em) VALUES ('2026-01-05', 'PETR4', 'COMPRA', 10, 30, 'x');
        INSERT INTO proventos (ticker, tipo, data_com, valor_por_cota, fonte, atualizado_em) VALUES ('PETR4', 'JCP', '2026-02-02', 0.5, 'Manual', 'x');
    """)
    con.close()
    from investe.db import Banco

    b = Banco(caminho)
    assert len(b.listar_operacoes("local")) == 1
    assert [p.fonte for p in b.listar_proventos("local")] == [FONTE_MANUAL]
