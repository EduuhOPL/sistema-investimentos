import pandas as pd
import streamlit as st

from investe import ui
from investe.dados.agregador import horario_local
from investe.modelos import ACAO, FII, Ativo

ACOMPANHO_PADRAO = ["PETR4", "VALE3", "ITUB4", "BBAS3", "TAEE11", "MXRF11", "HGLG11", "BOVA11"]

st.title("Mercado hoje")
ui.selo_demo()
if n := st.session_state.pop("aviso_transferencia", None):
    st.success(f"{n} operação(ões) lançadas antes do login foram ligadas à sua conta.")

dados, regras, banco, dono = ui.obter_dados(), ui.regras(), ui.obter_banco(), ui.usuario()

aba_ind, aba_altas, aba_acomp, aba_sim = st.tabs(["Indicadores", "Altas e baixas", "Acompanho", "Simuladores"])


def metrica_indice(coluna, rotulo, r, moeda=False):
    if r.ok:
        c = r.valor
        valor = ui.brl(c.preco) if moeda else ui.num(c.preco, 0)
        coluna.metric(rotulo, valor, ui.pct(c.variacao_dia) if c.variacao_dia is not None else None)
    else:
        coluna.metric(rotulo, "—")


def metrica_taxa(coluna, rotulo, r, sufixo):
    coluna.metric(rotulo, ui.pct(r.valor[1]) + sufixo if r.ok else "—")


# ---------------- Indicadores ----------------
with aba_ind:
    with st.spinner("Buscando índices…"):
        indices = dados.cotacoes(
            [Ativo("IBOV", ACAO, bolsa="INDICE"), Ativo("IFIX", FII, bolsa="INDICE"),
             Ativo("USDBRL", ACAO, bolsa="INDICE")]
        )
        selic, cdi, ipca = dados.indicador("SELIC_META"), dados.indicador("CDI_ANUAL"), dados.indicador("IPCA_12M", 400)
    c1, c2 = st.columns(2)
    metrica_indice(c1, "Ibovespa", indices["IBOV"])
    metrica_indice(c2, "IFIX", indices["IFIX"])
    c3, c4 = st.columns(2)
    dolar = indices["USDBRL"]
    if dolar.ok:
        metrica_indice(c3, "Dólar", dolar, moeda=True)
    else:
        ptax = dados.indicador("DOLAR_PTAX")
        c3.metric("Dólar (PTAX)", ui.brl(ptax.valor[1]) if ptax.ok else "—")
    metrica_taxa(c4, "Selic (meta)", selic, " a.a.")
    c5, c6 = st.columns(2)
    metrica_taxa(c5, "CDI", cdi, " a.a.")
    metrica_taxa(c6, "IPCA (12 meses)", ipca, "")
    horarios = [horario_local(r.valor.horario) for r in indices.values() if r.ok]
    st.caption(
        "Índices e dólar: Yahoo Finance, com atraso de até 15 min"
        + (f" (último dado {max(horarios)})" if horarios else "")
        + ". Selic, CDI e IPCA: Banco Central."
    )

# ---------------- Altas e baixas ----------------
with aba_altas:
    for titulo_tipo, tipo in (("Ações", "stock"), ("FIIs", "fund")):
        st.subheader(titulo_tipo)
        lista = dados.lista_mercado(tipo, 100)
        if not lista.ok or lista.valor.empty:
            st.caption(lista.aviso or "Lista indisponível agora.")
            continue
        df = lista.valor.dropna(subset=["variacao", "preco"])
        colunas = {"ticker": "Ativo", "preco": "Preço", "variacao": "Dia"}
        altas = df.nlargest(5, "variacao")[list(colunas)].rename(columns=colunas)
        baixas = df.nsmallest(5, "variacao")[list(colunas)].rename(columns=colunas)
        a, b = st.columns(2)
        for col, titulo, tabela in ((a, "Altas", altas), (b, "Baixas", baixas)):
            col.markdown(f"**{titulo}**")
            col.dataframe(ui.formatar_para_exibir(tabela, ["Preço"], ["Dia"]), hide_index=True)
    st.caption("Entre os 100 mais negociados do dia. Fonte: brapi.")

# ---------------- Ativos que acompanho ----------------
with aba_acomp:
    acompanho = banco.pref_ler(dono, "acompanho", ACOMPANHO_PADRAO)
    with st.spinner("Atualizando preços e proventos…"):
        infos = ui.infos_ativos(dados, regras, acompanho)
    linhas = [
        {
            "Ativo": t, "Preço": i.preco, "Dia": i.variacao, "DY 12m": i.dy_12m,
            "Proventos/cota (12m)": ui.num(i.bruto_12m, 4) if i.pagamentos_12m else "—",
        }
        for t, i in infos.items()
    ]
    if linhas:
        st.dataframe(ui.formatar_para_exibir(pd.DataFrame(linhas), ["Preço"], ["Dia", "DY 12m"]), hide_index=True)
        st.caption("DY 12m = proventos brutos dos últimos 12 meses ÷ preço de hoje. Passado não garante futuro.")

    if acompanho:
        escolhido = st.selectbox("Abrir um ativo", acompanho, key="acomp_escolha")
        b1, b2, b3 = st.columns(3)
        if b1.button("Detalhes", icon=":material/search:", width="stretch"):
            ui.ir_para("paginas/ativo.py", escolhido)
        if b2.button("E se eu comprar?", icon=":material/add_shopping_cart:", width="stretch"):
            ui.ir_para("paginas/sim_comprar.py", escolhido)
        if b3.button("Bola de neve", icon=":material/ac_unit:", width="stretch"):
            ui.ir_para("paginas/sim_bola_de_neve.py", escolhido)

    with st.expander("Editar lista", icon=":material/edit:"):
        novos = st.text_input("Adicionar códigos (separe por vírgula)", placeholder="Ex.: WEGE3, KNRI11", key="acomp_novo")
        remover = st.multiselect("Remover", acompanho, key="acomp_remover")
        if st.button("Salvar lista"):
            lista_nova = [t for t in acompanho if t not in remover] + [t for t in ui.codigos(novos) if t not in acompanho]
            banco.pref_gravar(dono, "acompanho", lista_nova)
            for k in ("acomp_novo", "acomp_remover"):
                st.session_state.pop(k, None)
            st.rerun()

# ---------------- Simuladores ----------------
with aba_sim:
    st.page_link("paginas/sim_bola_de_neve.py", label="Bola de neve: quanto o reinvestimento rende com o tempo", icon=":material/ac_unit:")
    st.page_link("paginas/sim_comprar.py", label="E se eu comprar? O efeito na sua renda e na carteira", icon=":material/add_shopping_cart:")
    st.page_link("paginas/sim_meta.py", label="Meta de renda: quanto tempo ou quanto aportar", icon=":material/flag:")
    st.page_link("paginas/sim_comparar.py", label="Comparar ativos lado a lado", icon=":material/compare:")

st.caption("Dados e simulações para apoiar sua decisão. Não é recomendação de investimento.")
