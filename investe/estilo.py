"""Visual e facilidades para celular: CSS responsivo, animações e barra de navegação inferior."""

from __future__ import annotations

import streamlit as st

CSS = """
<style>
/* ---------- Animações ---------- */
@keyframes surgir { from { opacity: 0; transform: translateY(10px); } to { opacity: 1; transform: none; } }
@keyframes aparecer { from { opacity: 0; } to { opacity: 1; } }

[data-testid="stMainBlockContainer"] > div > [data-testid="stVerticalBlock"] > [data-testid="stElementContainer"]:not(:has(.st-key-barra_inferior)),
[data-testid="stMainBlockContainer"] > div > [data-testid="stVerticalBlock"] > [data-testid="stHorizontalBlock"],
[data-testid="stMainBlockContainer"] > div > [data-testid="stVerticalBlock"] > [data-testid="stLayoutWrapper"]:not(:has(.st-key-barra_inferior)) {
  animation: surgir .38s ease-out both;
}
[data-testid="stMainBlockContainer"] > div > [data-testid="stVerticalBlock"] > *:nth-child(2) { animation-delay: .03s; }
[data-testid="stMainBlockContainer"] > div > [data-testid="stVerticalBlock"] > *:nth-child(3) { animation-delay: .06s; }
[data-testid="stMainBlockContainer"] > div > [data-testid="stVerticalBlock"] > *:nth-child(4) { animation-delay: .09s; }
[data-testid="stMainBlockContainer"] > div > [data-testid="stVerticalBlock"] > *:nth-child(5) { animation-delay: .12s; }
[data-testid="stMainBlockContainer"] > div > [data-testid="stVerticalBlock"] > *:nth-child(n+6) { animation-delay: .15s; }
[data-baseweb="tab-panel"] { animation: aparecer .25s ease-out; }

/* ---------- Topo e rodapé fixos: só o meio rola ---------- */
html, body { overscroll-behavior: none; }
[data-testid="stApp"] { height: 100dvh; }
[data-testid="stMain"] { overscroll-behavior-y: contain; -webkit-overflow-scrolling: touch; }
[data-testid="stHeader"] {
  position: fixed !important; top: 0; left: 0; right: 0; z-index: 999991;
  background: #FFFFFF; border-bottom: 1px solid rgba(0, 0, 0, .06);
  transform: translateZ(0);
}
/* A barra de baixo nunca anima, nunca esmaece durante a atualização e não herda movimento */
.st-key-barra_inferior, .st-key-barra_inferior *,
[data-testid="stLayoutWrapper"]:has(> .st-key-barra_inferior),
[data-testid="stElementContainer"]:has(.st-key-barra_inferior),
[data-stale="true"]:has(.st-key-barra_inferior) {
  animation: none !important; transition: none !important; opacity: 1 !important;
}
[data-testid="stLayoutWrapper"]:has(> .st-key-barra_inferior),
[data-testid="stElementContainer"]:has(.st-key-barra_inferior) { transform: none !important; filter: none !important; }

/* ---------- Cartões de números ---------- */
[data-testid="stMetric"] {
  background: rgba(27, 127, 91, 0.05);
  border: 1px solid rgba(27, 127, 91, 0.14);
  border-radius: 14px;
  padding: 12px 14px;
  transition: transform .15s ease, box-shadow .15s ease;
}
[data-testid="stMetric"]:hover { box-shadow: 0 4px 14px rgba(0, 0, 0, .06); }
[data-testid="stMetric"]:active { transform: scale(.98); }

/* ---------- Botões e links com toque confortável ---------- */
[data-testid="stBaseButton-primary"], [data-testid="stBaseButton-secondary"],
[data-testid="stDownloadButton"] button, [data-testid="stFormSubmitButton"] button {
  min-height: 44px;
  border-radius: 12px;
  transition: transform .12s ease, box-shadow .12s ease;
}
[data-testid="stBaseButton-primary"]:active, [data-testid="stBaseButton-secondary"]:active,
[data-testid="stFormSubmitButton"] button:active { transform: scale(.96); }
[data-testid="stPageLink"] a { border-radius: 12px; min-height: 44px; transition: background .15s ease; }
[data-testid="stExpander"] details { border-radius: 12px; }
[data-testid="stDataFrame"] { border-radius: 12px; overflow: hidden; }

/* ---------- Atalhos em "pílulas" ---------- */
.st-key-atalhos_carteira { gap: .4rem !important; flex-wrap: wrap; }
.st-key-atalhos_carteira [data-testid="stPageLink"] a {
  border: 1px solid rgba(27,127,91,.35); border-radius: 999px; padding: 4px 12px; min-height: 38px; background: rgba(27,127,91,.06);
}

/* ---------- Abas roláveis com o dedo ---------- */
[data-baseweb="tab-list"] { overflow-x: auto; scrollbar-width: none; -webkit-overflow-scrolling: touch; }
[data-baseweb="tab-list"]::-webkit-scrollbar { display: none; }
button[role="tab"] { white-space: nowrap; }

/* ---------- Celular ---------- */
@media (max-width: 640px) {
  [data-testid="stMainBlockContainer"] { padding: 3.2rem .85rem 6.5rem; }
  h1 { font-size: 1.75rem !important; }
  h2, h3 { font-size: 1.2rem !important; }
  [data-testid="stMetricValue"] { font-size: 1.45rem; }
  [data-testid="stMetric"] { padding: 10px 12px; }
  /* 16px evita o zoom automático do iPhone ao tocar num campo */
  input, textarea, select, [data-baseweb="select"] * { font-size: 16px !important; }
  button[role="tab"] { padding: 10px 12px; }
  /* Pares de cartões ficam lado a lado em vez de empilhar */
  [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] [data-testid="stMetric"]) {
    flex-wrap: nowrap !important; gap: .5rem;
  }
  [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] [data-testid="stMetric"]) > [data-testid="stColumn"] {
    min-width: 0 !important; flex: 1 1 0 !important; width: auto !important;
  }
}

/* ---------- Barra inferior (só no celular) ---------- */
.st-key-barra_inferior {
  position: fixed; left: 0; right: 0; bottom: 0; z-index: 999990;
  background: #1B7F5B;
  box-shadow: 0 -4px 18px rgba(0, 0, 0, .18);
  border-radius: 18px 18px 0 0;
  padding: 6px 6px calc(6px + env(safe-area-inset-bottom));
  height: calc(68px + env(safe-area-inset-bottom)); box-sizing: border-box; overflow: hidden;
  transform: translateZ(0);
  will-change: transform;
}
.st-key-barra_inferior [data-testid="stPageLink"] a,
.st-key-barra_inferior [data-testid="stPageLink"] a * { color: #FFFFFF !important; }
.st-key-barra_inferior [data-testid="stPageLink"] a [data-testid="stIconMaterial"] { font-size: 1.4rem !important; }
.st-key-barra_inferior [data-testid="stPageLink"] a:hover { background: rgba(255, 255, 255, .14) !important; }
.st-key-barra_inferior [data-testid="stPageLink"] a[aria-current="page"],
.st-key-barra_inferior [data-testid="stPageLink"] a.active,
.st-key-barra_inferior [data-testid="stPageLink"] a[class*="active" i] {
  background: rgba(255, 255, 255, .22) !important; font-weight: 600;
}
.st-key-barra_inferior [data-testid="stHorizontalBlock"] { flex-wrap: nowrap !important; gap: 2px !important; }
.st-key-barra_inferior [data-testid="stColumn"] { min-width: 0 !important; flex: 1 1 0 !important; width: auto !important; }
.st-key-barra_inferior [data-testid="stPageLink"] a {
  flex-direction: column; justify-content: center; align-items: center; gap: 0;
  min-height: 52px; padding: 4px 0; border-radius: 10px;
}
.st-key-barra_inferior [data-testid="stPageLink"] a p, .st-key-barra_inferior [data-testid="stPageLink"] a span { font-size: .74rem !important; line-height: 1.15; }
.st-key-barra_inferior [data-testid="stPageLink"] a:active { background: rgba(255, 255, 255, .22) !important; }
@media (min-width: 641px) { .st-key-barra_inferior { display: none; } }
@media (prefers-color-scheme: dark) {
  [data-testid="stHeader"] { background: #0E1117; border-bottom-color: rgba(255, 255, 255, .08); }
  [data-testid="stMetric"] { background: rgba(255, 255, 255, .04); border-color: rgba(255, 255, 255, .1); }
}

/* Quem prefere menos movimento não vê animações */
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { animation: none !important; transition: none !important; }
}
</style>
"""

ITENS_BARRA = [
    ("paginas/mercado.py", "Início", ":material/home:"),
    ("paginas/encontrar.py", "Descobrir", ":material/travel_explore:"),
    ("paginas/simuladores.py", "Simular", ":material/calculate:"),
    ("paginas/inicio.py", "Carteira", ":material/account_balance_wallet:"),
    ("paginas/mais.py", "Mais", ":material/apps:"),
]


def aplicar_estilo() -> None:
    from .visual import aplicar

    # st.markdown aplica o estilo já no primeiro desenho da tela (st.html aplica um instante depois),
    # então a barra de baixo nasce no lugar certo, sem "pular".
    st.markdown(CSS, unsafe_allow_html=True)
    aplicar()


def barra_inferior() -> None:
    """Atalhos fixos no rodapé, como num aplicativo. Some em telas grandes."""
    with st.container(key="barra_inferior"):
        for coluna, (pagina, rotulo, icone) in zip(st.columns(len(ITENS_BARRA)), ITENS_BARRA):
            coluna.page_link(pagina, label=rotulo, icon=icone)
