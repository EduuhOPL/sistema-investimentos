"""Quem está usando o sistema.

Três modos, decididos pelos Secrets:
- [supabase] url + chave  → login por e-mail; cada pessoa com seus dados.
- só [acesso] senha       → uso individual protegido por senha.
- nada                    → uso individual no próprio computador, sem login.
"""

from __future__ import annotations

import hmac
import time

import streamlit as st

from .autenticacao import SENHA_MINIMA, ErroAuth, Sessao, SupabaseAuth
from .db import USUARIO_LOCAL
from .segredos import segredo

CHAVE_SESSAO = "acesso_liberado"
CHAVE_USUARIO = "usuario_sessao"


def modo() -> str:
    if segredo("supabase", "url") and segredo("supabase", "chave"):
        return "contas"
    if segredo("acesso", "senha"):
        return "senha"
    return "aberto"


def cliente_auth() -> SupabaseAuth:
    return SupabaseAuth(segredo("supabase", "url"), segredo("supabase", "chave"))


def usuario_atual() -> str:
    sessao: Sessao | None = st.session_state.get(CHAVE_USUARIO)
    return sessao.id if sessao else USUARIO_LOCAL


def email_atual() -> str | None:
    sessao: Sessao | None = st.session_state.get(CHAVE_USUARIO)
    return sessao.email if sessao else None


def senha_confere(digitada: str, correta: str) -> bool:
    return hmac.compare_digest(digitada.encode("utf-8"), correta.encode("utf-8"))


def _apresentacao() -> None:
    st.title("Meus Investimentos")
    st.write(
        "Mercado de hoje, sua carteira e simuladores de renda passiva: bola de neve, "
        "\"e se eu comprar?\", meta de renda e comparação de ativos."
    )


def _tela_contas(ao_entrar) -> None:
    _apresentacao()
    auth = cliente_auth()
    link_app = segredo("supabase", "url_app")
    entrar, criar, esqueci = st.tabs(["Entrar", "Criar conta", "Esqueci a senha"])
    with entrar:
        with st.form("form_entrar"):
            email = st.text_input("E-mail", key="login_email")
            senha = st.text_input("Senha", type="password", key="login_senha")
            ok = st.form_submit_button("Entrar", type="primary")
        if ok:
            try:
                ao_entrar(auth.entrar(email, senha))
            except ErroAuth as e:
                time.sleep(1)
                st.error(str(e))
    with criar:
        with st.form("form_criar"):
            email_n = st.text_input("E-mail", key="novo_email")
            senha_n = st.text_input(f"Senha (mínimo {SENHA_MINIMA} caracteres)", type="password", key="novo_senha")
            senha_c = st.text_input("Repita a senha", type="password", key="novo_senha2")
            aceito = st.checkbox(
                "Entendo que o sistema mostra dados e simulações, não recomendações de investimento, "
                "e que meus dados de carteira ficam guardados para eu usar."
            )
            ok_n = st.form_submit_button("Criar conta", type="primary")
        if ok_n:
            if senha_n != senha_c:
                st.error("As senhas não conferem.")
            elif not aceito:
                st.error("Marque a caixa de confirmação para continuar.")
            else:
                try:
                    sessao = auth.cadastrar(email_n, senha_n, link_app)
                except ErroAuth as e:
                    st.error(str(e))
                else:
                    if sessao:
                        ao_entrar(sessao)
                    else:
                        st.success("Conta criada. Enviamos um link de confirmação para o seu e-mail; depois é só entrar.")
    with esqueci:
        with st.form("form_esqueci"):
            email_r = st.text_input("E-mail da conta", key="rec_email")
            ok_r = st.form_submit_button("Enviar link")
        if ok_r:
            try:
                auth.recuperar_senha(email_r, link_app)
            except ErroAuth as e:
                st.error(str(e))
            else:
                st.success("Se existir uma conta com esse e-mail, enviamos um link para criar uma senha nova.")


def _ao_entrar(sessao: Sessao) -> None:
    st.session_state[CHAVE_USUARIO] = sessao
    # Dados lançados antes do login por e-mail passam para a conta do dono
    dono = segredo("acesso", "email_dono")
    if dono and sessao.email.lower() == dono.lower():
        from .ui import obter_banco

        n = obter_banco().transferir_dados(USUARIO_LOCAL, sessao.id)
        if n:
            st.session_state["aviso_transferencia"] = n
    st.rerun()


def exigir_login() -> None:
    """Para a execução da página até a pessoa entrar."""
    m = modo()
    if m == "contas":
        if st.session_state.get(CHAVE_USUARIO):
            return
        _tela_contas(_ao_entrar)
        st.stop()
    if m == "senha" and not st.session_state.get(CHAVE_SESSAO):
        _apresentacao()
        correta = segredo("acesso", "senha")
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


def sair() -> None:
    sessao: Sessao | None = st.session_state.pop(CHAVE_USUARIO, None)
    st.session_state.pop(CHAVE_SESSAO, None)
    if sessao and modo() == "contas":
        cliente_auth().sair(sessao.access_token)


def barra_lateral() -> None:
    m = modo()
    if m == "contas" and email_atual():
        st.sidebar.caption(f"Conectado como {email_atual()}")
    if m != "aberto" and st.sidebar.button("Sair", icon=":material/logout:"):
        sair()
        st.rerun()
