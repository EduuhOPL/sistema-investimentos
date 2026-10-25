from datetime import timedelta

import pandas as pd
import streamlit as st

from investe import alertas as al
from investe import ui, visual
from investe.dados.agregador import horario_local
from investe.dados.tesouro import nome_simples
from investe.modelos import ACAO, FII, Ativo
from investe.textos import ajuda, nome

ACOMPANHO_PADRAO = ["PETR4", "VALE3", "ITUB4", "BBAS3", "TAEE11", "MXRF11", "HGLG11", "BOVA11"]

st.title("Mercado hoje")
ui.selo_demo()
if n := st.session_state.pop("aviso_transferencia", None):
    st.success(f"{n} operação(ões) lançadas antes do login foram ligadas à sua conta.")

dados, regras, banco, dono, dia = ui.obter_dados(), ui.regras(), ui.obter_banco(), ui.usuario(), ui.hoje()
acompanho = banco.pref_ler(dono, "acompanho", ACOMPANHO_PADRAO)

# ---------------- Primeiros passos (só para quem está começando) ----------------
if not banco.pref_ler(dono, "boas_vindas_ok", False):
    with st.container(border=True):
        st.markdown("**Bem-vindo! Por onde começar**")
        visual.passos([
            "Veja abaixo como está o mercado hoje, em palavras simples.",
            "Em <b>Descobrir</b>, encontre ativos pelo que você procura (ex.: renda todo mês).",
            "Em <b>Simular</b>, teste uma compra antes de fazer de verdade.",
            "Em <b>Carteira</b>, registre o que você já tem para acompanhar seus ganhos.",
        ])
        st.caption("Não entendeu algum termo? Toque no ? ao lado dele ou abra o Dicionário em Mais.")
        if st.button("Entendi", icon=":material/check:"):
            banco.pref_gravar(dono, "boas_vindas_ok", True)
            st.rerun()

# ---------------- Avisos (alertas e proventos novos) ----------------
with st.spinner("Atualizando…"):
    infos = ui.infos_ativos(dados, regras, acompanho)
    meus = {o.ticker for o in banco.listar_operacoes(dono)}
    alertas = al.carregar(banco, dono)
    tickers_alerta = sorted({a.ticker for a in alertas if a.status == al.ATIVO} - set(infos))
    infos_alerta = {**infos, **ui.infos_ativos(dados, regras, tickers_alerta)}
    if al.verificar(alertas, {t: i.preco for t, i in infos_alerta.items()}, {t: i.dy_12m for t, i in infos_alerta.items()}):
        al.salvar(banco, dono, alertas)
    novos_prov = al.proventos_novos(banco, dono, meus | set(acompanho), dia)

nao_vistos = [a for a in alertas if a.status == al.DISPARADO and not a.visto]
for a in nao_vistos:
    st.toast(f"Alerta: {a.frase()}", icon=":material/notifications_active:")
if nao_vistos or novos_prov:
    with st.container(border=True):
        st.markdown(":material/notifications_active: **Novidades**")
        for a in nao_vistos:
            st.write(f"- Alerta atingido: {a.frase()}")
        for p in novos_prov[:5]:
            valor = ui.num(p.valor_por_cota, 4)
            if p.data_com >= dia:
                st.write(f"- **{p.ticker}** vai pagar R$ {valor} por cota. Para ter direito, tenha o ativo até o fim do dia "
                         f"**{ui.data_br(p.data_com)}** (estimado).")
            else:
                st.write(f"- **{p.ticker}** anunciou R$ {valor} por cota (data {ui.data_br(p.data_ex or p.data_com)}).")
        st.page_link("paginas/alertas.py", label="Ver alertas", icon=":material/arrow_forward:")

# ---------------- Dados do dia ----------------
indices = dados.cotacoes(
    [Ativo("IBOV", ACAO, bolsa="INDICE"), Ativo("IFIX", FII, bolsa="INDICE"), Ativo("USDBRL", ACAO, bolsa="INDICE")]
)
selic, cdi, ipca = dados.indicador("SELIC_META"), dados.indicador("CDI_ANUAL"), dados.indicador("IPCA_12M", 400)
igpm = dados.acumulado_12m("IGPM")
ibov, ifix, dolar = indices["IBOV"], indices["IFIX"], indices["USDBRL"]
preco_dolar = dolar.valor.preco if dolar.ok else None
if preco_dolar is None:
    ptax = dados.indicador("DOLAR_PTAX")
    preco_dolar = ptax.valor[1] if ptax.ok else None

