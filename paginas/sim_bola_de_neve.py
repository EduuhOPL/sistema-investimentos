import streamlit as st

from investe import ui, visual
from investe.simuladores import bola_de_neve, numero_magico

st.title("Bola de neve")
ui.selo_demo()
st.write(
    "Quanto cresce um investimento quando todo provento é reinvestido em novas cotas. "
    "O **número mágico** é a quantidade de cotas em que os proventos de um mês compram uma cota nova sozinhos."
)

dados, regras = ui.obter_dados(), ui.regras()

# ---- Puxar dados reais ----
ticker = ui.escolher_ticker("bn", "Ativo (opcional)", "Ex.: MXRF11")
if st.button("Usar preço e proventos de hoje", icon=":material/download:", disabled=not ticker, width="stretch"):
    with st.spinner("Buscando preço e proventos…"):
        info = ui.info_ativo(dados, regras, ticker)
    if info.preco and info.pagamentos_12m:
        st.session_state["bn_preco"] = round(info.preco, 2)
        st.session_state["bn_div"] = round(info.liquido_12m / 12, 4)
        st.session_state["bn_origem"] = (
            f"{info.ativo.ticker}: preço de hoje e média mensal dos proventos líquidos dos últimos 12 meses "
            f"({info.pagamentos_12m} pagamentos)."
        )
        st.session_state["ativo_ticker"] = info.ativo.ticker
        st.rerun()
    else:
        st.error(" ".join(info.avisos) or f"Não encontrei preço ou proventos de {ticker.upper()} nos últimos 12 meses.")
if origem := st.session_state.get("bn_origem"):
    st.caption(origem)

# ---- Parâmetros ----
st.session_state.setdefault("bn_preco", 7.13)
st.session_state.setdefault("bn_div", 0.09)
c1, c2 = st.columns(2)
preco = c1.number_input("Preço da cota (R$)", min_value=0.01, step=0.01, format="%.2f", key="bn_preco")
dividendo = c2.number_input(
    "Provento por cota, por mês (R$)", min_value=0.0001, step=0.01, format="%.4f", key="bn_div",
    help="Para ações que pagam poucas vezes por ano, use a média mensal.",
)
anos = st.slider("Prazo (anos)", 1, 50, 30)
magico = numero_magico(preco, dividendo)

inicio = st.radio("Como começar", ["Número mágico", "Quantidade de cotas", "Valor em reais"], horizontal=True)
if inicio == "Número mágico":
    cotas_iniciais = magico
elif inicio == "Quantidade de cotas":
    cotas_iniciais = int(st.number_input("Cotas no início", min_value=1, value=magico, step=1))
