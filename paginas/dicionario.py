import unicodedata

import streamlit as st

from investe import ui
from investe.textos import TERMOS


def _sem_acento(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


st.title("Dicionário")
st.write("Os termos do mercado financeiro explicados em poucas palavras.")
ui.selo_demo()

busca = st.text_input("Procurar termo", placeholder="Ex.: dividendo, Selic, data-com", key="dic_busca")
alvo = _sem_acento(busca.strip())
achados = [
    t for t in TERMOS.values()
    if not alvo or alvo in _sem_acento(" ".join([t.simples, t.explicacao, t.tecnico]))
]
if not achados:
    st.info("Nenhum termo encontrado. Tente outra palavra.")
for t in sorted(achados, key=lambda t: _sem_acento(t.simples)):
    with st.container(border=True):
        titulo = f"**{t.simples}**" + (f"  ·  _{t.tecnico}_" if t.tecnico else "")
        st.markdown(titulo)
        st.write(t.explicacao)
        if t.exemplo:
            st.caption(f"Exemplo: {t.exemplo}")
