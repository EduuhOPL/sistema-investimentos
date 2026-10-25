from datetime import timedelta

import pandas as pd
import streamlit as st

from investe import ui, visual
from investe.projecoes import projetar, resumir
from investe.proventos import total_liquido
from investe.textos import ajuda

st.title("Minha carteira")
ui.selo_demo()

# Atalhos para as outras telas da carteira
with st.container(horizontal=True, key="atalhos_carteira"):
    st.page_link("paginas/carteira.py", label="Lançar", icon=":material/add_circle:")
    st.page_link("paginas/importar.py", label="Importar", icon=":material/upload_file:")
    st.page_link("paginas/proventos.py", label="Proventos", icon=":material/payments:")
    st.page_link("paginas/renda_passiva.py", label="Renda", icon=":material/trending_up:")
    st.page_link("paginas/imposto.py", label="Imposto", icon=":material/receipt_long:")

dados, regras, dia = ui.obter_dados(), ui.regras(), ui.hoje()
with st.spinner("Atualizando cotações e proventos…"):
    v = ui.montar_visao(dados, regras)

if v.erro:
    st.error(v.erro)

if not v.abertas:
    visual.cartao(
        "Sua carteira", "Ainda vazia",
        "Registre uma compra que você já fez para acompanhar quanto seus investimentos valem e quanto rendem. "
        "Ainda não investiu? Teste antes nos simuladores.", "info",
    )
    st.page_link("paginas/carteira.py", label="Registrar uma compra", icon=":material/add_circle:")
    st.page_link("paginas/importar.py", label="Importar do arquivo da B3 ou da corretora", icon=":material/upload_file:")
    st.page_link("paginas/simuladores.py", label="Ir para os simuladores", icon=":material/calculate:")
    ui.mostrar_avisos(v.avisos)
    st.stop()

df = ui.tabela_posicoes(v, dia)
valor = df["Valor de mercado"].sum(skipna=True)
custo = df.loc[df["Valor de mercado"].notna(), "Custo"].sum()
valorizacao = valor - custo
pct_val = valorizacao / custo * 100 if custo else None
pagos, futuros = v.pagos_e_futuros(dia)
prov_12m = total_liquido(pagos, desde=dia - timedelta(days=365))
resumo = resumir(projetar(v.abertas, v.classes, v.precos, v.proventos, regras, dia, v.cambios))

# ---------------- Resumo em palavras ----------------
ganho = "ganhando" if valorizacao >= 0 else "perdendo"
texto = (
    f"Seus investimentos valem {visual.b(ui.brl(valor))} hoje. Você pagou {visual.b(ui.brl(custo))} por eles "
    f"e está {ganho} {visual.b(ui.brl(abs(valorizacao)) + ' (' + ui.pct(abs(pct_val) if pct_val else 0, 1) + ')')} no preço."
)
if prov_12m:
    texto += f" No último ano você recebeu {visual.b(ui.brl(prov_12m))} em proventos, cerca de {visual.b(ui.brl(prov_12m / 12))} por mês."
visual.frase(texto)

c1, c2 = st.columns(2)
c1.metric("Valem hoje", ui.brl(valor), help=ajuda("patrimonio"))
c2.metric("Ganho no preço", ui.brl(valorizacao), ui.pct(pct_val), help=ajuda("valorizacao"))
c3, c4 = st.columns(2)
c3.metric("Proventos 12 meses", ui.brl(prov_12m), help=ajuda("provento"))
c4.metric("Renda por mês", ui.brl(resumo.renda_mensal),
          help="Estimativa: média por mês se os ativos pagarem o mesmo que nos últimos 12 meses.")

sem_preco = df[df["Valor de mercado"].isna()]["Ativo"].tolist()
if sem_preco:
    st.warning(f"Sem preço agora, fora dos totais: {', '.join(sem_preco)}.", icon=":material/warning:")

aba_onde, aba_ativos, aba_rec = st.tabs(["Onde está seu dinheiro", "Por ativo", "Vou receber"])

with aba_onde:
    alocacao = df.groupby("Classe")["Valor de mercado"].sum().sort_values(ascending=False)
    visual.rosca(alocacao, formato=ui.brl)
    maior = df.iloc[0]
    if pd.notna(maior["Peso %"]) and maior["Peso %"] > 30:
        st.caption(f"{maior['Ativo']} é {ui.pct(maior['Peso %'], 0)} da carteira. Concentrar muito num ativo aumenta o risco.")

with aba_ativos:
    st.markdown("**Quanto cada ativo ganha ou perde no preço**")
    visual.barras_horizontais(df.set_index("Ativo")["Valorização"].sort_values(ascending=False), formato=ui.brl)
    st.caption("Sem contar os proventos. Veja tudo em Lançar → Posições.")

with aba_rec:
    if not futuros:
        st.caption("Nenhum provento anunciado para você receber agora.")
    for r in sorted(futuros, key=lambda r: r.data_referencia):
        quando = "dia " + ui.data_br(r.data_referencia) + (" (aprox.)" if r.data_estimada else "")
        st.write(f":material/payments: **{ui.brl(r.valor_liquido)}** de {r.provento.ticker}, {quando}")

ui.aviso_projecao()
ui.mostrar_avisos(v.avisos)
