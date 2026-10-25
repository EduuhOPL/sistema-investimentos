"""Peças visuais para quem não é do mercado: cartões coloridos, frases-resumo e gráficos simples."""

from __future__ import annotations

import html

import altair as alt
import pandas as pd
import streamlit as st

# Paleta (tons acessíveis no claro e no escuro)
VERDE, VERMELHO, AMARELO, AZUL, CINZA = "#1B7F5B", "#C2410C", "#B7791F", "#2563EB", "#6B7280"
CORES_CLASSES = ["#1B7F5B", "#2563EB", "#B7791F", "#7C3AED", "#0891B2", "#DB2777"]

_TONS = {
    "positivo": ("#E7F5EE", "#14532D", VERDE),
    "negativo": ("#FDECE4", "#7C2D12", VERMELHO),
    "alerta": ("#FEF6E0", "#713F12", AMARELO),
    "info": ("#E8F0FE", "#1E3A8A", AZUL),
    "neutro": ("#F3F4F6", "#1F2937", CINZA),
}

CSS_VISUAL = """
<style>
.cartao-v { border-radius: 16px; padding: 16px 18px; margin: 4px 0 10px; border-left: 6px solid var(--borda);
  background: var(--fundo); color: var(--texto); animation: surgir .35s ease-out both; }
.cartao-v .titulo { font-size: .85rem; opacity: .85; margin-bottom: 2px; }
.cartao-v .valor { font-size: 1.7rem; font-weight: 700; line-height: 1.2; }
.cartao-v .texto { font-size: .95rem; margin-top: 4px; line-height: 1.4; }
.frase-v { font-size: 1.08rem; line-height: 1.55; padding: 14px 16px; border-radius: 14px;
  background: rgba(27,127,91,.07); border: 1px solid rgba(27,127,91,.18); margin: 4px 0 12px; }
.frase-v b { color: #1B7F5B; }
.passos-v { counter-reset: passo; padding-left: 0; list-style: none; margin: 0; }
.passos-v li { counter-increment: passo; position: relative; padding: 8px 0 8px 42px; line-height: 1.4; }
.passos-v li::before { content: counter(passo); position: absolute; left: 0; top: 6px; width: 30px; height: 30px;
  border-radius: 50%; background: #1B7F5B; color: #fff; font-weight: 700; display: flex; align-items: center; justify-content: center; }
@media (prefers-color-scheme: dark) {
  .cartao-v { background: rgba(255,255,255,.05) !important; color: inherit !important; }
  .frase-v { background: rgba(27,127,91,.15); }
  .frase-v b { color: #4ADE80; }
}
@media (max-width: 640px) { .cartao-v .valor { font-size: 1.45rem; } .frase-v { font-size: 1rem; } }
</style>
"""


def aplicar() -> None:
    st.html(CSS_VISUAL)


def tom_de(valor: float | None, neutro_ate: float = 0.0) -> str:
    if valor is None or pd.isna(valor):
        return "neutro"
    if valor > neutro_ate:
        return "positivo"
    if valor < -neutro_ate:
        return "negativo"
    return "neutro"


def cartao(titulo: str, valor: str, texto: str = "", tom: str = "neutro") -> None:
    """Cartão grande e colorido: título pequeno, número grande, explicação em uma frase."""
    fundo, cor_texto, borda = _TONS.get(tom, _TONS["neutro"])
    st.html(
        f'<div class="cartao-v" style="--fundo:{fundo};--texto:{cor_texto};--borda:{borda}">'
        f'<div class="titulo">{html.escape(titulo)}</div><div class="valor">{html.escape(valor)}</div>'
        + (f'<div class="texto">{texto}</div>' if texto else "")
        + "</div>"
    )


def frase(texto_html: str) -> None:
    """Resumo em linguagem do dia a dia. Use <b>…</b> para destacar números."""
    st.html(f'<div class="frase-v">{texto_html}</div>')