# Resumo do dia em palavras
partes = []
if ibov.ok:
    partes.append(f"A bolsa brasileira (Ibovespa) {visual.b(ui.sobe_desce(ibov.valor.variacao_dia))} hoje")
if ifix.ok:
    partes.append(f"os fundos imobiliários (IFIX) {visual.b(ui.sobe_desce(ifix.valor.variacao_dia))}")
frase = ", e ".join(partes) + "." if partes else ""
if preco_dolar:
    frase += f" O dólar está em {visual.b(ui.brl(preco_dolar))}."
if cdi.ok and ipca.ok:
    real = ((1 + cdi.valor[1] / 100) / (1 + ipca.valor[1] / 100) - 1) * 100
    frase += (f" A renda fixa (CDI) rende cerca de {visual.b(ui.pct(cdi.valor[1]) + ' ao ano')}, e a inflação dos últimos 12 meses "
              f"foi de {visual.b(ui.pct(ipca.valor[1]))}: quem ganha o CDI fica cerca de {visual.b(ui.pct(real, 1))} acima da inflação.")
if frase:
    visual.frase(frase.strip())

aba_resumo, aba_sobe, aba_acomp, aba_eco = st.tabs(["Resumo", "Sobe e desce", "Acompanho", "Economia"])

# ---------------- Resumo ----------------
with aba_resumo:
    def indice(col, rotulo, r, chave, moeda=False):
        if r.ok:
            c = r.valor
            col.metric(rotulo, ui.brl(c.preco) if moeda else ui.num(c.preco, 0),
                       ui.pct(c.variacao_dia) if c.variacao_dia is not None else None, help=ajuda(chave) if chave else None)
        else:
            col.metric(rotulo, "—")

    c1, c2 = st.columns(2)
    indice(c1, "Bolsa (Ibovespa)", ibov, "ibovespa")
    indice(c2, "Fundos imob. (IFIX)", ifix, "ifix")
    c3, c4 = st.columns(2)
    if dolar.ok:
        indice(c3, "Dólar", dolar, None, moeda=True)
    else:
        c3.metric("Dólar", ui.brl(preco_dolar) if preco_dolar else "—")
    c4.metric("Juros básicos (Selic)", ui.pct(selic.valor[1]) + " a.a." if selic.ok else "—", help=ajuda("selic"))
    c5, c6 = st.columns(2)
    c5.metric("Renda fixa (CDI)", ui.pct(cdi.valor[1]) + " a.a." if cdi.ok else "—", help=ajuda("cdi"))
    c6.metric("Inflação 12 meses", ui.pct(ipca.valor[1]) if ipca.ok else "—", help=ajuda("ipca"))
    horarios = [horario_local(r.valor.horario) for r in indices.values() if r.ok]
    st.caption("Bolsa e dólar com até 15 min de atraso" + (f" (último dado {max(horarios)})" if horarios else "")
               + ". Juros e inflação: Banco Central.")

# ---------------- Sobe e desce ----------------
with aba_sobe:
    for titulo_tipo, tipo in (("Ações", "stock"), ("Fundos imobiliários", "fund")):
        lista = dados.lista_mercado(tipo, 100)
        st.markdown(f"**{titulo_tipo}: o que mais subiu e caiu hoje**")
        if not lista.ok or lista.valor.empty:
            st.caption(lista.aviso or "Lista indisponível agora.")
            continue
        df = lista.valor.dropna(subset=["variacao"])
        extremos = pd.concat([df.nlargest(5, "variacao"), df.nsmallest(5, "variacao")]).drop_duplicates("ticker")
        visual.barras_horizontais(extremos.set_index("ticker")["variacao"].sort_values(ascending=False),
                                  formato=lambda x: ui.pct(x))
    st.caption("Entre os 100 mais negociados do dia. Uma alta ou queda de um dia não diz se o ativo é bom ou ruim.")

