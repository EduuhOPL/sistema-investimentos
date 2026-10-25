import streamlit as st

from investe import ui, visual
from investe.projecoes import projetar, resumir
from investe.simuladores import aporte_necessario, meta_de_renda

st.title("Meta de renda")
ui.selo_demo()
st.write("Quanto tempo leva para chegar à renda mensal que você quer, ou quanto precisa aportar por mês.")

dados, regras, dia = ui.obter_dados(), ui.regras(), ui.hoje()
with st.spinner("Carregando…"):
    v = ui.montar_visao(dados, regras)
    resumo = resumir(projetar(v.abertas, v.classes, v.precos, v.proventos, regras, dia, v.cambios))
    ipca = dados.indicador("IPCA_12M", 400)

c1, c2 = st.columns(2)
alvo = c1.number_input("Renda mensal desejada (R$)", min_value=50.0, value=3000.0, step=100.0)
inicial = c2.number_input(
    "Patrimônio que você já tem (R$)", min_value=0.0, value=float(round(resumo.valor_mercado, 2)), step=500.0,
    help="Começa com o valor de mercado da sua carteira cadastrada.",
)
rend_padrao = round(resumo.rendimento_liquido_carteira, 2) if resumo.rendimento_liquido_carteira else 8.0
c3, c4 = st.columns(2)
rendimento = c3.number_input(
    "Proventos ao ano (%)", min_value=0.1, max_value=30.0, value=float(rend_padrao), step=0.1,
    help="Proventos líquidos por ano sobre o patrimônio. Começa com o da sua carteira (ou 8%).",
)
valorizacao = c4.number_input("Valorização ao ano (%)", min_value=-20.0, max_value=30.0, value=0.0, step=0.5)

with st.expander("Inflação e reinvestimento", icon=":material/tune:"):
    corrigir = st.toggle("Manter a meta em dinheiro de hoje (corrigir pela inflação)", value=True)
    inflacao = st.number_input(
        "Inflação ao ano (%)", min_value=0.0, max_value=30.0, step=0.1,
        value=round(ipca.valor[1], 2) if ipca.ok else 4.0, disabled=not corrigir,
    )
    reinvestir = st.toggle("Reinvestir os proventos até chegar à meta", value=True)
inflacao_uso = inflacao if corrigir else 0.0

aba_tempo, aba_aporte = st.tabs(["Quanto tempo leva?", "Quanto aportar?"])

with aba_tempo:
    aporte = st.number_input("Aporte mensal (R$)", min_value=0.0, value=1000.0, step=100.0)
    r = meta_de_renda(alvo, inicial, aporte, rendimento, valorizacao, reinvestir, inflacao_uso)
    if r.atingiu:
        anos_m, meses_m = divmod(r.meses, 12)
        prazo = (f"{anos_m} ano{'s' if anos_m != 1 else ''}" if anos_m else "") + (" e " if anos_m and meses_m else "") + \
            (f"{meses_m} {'mês' if meses_m == 1 else 'meses'}" if meses_m else "")
        visual.frase(
            f"Colocando {visual.b(ui.brl(aporte) + ' por mês')}"
            + (" e reinvestindo os proventos" if reinvestir else "")
            + f", você chega a {visual.b(ui.brl(alvo) + ' de renda por mês')}"
            + (" (em dinheiro de hoje)" if corrigir else "") + f" em {visual.b(prazo)}."
        )
        anos, meses = divmod(r.meses, 12)
        st.metric("Tempo até a meta", f"{anos} anos e {meses} meses" if anos else f"{meses} meses")
        m1, m2 = st.columns(2)
        m1.metric("Patrimônio na data", ui.brl(r.patrimonio_final))
        m2.metric("Total que você terá aportado", ui.brl(r.total_aportado))
    else:
        st.warning("Com esses números, a meta não é alcançada em 60 anos. Aumente o aporte ou revise as premissas.")
    por_ano = r.serie.groupby("Ano").last()
    st.markdown("**Renda mensal x meta, ao fim de cada ano**")
    st.line_chart(por_ano[["Renda mensal", "Meta corrigida"]].rename(columns={"Meta corrigida": "Meta"}), y_label="R$", height=260)
    st.markdown("**Patrimônio x total aportado**")
    st.line_chart(por_ano[["Patrimônio", "Total aportado"]], y_label="R$", height=220)

with aba_aporte:
    prazo = st.slider("Em quantos anos?", 1, 40, 15)
    try:
        necessario = aporte_necessario(alvo, inicial, prazo, rendimento, valorizacao, reinvestir, inflacao_uso)
    except ValueError as e:
        st.warning(str(e))
    else:
        texto = "já basta o que você tem" if necessario == 0 else "por mês"
        st.metric(f"Aporte para chegar em {prazo} anos", ui.brl(necessario), texto, delta_color="off")
        if corrigir and necessario:
            st.caption("O aporte sobe com a inflação a cada mês, para manter o mesmo valor em dinheiro de hoje.")

st.caption(
    "Premissas fixas para todo o prazo; na prática proventos, preços e inflação variam. "
    "Não considera impostos sobre vendas. Não é recomendação de investimento."
)