def passos(itens: list[str]) -> None:
    st.html('<ol class="passos-v">' + "".join(f"<li>{i}</li>" for i in itens) + "</ol>")


def b(texto: str) -> str:
    """Negrito seguro para usar dentro de frase()."""
    return f"<b>{html.escape(texto)}</b>"


def rosca(valores: pd.Series, titulo_valor: str = "Valor", formato=None, altura: int = 260) -> None:
    """Gráfico de rosca (pizza com furo) com legenda e percentuais."""
    s = valores[valores > 0]
    if s.empty:
        return
    df = pd.DataFrame({"Parte": s.index.astype(str), "Valor": s.values})
    df["Percentual"] = df["Valor"] / df["Valor"].sum()
    if formato:
        df["Rótulo"] = df["Valor"].map(formato)
    base = alt.Chart(df).encode(
        theta=alt.Theta("Valor:Q", stack=True),
        color=alt.Color("Parte:N", scale=alt.Scale(range=CORES_CLASSES), legend=alt.Legend(orient="bottom", title=None)),
        tooltip=["Parte", alt.Tooltip("Percentual:Q", format=".1%")] + (["Rótulo"] if formato else []),
    )
    grafico = base.mark_arc(innerRadius=60, outerRadius=105, cornerRadius=4, padAngle=0.01)
    texto = base.mark_text(radius=128, size=13, fontWeight="bold").encode(text=alt.Text("Percentual:Q", format=".0%"))
    st.altair_chart((grafico + texto).properties(height=altura), width="stretch")


def barras_horizontais(valores: pd.Series, formato=None, cor: str = VERDE, altura_por_barra: int = 34) -> None:
    """Barras deitadas, boas para ranking no celular (rótulo à esquerda, valor na ponta)."""
    s = valores.dropna()
    if s.empty:
        return
    df = pd.DataFrame({"Item": s.index.astype(str), "Valor": s.values})
    df["Rótulo"] = df["Valor"].map(formato) if formato else df["Valor"].round(2).astype(str)
    df["Cor"] = df["Valor"].map(lambda v: cor if v >= 0 else VERMELHO)
    base = alt.Chart(df).encode(y=alt.Y("Item:N", sort=None, title=None), tooltip=["Item", "Rótulo"])
    barras = base.mark_bar(cornerRadiusEnd=4).encode(
        x=alt.X("Valor:Q", title=None, axis=alt.Axis(labels=False, ticks=False, grid=False)),
        color=alt.Color("Cor:N", scale=None),
    )
    rotulos = base.mark_text(align="left", dx=4).encode(x="Valor:Q", text="Rótulo:N")
    st.altair_chart((barras + rotulos).properties(height=max(120, altura_por_barra * len(df))), width="stretch")


def colunas_mensais(df: pd.DataFrame, x: str, y: str, cor: str | None = None, altura: int = 240,
                    titulo_y: str = "R$", cores: dict | None = None) -> None:
    """Colunas por mês (ex.: proventos). `cor` = coluna com a categoria (ex.: Recebido / A receber)."""
    enc = {
        "x": alt.X(f"{x}:N", sort=None, title=None, axis=alt.Axis(labelAngle=-45)),
        "y": alt.Y(f"{y}:Q", title=titulo_y),
        "tooltip": [x, alt.Tooltip(f"{y}:Q", format=",.2f")],
    }
    if cor:
        enc["color"] = alt.Color(
            f"{cor}:N", legend=alt.Legend(orient="bottom", title=None),
            scale=alt.Scale(domain=list(cores), range=list(cores.values())) if cores else alt.Undefined,
        )
    else:
        enc["color"] = alt.value(VERDE)
    st.altair_chart(alt.Chart(df).mark_bar(cornerRadiusEnd=3).encode(**enc).properties(height=altura), width="stretch")


def explicar(chave: str) -> None:
    """Linha discreta com a explicação de um termo."""
    from .textos import TERMOS

    t = TERMOS[chave]
    st.caption(f"**{t.simples}:** {t.explicacao}")
