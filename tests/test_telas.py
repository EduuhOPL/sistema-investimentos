"""Abre cada tela no modo demonstração (sem internet) e confere que nada quebra."""

from datetime import date
from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from investe import config
from investe.db import USUARIO_LOCAL, Banco
from investe.modelos import ACAO, COMPRA, ETF, FII, VENDA, Ativo, Operacao

RAIZ = Path(__file__).resolve().parent.parent
PAGINAS = [
    "mercado", "encontrar", "alertas", "imposto", "dicionario", "mais", "importar", "simuladores", "sim_bola_de_neve", "sim_comprar", "sim_meta", "sim_comparar",
    "inicio", "carteira", "proventos", "renda_passiva", "ativo", "configuracoes",
]


@pytest.fixture
def banco_app(tmp_path, monkeypatch):
    monkeypatch.setenv("INVESTE_MODO_DEMO", "1")
    monkeypatch.setattr(config, "CAMINHO_BANCO", tmp_path / "app.db")
    monkeypatch.setattr(config, "CAMINHO_LOG", tmp_path / "fontes.log")
    st.cache_resource.clear()
    yield Banco(tmp_path / "app.db")
    st.cache_resource.clear()


def popular(banco):
    for t, c in [("PETR4", ACAO), ("HGLG11", FII), ("ITUB4", ACAO), ("BOVA11", ETF)]:
        banco.salvar_ativo(Ativo(t, c))
    for op in [
        Operacao(date(2024, 3, 1), "PETR4", COMPRA, 100, 30.0, 4.9),
        Operacao(date(2024, 6, 3), "HGLG11", COMPRA, 50, 150.0),
        Operacao(date(2025, 1, 6), "ITUB4", COMPRA, 200, 30.0),
        Operacao(date(2025, 8, 4), "ITUB4", VENDA, 50, 36.0, 2.0),
        Operacao(date(2025, 2, 3), "BOVA11", COMPRA, 10, 120.0),
    ]:
        banco.adicionar_operacao(USUARIO_LOCAL, op)


def abrir(pagina):
    at = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=120)
    at.run()
    if pagina != "mercado":
        at.switch_page(f"paginas/{pagina}.py").run()
    return at


@pytest.mark.parametrize("pagina", PAGINAS)
def test_tela_vazia(banco_app, pagina):
    at = abrir(pagina)
    assert not at.exception, at.exception


@pytest.mark.parametrize("pagina", PAGINAS)
def test_tela_com_carteira(banco_app, pagina):
    popular(banco_app)
    at = abrir(pagina)
    assert not at.exception, at.exception
    if pagina == "inicio":
        rotulos = [m.label for m in at.metric]
        assert "Valem hoje" in rotulos and "Renda por mês" in rotulos
        assert at.metric[0].value.startswith("R$ ")


def test_lancar_operacao_pela_tela(banco_app):
    at = abrir("carteira")
    at.text_input(key="op_ticker").input("TAEE11").run()
    at.number_input(key="op_qtd").set_value(100).run()
    at.number_input(key="op_preco").set_value(35.5).run()
    next(b for b in at.button if b.label == "Salvar operação").click().run()
    assert not at.exception, at.exception
    ops = banco_app.listar_operacoes(USUARIO_LOCAL, "TAEE11")
    assert len(ops) == 1 and ops[0].quantidade == 100 and ops[0].preco == 35.5
    assert banco_app.obter_ativo("TAEE11").classe == FII  # palpite pelo final 11


def test_venda_impossivel_mostra_erro(banco_app):
    popular(banco_app)
    at = abrir("carteira")
    at.selectbox(key="op_tipo").set_value(VENDA).run()
    at.text_input(key="op_ticker").input("PETR4").run()
    at.number_input(key="op_qtd").set_value(1000).run()
    at.number_input(key="op_preco").set_value(40).run()
    next(b for b in at.button if b.label == "Salvar operação").click().run()
    assert any("maior que a posição" in e.value for e in at.error)
    assert len(banco_app.listar_operacoes(USUARIO_LOCAL, "PETR4")) == 1


def test_comparacao_e_pesquisa(banco_app):
    popular(banco_app)
    at = abrir("carteira")
    next(b for b in at.button if b.label == "Calcular comparação").click().run()
    assert not at.exception, at.exception
    assert len(at.dataframe) >= 2  # posições + comparação

    at = abrir("ativo")
    at.text_input[0].input("TAEE11").run()
    assert not at.exception, at.exception
    assert any(m.label == "TAEE11" for m in at.metric)