else:
    valor = st.number_input("Valor investido no início (R$)", min_value=0.0, value=1000.0, step=100.0)
    cotas_iniciais = int(valor // preco)
    st.caption(f"Compra {cotas_iniciais} cotas ({ui.brl(cotas_iniciais * preco)}).")

with st.expander("Aportes, inflação e cenários", icon=":material/tune:"):
    aporte = st.number_input("Aporte mensal (R$)", min_value=0.0, value=0.0, step=50.0)
    ipca = dados.indicador("IPCA_12M", 400)
    inflacao = st.number_input(
        "Inflação ao ano (%)", min_value=0.0, max_value=50.0, step=0.1,
        value=round(ipca.valor[1], 2) if ipca.ok else 4.0,
        help="Começa com o IPCA dos últimos 12 meses. Usada para mostrar os valores em dinheiro de hoje.",
    )
    valorizacao = st.number_input("Valorização da cota ao ano (%)", min_value=-50.0, max_value=50.0, value=0.0, step=0.5)
    cresc_div = st.number_input("Crescimento dos proventos ao ano (%)", min_value=-50.0, max_value=50.0, value=0.0, step=0.5)
    st.caption("Com tudo em zero, preço e provento ficam iguais por todo o prazo, como na planilha clássica.")

df, r = bola_de_neve(preco, dividendo, anos * 12, cotas_iniciais, aporte, valorizacao, cresc_div, inflacao)

# ---- Resultado (em abas) ----
aba_res, aba_nom, aba_hoje, aba_graf = st.tabs(["Resultado", "Tabela", "Em dinheiro de hoje", "Gráfico"])
por_ano = df.groupby("Ano").last()
moeda = ["Preço da cota", "Rendimento", "Aporte", "Sobra", "Patrimônio", "Rendimento (hoje)", "Patrimônio (hoje)"]

with aba_res:
    anos_txt = f"{anos} ano" + ("s" if anos > 1 else "")
    visual.frase(
        f"Começando com {visual.b(ui.num(cotas_iniciais, 0) + ' cotas')} ({ui.brl(cotas_iniciais * preco)})"
        + (f" e colocando {visual.b(ui.brl(aporte))} por mês" if aporte else "")
        + f" e reinvestindo todo provento, em {visual.b(anos_txt)} você teria cerca de {visual.b(ui.num(r.cotas_fim, 0) + ' cotas')}, "
        f"valendo {visual.b(ui.brl(r.patrimonio_fim))} e pagando {visual.b(ui.brl(r.renda_fim) + ' por mês')}. "
        f"Em dinheiro de hoje, descontada a inflação, essa renda equivale a {ui.brl(r.renda_fim_real)}."
    )
    m1, m2 = st.columns(2)
    m1.metric("Número mágico", f"{magico} cotas")
    m2.metric("Você coloca no início", ui.brl(cotas_iniciais * preco))
    m3, m4 = st.columns(2)
    m3.metric(f"Cotas no mês {r.meses}", ui.num(r.cotas_fim, 0), f"começou com {cotas_iniciais}", delta_color="off")
    m4.metric(f"Renda no mês {r.meses}", ui.brl(r.renda_fim), f"{ui.brl(r.renda_fim_real)} em dinheiro de hoje", delta_color="off")
    m5, m6 = st.columns(2)
    m5.metric(f"Patrimônio no mês {r.meses}", ui.brl(r.patrimonio_fim),
              f"{ui.brl(r.patrimonio_fim_real)} em dinheiro de hoje", delta_color="off")
    m6.metric("Multiplicador", f"{ui.num(r.multiplicador, 1)}x", f"sobre {ui.brl(r.total_aportado)} investidos", delta_color="off")
    if r.recorde_compra:
        st.caption(f"Recorde: {r.recorde_compra} cotas compradas num mês (mês {r.mes_recorde}).")

with aba_nom:
    mes_a_mes = st.toggle("Mostrar mês a mês (senão, o último mês de cada ano)", key="bn_mes_a_mes")
    tabela = df if mes_a_mes else df.groupby("Ano").tail(1)
    cols = ["Ano", "Mês", "Cotas", "Preço da cota", "Rendimento", "Cotas compradas", "Sobra", "Patrimônio"]
    if aporte:
        cols.insert(5, "Aporte")
    st.dataframe(ui.formatar_para_exibir(tabela[cols], moeda, [], ["Cotas", "Cotas compradas"]), hide_index=True, height=420)
    st.download_button(
        "Baixar tabela (CSV)", df.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
        file_name="bola_de_neve.csv", mime="text/csv", icon=":material/download:",
    )

with aba_hoje:
    tabela_hoje = df if st.session_state.get("bn_mes_a_mes") else df.groupby("Ano").tail(1)
    st.dataframe(
        ui.formatar_para_exibir(tabela_hoje[["Ano", "Mês", "Cotas", "Rendimento (hoje)", "Patrimônio (hoje)"]], moeda, [], ["Cotas"]),
        hide_index=True, height=420,
    )
    st.caption(f"Valores descontados por {ui.pct(inflacao)} de inflação ao ano.")

with aba_graf:
    st.markdown("**Renda mensal ao fim de cada ano**")
    st.line_chart(por_ano[["Rendimento", "Rendimento (hoje)"]].rename(
        columns={"Rendimento": "Nominal", "Rendimento (hoje)": "Em dinheiro de hoje"}), y_label="R$", height=260)
    st.markdown("**Cotas**")
    st.area_chart(por_ano["Cotas"], height=200)

st.caption(
    "Simulação com as premissas acima; na vida real preço e proventos mudam todo mês. "
    "Não considera taxas de corretagem nem impostos sobre vendas. Não é recomendação de investimento."
)
