"""Leitura de segredos: variável de ambiente primeiro, depois os Secrets do Streamlit.

Na nuvem (Streamlit Community Cloud), os segredos ficam em
Settings → Secrets do app, nunca no código nem no GitHub.
Modelo: .streamlit/secrets.toml.example
"""

from __future__ import annotations

import os

# (seção, chave) nos Secrets → variável de ambiente equivalente
_VARIAVEIS = {
    ("banco", "url"): "INVESTE_BANCO_URL",
    ("acesso", "senha"): "INVESTE_SENHA",
    ("brapi", "token"): "BRAPI_TOKEN",
}


def segredo(secao: str, chave: str) -> str | None:
    var = _VARIAVEIS.get((secao, chave))
    if var and os.environ.get(var):
        return os.environ[var].strip() or None
    try:
        import streamlit as st

        valor = st.secrets.get(secao, {}).get(chave)
    except Exception:  # sem arquivo de segredos: uso local
        return None
    if valor is None:
        return None
    valor = str(valor).strip()
    return valor or None