def test_senha_bloqueia_ate_acertar(banco_app, monkeypatch):
    monkeypatch.setenv("INVESTE_SENHA", "segredo123")
    at = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=120)
    at.run()
    assert at.title[0].value == "Meus Investimentos" and not at.metric
    at.text_input[0].input("errada")
    at.button[0].click().run()
    assert any("Senha incorreta" in e.value for e in at.error)
    at.text_input[0].input("segredo123")
    at.button[0].click().run()
    assert not at.exception, at.exception
    assert at.title[0].value == "Mercado hoje"


@pytest.mark.skipif(not __import__("os").environ.get("TEST_PG_URL"), reason="defina TEST_PG_URL")
def test_tela_com_banco_postgres(tmp_path, monkeypatch):
    from conftest import PG_URL, banco_postgres_limpo

    banco = banco_postgres_limpo()
    monkeypatch.delenv("INVESTE_MODO_DEMO", raising=False)
    monkeypatch.setenv("INVESTE_BANCO_URL", PG_URL)
    monkeypatch.setattr(config, "CAMINHO_LOG", tmp_path / "fontes.log")
    st.cache_resource.clear()
    try:
        at = abrir("carteira")
        at.text_input(key="op_ticker").input("TAEE11").run()
        at.number_input(key="op_qtd").set_value(10).run()
        at.number_input(key="op_preco").set_value(35.0).run()
        next(b for b in at.button if b.label == "Salvar operação").click().run()
        assert not at.exception, at.exception
        assert len(banco.listar_operacoes(USUARIO_LOCAL, "TAEE11")) == 1
        at = abrir("configuracoes")
        assert not at.exception, at.exception
    finally:
        st.cache_resource.clear()



def test_bola_de_neve_tela_reproduz_planilha(banco_app):
    at = abrir("sim_bola_de_neve")
    assert not at.exception, at.exception
    metricas = {m.label: m.value for m in at.metric}
    assert metricas["Número mágico"] == "80 cotas"
    assert metricas["Patrimônio no mês 360"] == "R$ 51.207,66"
    assert metricas["Multiplicador"] == "89,8x"
    at.text_input[0].input("MXRF11").run()
    next(b for b in at.button if b.label == "Usar preço e proventos de hoje").click().run()
    assert not at.exception, at.exception
    assert at.number_input(key="bn_preco").value != 7.13


def test_barra_inferior_e_atalhos(banco_app):
    popular(banco_app)
    at = abrir("sim_comprar")
    assert not at.exception, at.exception
    rotulos = [l.label for l in at.get("page_link")]
    assert {"Início", "Descobrir", "Simular", "Carteira", "Mais"} <= set(rotulos)
    at.get("button_group")[0].set_value("PETR4").run()
    assert at.text_input(key="sc_texto").value == "PETR4"
    assert not at.exception, at.exception


def test_simular_e_registrar_compra(banco_app):
    popular(banco_app)
    at = abrir("sim_comprar")
    at.text_input[0].input("TAEE11").run()
    assert not at.exception, at.exception
    rotulos = [m.label for m in at.metric]
    assert "Renda extra por mês" in rotulos and "Peso de TAEE11 na carteira" in rotulos
    next(b for b in at.button if b.label == "Registrar compra").click().run()
    assert len(banco_app.listar_operacoes(USUARIO_LOCAL, "TAEE11")) == 1


def test_meta_e_comparar(banco_app):
    popular(banco_app)
    at = abrir("sim_meta")
    assert not at.exception, at.exception
    assert any(m.label == "Tempo até a meta" for m in at.metric)
    at = abrir("sim_comparar")
    assert not at.exception, at.exception
    assert len(at.dataframe) >= 1


class AuthFalso:
    def entrar(self, email, senha):
        from investe.autenticacao import ErroAuth, Sessao

        if senha != "certa1234":
            raise ErroAuth("E-mail ou senha incorretos.")
        return Sessao("u-ana", email, "acesso", "renovar-1")

    def renovar(self, token):
        from investe.autenticacao import ErroAuth, Sessao

        if token != "renovar-1":
            raise ErroAuth("Sessão expirada. Entre de novo.")
        return Sessao("u-ana", "ana@x.com", "acesso", "renovar-2")

    def sair(self, token):
        pass


