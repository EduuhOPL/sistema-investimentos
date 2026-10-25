"""Ponto de entrada. Rode com:  streamlit run app.py"""

import streamlit as st

from investe.acesso import exigir_login
from investe.estilo import aplicar_estilo, barra_inferior

st.set_page_config(page_title="Meus Investimentos", page_icon=":material/savings:", layout="wide")

aplicar_estilo()
exigir_login()

paginas = {
    "": [
        st.Page("paginas/mercado.py", title="Mercado hoje", icon=":material/monitoring:", default=True),
    ],
    "Simuladores": [
        st.Page("paginas/simuladores.py", title="Todos os simuladores", icon=":material/calculate:"),
        st.Page("paginas/sim_bola_de_neve.py", title="Bola de neve", icon=":material/ac_unit:"),
        st.Page("paginas/sim_comprar.py", title="E se eu comprar?", icon=":material/add_shopping_cart:"),
        st.Page("paginas/sim_meta.py", title="Meta de renda", icon=":material/flag:"),
        st.Page("paginas/sim_comparar.py", title="Comparar ativos", icon=":material/compare:"),
    ],
    "Minha carteira": [
        st.Page("paginas/inicio.py", title="Resumo", icon=":material/dashboard:"),
        st.Page("paginas/carteira.py", title="Posições e operações", icon=":material/account_balance_wallet:"),
        st.Page("paginas/proventos.py", title="Proventos", icon=":material/payments:"),
        st.Page("paginas/renda_passiva.py", title="Renda passiva", icon=":material/trending_up:"),
    ],
    "Mais": [
        st.Page("paginas/ativo.py", title="Pesquisar ativo", icon=":material/search:"),
        st.Page("paginas/configuracoes.py", title="Configurações", icon=":material/settings:"),
    ],
}

# Menu em abas no topo; no celular, uma barra fixa embaixo com os atalhos principais
navegacao = st.navigation(paginas, position="top")
barra_inferior()
navegacao.run()
