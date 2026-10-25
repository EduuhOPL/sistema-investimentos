import streamlit as st

from investe import ui

st.title("Simuladores")
ui.selo_demo()
st.write("Teste uma decisão antes de tomá-la. Todos usam preços e proventos de hoje.")

CARTOES = [
    ("paginas/sim_bola_de_neve.py", ":material/ac_unit:", "Bola de neve",
     "Quanto um investimento cresce reinvestindo todo provento. Inclui o número mágico."),
    ("paginas/sim_comprar.py", ":material/add_shopping_cart:", "E se eu comprar?",
     "O efeito de uma compra na sua renda, no preço médio e no peso da carteira, comparado ao CDI."),
    ("paginas/sim_meta.py", ":material/flag:", "Meta de renda",
     "Quanto tempo leva para chegar a R$ X por mês, ou quanto aportar para chegar no prazo."),
    ("paginas/sim_comparar.py", ":material/compare:", "Comparar ativos",
     "Até 4 ativos lado a lado: proventos, indicadores e quanto rendem com o mesmo valor."),
]

for pagina, icone, titulo, descricao in CARTOES:
    with st.container(border=True):
        st.page_link(pagina, label=f"**{titulo}**", icon=icone)
        st.caption(descricao)

st.caption("Simulações para apoiar sua decisão. Não são recomendação de investimento.")
