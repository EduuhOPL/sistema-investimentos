from datetime import timedelta

import pandas as pd
import streamlit as st

from investe import ui
from investe.projecoes import projetar, resumir
from investe.proventos import total_liquido

st.title("Minha carteira")
ui.selo_demo()

dados, regras, dia = ui.obter_dados(), ui.regras(), ui.hoje()
with st.spinner("Atualizando cotações e proventos…"):
    v = ui.montar_visao(dados, regras)

if v.erro:
    st.error(v.erro)

if not v.abertas:
    st.info(
        "Sua carteira ainda está vazia. Lance uma compra que você já fez, "
        "ou teste antes nos simuladores.", icon=":material/info:",
    )
    st.page_link("paginas/carteira.py", label="Lançar uma operação", icon=":material/add_circle:")
    st.page_link("paginas/sim_comprar.py", label="Simular uma compra", icon=":material/add_shopping_cart:")
    ui.mostrar_avisos(v.avisos)
    st.stop()

df = ui.tabela_posicoes(v, dia)
valor = df["Valor de mercado"].sum(skipna=True)
custo = df.loc[df["Valor de mercado"].notna(), "Custo"].sum()
valorizacao = valor - custo
pagos, futuros = v.pagos_e_futuros(dia)
prov_12m = total_liquido(pagos, desde=dia - timedelta(days=365))
resumo = resumir(projetar(v.abertas, v.classes, v.precos, v.proventos, regras, dia))

aba_num, aba_aloc, aba_pos, aba_rec = st.tabs(["Números", "Alocação", "Maiores posições", "A receber"])

with aba_num:
    c1, c2 = st.columns(2)
    c1.metric("Patrimônio", ui.brl(valor))
    c2.metric("Custo das posições", ui.brl(custo))
    c3, c4 = st.columns(2)
    c3.metric("Valorização", ui.brl(valorizacao), ui.pct(valorizacao / custo * 100 if custo else None))
    c4.metric("Proventos (12 meses, líquido)", ui.brl(prov_12m))
    c5, c6 = st.columns(2)
    c5.metric("Renda mensal projetada", ui.brl(resumo.renda_mensal))
    c6.metric("Rendimento líquido da carteira", ui.pct(resumo.rendimento_liquido_carteira) + " a.a.")
    ui.aviso_projecao()

    sem_preco = df[df["Valor de mercado"].isna()]["Ativo"].tolist()
    if sem_preco:
        st.warning(f"Sem cotação agora, fora dos totais: {', '.join(sem_preco)}.", icon=":material/warning:")


with aba_aloc:
    alocacao = df.groupby("Classe")["Valor de mercado"].sum().sort_values(ascending=False)
    if alocacao.sum() > 0:
        st.bar_chart(alocacao.rename("Valor (R$)"), horizontal=True, height=220)
        st.caption(" · ".join(f"{c}: {ui.pct(v_ / alocacao.sum() * 100, 1)}" for c, v_ in alocacao.items()))


with aba_pos:
    top = df.head(5)[["Ativo", "Valor de mercado", "Valorização %", "Peso %"]]
    st.dataframe(
        ui.formatar_para_exibir(top, ["Valor de mercado"], ["Valorização %", "Peso %"]),
        hide_index=True,
    )


with aba_rec:
    if not futuros:
        st.caption("Nenhum provento a receber no momento.")
    else:
        linhas = [
            {
                "Data": ui.data_br(r.data_referencia) + ("*" if r.data_estimada else ""),
                "Ativo": r.provento.ticker,
                "Líquido": ui.brl(r.valor_liquido),
            }
            for r in sorted(futuros, key=lambda r: r.data_referencia)
        ]
        st.dataframe(pd.DataFrame(linhas), hide_index=True)
        if any(r.data_estimada for r in futuros):
            st.caption("* data-ex; a fonte não informou a data de pagamento.")


ui.mostrar_avisos(v.avisos)
