"""Tela de senha. Só aparece quando há uma senha nos segredos (uso na nuvem)."""

from __future__ import annotations

import hmac
import time

import streamlit as st

from .segredos import segredo

CHAVE_SESSAO = "acesso_liberado"


def senha_configurada() -> bool:
    return segredo("acesso", "senha") is not None


def senha_confere(digitada: str, correta: str) -> bool:
    return hmac.compare_digest(digitada.encode("utf-8"), correta.encode("utf-8"))


def exigir_login() -> None:
    """Para a execução da página até a senha correta ser digitada."""
    correta = segredo("acesso", "senha")
    if correta is None or st.session_state.get(CHAVE_SESSAO):
        return
    st.title("Meus Investimentos")
    with st.form("login"):
        digitada = st.text_input("Senha", type="password")
        entrar = st.form_submit_button("Entrar", type="primary")
    if entrar:
        if senha_confere(digitada, correta):
            st.session_state[CHAVE_SESSAO] = True
            st.rerun()
        time.sleep(1.5)  # atrasa tentativas repetidas
        st.error("Senha incorreta.")
    st.stop()


def botao_sair() -> None:
    if senha_configurada() and st.session_state.get(CHAVE_SESSAO):
        if st.sidebar.button("Sair", icon=":material/logout:"):
            st.session_state.pop(CHAVE_SESSAO, None)
            st.rerun()