# ---------------- Acompanho ----------------
with aba_acomp:
    if not acompanho:
        st.info("Você ainda não acompanha nenhum ativo. Adicione abaixo ou em Descobrir.")
    for t in acompanho:
        i = infos.get(t)
        if not i:
            continue
        with st.container(border=True):
            c1, c2 = st.columns([3, 2])
            c1.markdown(f"**{t}**  \n{str(i.nome)[:32]}")
            c2.metric("Preço", ui.brl(i.preco), ui.pct(i.variacao) if i.variacao is not None else None, label_visibility="collapsed")
            st.caption(f"{nome('dy')}: **{ui.pct(i.dy_12m, 1)}** ao ano · pagou {i.pagamentos_12m}× em 12 meses")
    if acompanho:
        escolhido = st.selectbox("Abrir um ativo", acompanho, key="acomp_escolha")
        b1, b2 = st.columns(2)
        if b1.button("Ver detalhes", icon=":material/search:", width="stretch"):
            ui.ir_para("paginas/ativo.py", escolhido)
        if b2.button("Simular compra", icon=":material/add_shopping_cart:", width="stretch"):
            ui.ir_para("paginas/sim_comprar.py", escolhido)
    with st.expander("Editar lista", icon=":material/edit:"):
        novos = st.text_input("Adicionar códigos (separe por vírgula)", placeholder="Ex.: WEGE3, KNRI11", key="acomp_novo")
        remover = st.multiselect("Remover", acompanho, key="acomp_remover")
        if st.button("Salvar lista"):
            lista_nova = [t for t in acompanho if t not in remover] + [t for t in ui.codigos(novos) if t not in acompanho]
            banco.pref_gravar(dono, "acompanho", lista_nova)
            for k in ("acomp_novo", "acomp_remover"):
                st.session_state.pop(k, None)
            st.rerun()

# ---------------- Economia ----------------
with aba_eco:
    c1, c2 = st.columns(2)
    c1.metric("IGP-M 12 meses", ui.pct(igpm.valor[1]) if igpm.ok else "—", help=ajuda("igpm"))
    c2.metric("Inflação 12 meses", ui.pct(ipca.valor[1]) if ipca.ok else "—", help=ajuda("ipca"))

    historico_selic = dados.serie_macro("SELIC_META", dia - timedelta(days=5 * 365))
    if historico_selic.ok:
        st.markdown("**Juros básicos (Selic) nos últimos 5 anos**")
        s = historico_selic.valor.copy()
        s.index = pd.to_datetime(s.index)
        st.line_chart(s.rename("% ao ano"), height=200)
        st.caption("Juros altos deixam a renda fixa mais atraente e costumam pesar sobre a bolsa.")
    historico_ipca = dados.serie_macro("IPCA_12M", dia - timedelta(days=5 * 365))
    if historico_ipca.ok:
        st.markdown("**Inflação em 12 meses, nos últimos 5 anos**")
        s = historico_ipca.valor.copy()
        s.index = pd.to_datetime(s.index)
        st.area_chart(s.rename("% em 12 meses"), height=200)

    st.markdown("**Quanto o Tesouro Direto paga hoje**")
    tesouro = dados.tesouro()
    if tesouro.ok and not tesouro.valor.empty:
        t = tesouro.valor.copy()
        t["Nome"] = t["tipo"].map(nome_simples)
        for _, linha in t.iterrows():
            ano = linha["vencimento"].year
            if "Selic" in linha["Nome"]:
                taxa = f"Selic + {ui.pct(linha['taxa_compra'])} ao ano"
                chave = "tesouro_selic"
            elif "IPCA" in linha["Nome"] or "RendA" in linha["Nome"] or "Educa" in linha["Nome"]:
                taxa = f"inflação + {ui.pct(linha['taxa_compra'])} ao ano"
                chave = "tesouro_ipca"
            else:
                taxa = f"{ui.pct(linha['taxa_compra'])} ao ano, fixos"
                chave = "tesouro_prefixado"
            minimo = max(linha["preco_compra"] * 0.01, 30.0)
            st.markdown(f"- **{linha['Nome']} {ano}**: {taxa} · a partir de cerca de {ui.brl(minimo)}", help=ajuda(chave))
        st.caption(f"Taxas de compra do dia {ui.data_br(t['data_base'].iloc[0])}. Fonte: Tesouro Transparente. "
                   "Valor mínimo: 1% do preço do título, respeitando R$ 30.")
    else:
        st.caption(tesouro.aviso or "Taxas do Tesouro indisponíveis agora.")

st.caption("Dados e simulações para apoiar sua decisão. Não é recomendação de investimento.")
