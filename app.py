"""Ponto de entrada. Rode com:  streamlit run app.py"""

import streamlit as st

from investe.acesso import botao_sair, exigir_login

st.set_page_config(page_title="Meus Investimentos", page_icon=":material/savings:", layout="wide")

exigir_login()

paginas = [
    st.Page("paginas/inicio.py", title="Visão geral", icon=":material/dashboard:", default=True),
    st.Page("paginas/carteira.py", title="Carteira", icon=":material/account_balance_wallet:"),
    st.Page("paginas/proventos.py", title="Proventos", icon=":material/payments:"),
    st.Page("paginas/renda_passiva.py", title="Renda passiva", icon=":material/trending_up:"),
    st.Page("paginas/ativo.py", title="Pesquisar ativo", icon=":material/search:"),
    st.Page("paginas/configuracoes.py", title="Configurações", icon=":material/settings:"),
]

navegacao = st.navigation(paginas)
botao_sair()
navegacao.run()