def test_contas_por_email_separam_os_dados(banco_app, monkeypatch):
    from investe import acesso

    monkeypatch.setenv("SUPABASE_URL", "https://x.supabase.co")
    monkeypatch.setenv("SUPABASE_CHAVE", "k")
    monkeypatch.setenv("INVESTE_EMAIL_DONO", "ana@x.com")
    monkeypatch.setattr(acesso, "cliente_auth", lambda: AuthFalso())
    popular(banco_app)  # dados lançados antes do login por e-mail ("local")

    at = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=120)
    at.run()
    assert at.title[0].value == "Meus Investimentos"
    at.text_input(key="login_email").input("ana@x.com")
    at.text_input(key="login_senha").input("errada")
    next(b for b in at.button if b.label == "Entrar").click().run()
    assert any("incorretos" in e.value for e in at.error)
    at.text_input(key="login_senha").input("certa1234")
    next(b for b in at.button if b.label == "Entrar").click().run()
    assert not at.exception, at.exception
    assert at.title[0].value == "Mercado hoje"
    assert banco_app.contar_operacoes("u-ana") == 5 and banco_app.contar_operacoes(USUARIO_LOCAL) == 0
    at.switch_page("paginas/configuracoes.py").run()
    assert not at.exception, at.exception
    assert "Minha conta" in [t.label for t in at.tabs]
    assert "Sistema" in [t.label for t in at.tabs]  # dono vê a aba de sistema


def test_manter_conectado_entra_sem_senha_e_sair_desliga(banco_app, monkeypatch):
    from investe import acesso

    monkeypatch.setenv("SUPABASE_URL", "https://x.supabase.co")
    monkeypatch.setenv("SUPABASE_CHAVE", "k")
    monkeypatch.setattr(acesso, "cliente_auth", lambda: AuthFalso())
    monkeypatch.setattr(acesso, "_cookie_salvo", lambda: "renovar-1")
    at = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=120)
    at.run()
    assert not at.exception, at.exception
    assert at.title[0].value == "Mercado hoje"  # entrou direto pelo token salvo
    assert acesso.CHAVE_USUARIO in at.session_state
    at.switch_page("paginas/configuracoes.py").run()
    next(b for b in at.button if b.label == "Sair").click().run()
    assert at.title[0].value == "Meus Investimentos"  # não entra de novo sozinho depois de Sair

    monkeypatch.setattr(acesso, "_cookie_salvo", lambda: "vencido")
    at = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=120)
    at.run()
    assert not at.exception, at.exception
    assert at.title[0].value == "Meus Investimentos"



def test_encontrar_ativos_e_filtros(banco_app):
    at = abrir("encontrar")
    next(b for b in at.button if b.label == "Procurar").click().run()
    assert not at.exception, at.exception
    assert "enc_dados" in at.session_state
    at.get("button_group")[0].set_value("minha").run()
    assert not at.exception, at.exception


def test_alerta_criado_e_disparado(banco_app):
    from investe import alertas as al

    at = abrir("alertas")
    at.text_input(key="al_texto").input("PETR4").run()
    at.radio(key="al_tipo").set_value(al.PRECO_ACIMA).run()
    valor = next(n for n in at.number_input if n.key and n.key.startswith("al_valor_"))
    valor.set_value(1.0).run()  # qualquer preço real está acima de R$ 1
    next(b for b in at.button if b.label == "Criar alerta").click().run()
    assert not at.exception, at.exception
    lista = al.carregar(banco_app, USUARIO_LOCAL)
    assert len(lista) == 1 and lista[0].status == al.DISPARADO


def test_imposto_com_venda(banco_app):
    popular(banco_app)
    at = abrir("imposto")
    assert not at.exception, at.exception
    assert any("Vendas de ações" in m.value for m in at.markdown)



def test_lancar_acao_dos_eua_com_dolar(banco_app):
    from investe.modelos import ACAO_EXT

    at = abrir("carteira")
    at.text_input(key="op_ticker").input("AAPL").run()
    at.number_input(key="op_qtd").set_value(2).run()
    at.number_input(key="op_preco").set_value(190.0).run()
    assert any("Dólar no dia" in n.label for n in at.number_input)
    next(b for b in at.button if b.label == "Salvar operação").click().run()
    assert not at.exception, at.exception
    op = banco_app.listar_operacoes(USUARIO_LOCAL, "AAPL")[0]
    assert op.cambio and op.cambio > 1
    ativo = banco_app.obter_ativo("AAPL")
    assert ativo.classe == ACAO_EXT and ativo.moeda == "USD"
    at = abrir("carteira")
    assert not at.exception, at.exception
    tabela = at.dataframe[0].value
    assert tabela.loc[tabela["Ativo"] == "AAPL", "Preço atual"].iloc[0].startswith("US$")
    at = abrir("inicio")
    assert not at.exception, at.exception
