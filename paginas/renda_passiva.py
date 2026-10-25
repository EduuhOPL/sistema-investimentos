import pandas as pd
import streamlit as st

from investe import ui
from investe.textos import ajuda, nome
from investe.modelos import NOMES_CLASSES
from investe.projecoes import calcular_meta, projetar, resumir

st.title("Renda passiva")
ui.selo_demo()

dados, regras, dia = ui.obter_dados(), ui.regras(), ui.hoje()
with st.spinner("Calculando…"):
    v = ui.montar_visao(dados, regras)
if v.erro:
    st.error(v.erro)
if not v.abertas:
    st.info("Lance operações na Carteira para projetar sua renda.")
    st.stop()

projecoes = projetar(v.abertas, v.classes, v.precos, v.proventos, regras, dia, v.cambios)
resumo = resumir(projecoes)

_aba0, _aba1, _aba2 = st.tabs(['Projeção', 'Por ativo', 'Meta'])

with _aba0:
    c1, c2 = st.columns(2)
    c1.metric("Renda mensal projetada", ui.brl(resumo.renda_mensal), help="Média mensal, líquida de IR retido na fonte.")
    c2.metric("Renda anual projetada", ui.brl(resumo.renda_anual))
    st.metric(
        "Rendimento líquido da carteira", ui.pct(resumo.rendimento_liquido_carteira) + " a.a.",
        help="Renda anual projetada dividida pelo valor de mercado atual.",
    )
    ui.aviso_projecao()
    st.caption(
        "Premissa: cada ativo paga nos próximos 12 meses o mesmo que pagou por cota nos últimos 12, "
        "com a quantidade que você tem hoje. JCP já entra com 15% descontados."
    )
    if resumo.ativos_sem_preco:
        st.warning(f"Sem cotação agora (fora do rendimento %): {', '.join(resumo.ativos_sem_preco)}.")


with _aba1:
    tabela = pd.DataFrame(
        [
            {
                "Ativo": p.ticker,
                "Classe": NOMES_CLASSES.get(p.classe, p.classe),
                "Quantidade": ui.qtd(p.quantidade),
                "Proventos por cota (12m)": ui.num(p.por_cota_12m_bruto, 4),
                "Pagamentos (12m)": p.pagamentos_12m,
                nome("dy"): ui.pct(p.dy_12m),
                nome("yoc"): ui.pct(p.yield_on_cost),
                "Renda anual": ui.brl(p.renda_anual),
                "Renda mensal média": ui.brl(p.renda_mensal),
            }
            for p in projecoes
        ]
    )
    st.dataframe(tabela, hide_index=True)
    st.caption(f"{nome('dy')}: proventos dos últimos 12 meses ÷ preço de hoje. {nome('yoc')}: os mesmos proventos ÷ o preço que você pagou.")


with _aba2:
    c1, c2 = st.columns(2)
    renda_alvo = c1.number_input("Renda mensal desejada (R$)", min_value=0.0, value=1000.0, step=100.0)
    padrao = round(resumo.rendimento_liquido_carteira, 2) if resumo.rendimento_liquido_carteira else 8.0
    rendimento = c2.number_input(
        "Rendimento anual líquido considerado (%)", min_value=0.1, max_value=50.0, value=float(padrao), step=0.1,
        help="Começa com o rendimento atual da sua carteira. Ajuste para testar cenários.",
    )
    if renda_alvo > 0:
        meta = calcular_meta(renda_alvo, rendimento, resumo.valor_mercado)
        m1, m2, m3 = st.columns(3)
        m1.metric("Patrimônio necessário", ui.brl(meta.capital_necessario))
        m2.metric("Você tem hoje", ui.brl(meta.valor_atual))
        m3.metric("Falta", ui.brl(meta.falta))
        st.progress(meta.progresso_pct / 100, text=f"{ui.pct(meta.progresso_pct, 1)} do caminho")
        st.caption(
            f"Conta: {ui.brl(renda_alvo)} × 12 ÷ {ui.pct(rendimento)} = {ui.brl(meta.capital_necessario)}. "
            "Supõe que o rendimento se mantém; na prática ele varia."
        )

ui.aviso_projecao()
ui.mostrar_avisos(v.avisos)
