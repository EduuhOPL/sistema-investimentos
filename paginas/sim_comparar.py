from datetime import timedelta

import pandas as pd
import streamlit as st

from investe import ui
from investe.textos import ajuda, nome
from investe.simuladores import base_100, com_valor_investido

st.title("Comparar ativos")
ui.selo_demo()
st.write("Até 4 ativos lado a lado: preço, proventos, indicadores e quanto cada um rende com o mesmo valor.")

dados, regras, banco, dia = ui.obter_dados(), ui.regras(), ui.obter_banco(), ui.hoje()
padrao = ", ".join(banco.pref_ler(ui.usuario(), "acompanho", ["TAEE11", "BBAS3", "MXRF11"])[:3])
texto = st.text_input("Códigos (separe por vírgula)", value=st.session_state.get("comparar_codigos", padrao))
st.session_state["comparar_codigos"] = texto
tickers = ui.codigos(texto)[:4]
if len(tickers) < 2:
    st.info("Digite pelo menos 2 códigos.")
    st.stop()
valor = st.number_input("Comparar com quanto investido (R$)", min_value=100.0, value=10000.0, step=1000.0)
periodos = {"1 ano": 366, "3 anos": 3 * 366, "5 anos": 5 * 366}
periodo = st.segmented_control("Período do gráfico", list(periodos), default="1 ano", key="comp_periodo") or "1 ano"

with st.spinner("Buscando dados…"):
    infos = ui.infos_ativos(dados, regras, tickers)
    inicio = dia - timedelta(days=periodos[periodo])
    historicos = {t: dados.historico(t, infos[t].ativo.bolsa, inicio) for t in tickers}
    fundamentos = {t: dados.fundamentos(infos[t].ativo) for t in tickers}

_aba0, _aba1 = st.tabs(['Tabela', 'Gráfico'])

with _aba0:
    linhas, avisos = [], []
    for t in tickers:
        i = infos[t]
        avisos += [f"{t}: {a}" for a in i.avisos]
        h = historicos[t]
        retorno = None
        if h.ok and len(h.valor) > 1:
            retorno = (h.valor["fechamento"].iloc[-1] / h.valor["fechamento"].iloc[0] - 1) * 100
        f = fundamentos[t].valor if fundamentos[t].ok else {}
        cotas, renda = com_valor_investido(valor, i.preco, i.liquido_12m)
        linhas.append(
            {
                "Ativo": t, "Preço": i.preco, "Hoje": i.variacao, nome("dy"): i.dy_12m,
                "Pagamentos em 12 meses": i.pagamentos_12m, nome("pl"): ui.num(f.get("pl"), 1), nome("pvp"): ui.num(f.get("pvp")),
                f"Preço em {periodo}": retorno, "Cotas": cotas, "Renda/mês": renda,
            }
        )
    tabela = pd.DataFrame(linhas).set_index("Ativo").T
    exibir = tabela.copy().astype(object)
    for linha in ["Preço", "Renda/mês"]:
        exibir.loc[linha] = [ui.brl(x) for x in tabela.loc[linha]]
    for linha in ["Hoje", nome("dy"), f"Preço em {periodo}"]:
        exibir.loc[linha] = [ui.pct(x) for x in tabela.loc[linha]]
    exibir.loc["Cotas"] = [ui.qtd(x) for x in tabela.loc["Cotas"]]
    exibir = exibir.rename(index={"Cotas": f"Cotas com {ui.brl(valor)}", "Renda/mês": f"Renda/mês com {ui.brl(valor)}"})
    st.dataframe(exibir)
    st.caption(
        f"{nome('dy')}: proventos dos últimos 12 meses ÷ preço de hoje. Renda/mês: proventos líquidos dos últimos 12 meses ÷ 12. "
        "Números das empresas: Yahoo Finance (costumam faltar para fundos imobiliários)."
    )


with _aba1:
    st.caption(f"Preço nos últimos {periodo}, com início = 100.")
    series = {}
    for t, h in historicos.items():
        if h.ok and not h.valor.empty:
            s = h.valor.set_index("data")["fechamento_ajustado"].fillna(h.valor.set_index("data")["fechamento"])
            s.index = pd.to_datetime(s.index)
            series[t] = base_100(s)
    if series:
        st.line_chart(pd.DataFrame(series), height=300)
        st.caption("Preço ajustado por proventos e desdobramentos, para comparar o retorno total.")
    else:
        st.caption("Histórico indisponível agora.")


ui.mostrar_avisos(avisos)
st.caption("Desempenho passado não garante resultado futuro. Não é recomendação de investimento.")
