import streamlit as st

from investe import ui

st.title("Mais")
ui.selo_demo()

CARTOES = [
    ("paginas/alertas.py", ":material/notifications:", "Alertas", "Seja avisado quando um preço chegar onde você quer."),
    ("paginas/imposto.py", ":material/receipt_long:", "Imposto de renda", "Se precisa pagar, quanto e até quando. E o que declarar."),
    ("paginas/importar.py", ":material/upload_file:", "Importar carteira", "Traga suas operações do arquivo da B3 ou da corretora."),
    ("paginas/ativo.py", ":material/search:", "Pesquisar ativo", "Preço, histórico, proventos e números de um ativo."),
    ("paginas/sim_comparar.py", ":material/compare:", "Comparar ativos", "Até 4 ativos lado a lado."),
    ("paginas/dicionario.py", ":material/menu_book:", "Dicionário", "Os termos do mercado em palavras simples."),
    ("paginas/configuracoes.py", ":material/settings:", "Conta e configurações", "Sair, backup dos seus dados e regras de imposto."),
]

for pagina, icone, titulo, descricao in CARTOES:
    with st.container(border=True):
        st.page_link(pagina, label=f"**{titulo}**", icon=icone)
        st.caption(descricao)
