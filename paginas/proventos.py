from datetime import date, timedelta

import pandas as pd
import streamlit as st

from investe import ui
from investe.textos import ajuda, nome
from investe.impostos import verificar_limite_dividendos
from investe.modelos import FONTE_MANUAL, NOMES_PROVENTO, TIPOS_PROVENTO, Provento
from investe.proventos import por_mes, total_liquido

st.title("Proventos")
ui.selo_demo()

dados, regras, dia = ui.obter_dados(), ui.regras(), ui.hoje()
banco = dados.banco

if st.button("Buscar proventos novos agora", icon=":material/refresh:"):
    with st.spinner("Consultando proventos…"):
        ui.montar_visao(dados, regras, forcar=True)
    st.toast("Proventos atualizados.", icon=":material/check_circle:")

with st.spinner("Carregando…"):
    v = ui.montar_visao(dados, regras)
if v.erro:
    st.error(v.erro)
if not v.operacoes:
    st.info("Lance operações na Carteira para ver seus proventos.")
    st.stop()

pagos, futuros = v.pagos_e_futuros(dia)

_aba0, _aba1, _aba2 = st.tabs(['Resumo', 'Histórico', 'Cadastrar e corrigir'])

with _aba0:
    c1, c2 = st.columns(2)
    c1.metric("Últimos 12 meses (líquido)", ui.brl(total_liquido(pagos, desde=dia - timedelta(days=365))))
    c2.metric(f"Em {dia.year} (líquido)", ui.brl(total_liquido(pagos, desde=date(dia.year, 1, 1))))
    c3, c4 = st.columns(2)
    c3.metric("Total já recebido", ui.brl(total_liquido(pagos)))
    c4.metric("A receber", ui.brl(total_liquido(futuros)))

    # ---- Gráfico por mês ----
    inicio_grafico = (dia.replace(day=1) - timedelta(days=700)).replace(day=1)
    meses = pd.period_range(inicio_grafico, dia.replace(day=1) + timedelta(days=62), freq="M").strftime("%Y-%m")
    pagos_mes, futuros_mes = por_mes(pagos), por_mes(futuros)
    grafico = pd.DataFrame(
        {"Recebido": [pagos_mes.get(m, 0.0) for m in meses], "A receber": [futuros_mes.get(m, 0.0) for m in meses]},
        index=[f"{m[5:]}/{m[2:4]}" for m in meses],
    )
    grafico = grafico.loc[(grafico.sum(axis=1) > 0).idxmax():] if grafico.values.sum() > 0 else grafico
    st.bar_chart(grafico, y_label="R$ líquido", sort=False, height=280)

    # ---- Limite de dividendos (Lei 15.270/2025) ----
    alertas = verificar_limite_dividendos(v.recebidos, v.classes, regras)
    for a in alertas:
        mes = f"{a.mes[5:]}/{a.mes[:4]}"
        if a.excedeu:
            st.warning(
                f"{a.empresa}: {ui.brl(a.total)} em dividendos em {mes}, acima do limite de {ui.brl(a.limite)} por empresa. "
                f"Retenção estimada de {ui.brl(a.imposto_estimado)} (10% na fonte).",
                icon=":material/gavel:",
            )
        else:
            st.info(f"{a.empresa}: {ui.brl(a.total)} em {mes}, {ui.pct(a.percentual_do_limite, 0)} do limite mensal isento.")


with _aba1:
    # ---- Tabela ----
    linhas = [
        {
            "Data": ui.data_br(r.data_referencia) + ("*" if r.data_estimada else ""),
            "Situação": "A receber" if r.data_referencia > dia else "Recebido",
            "Ativo": r.provento.ticker,
            "Tipo": NOMES_PROVENTO[r.provento.tipo],
            "Quantidade": ui.qtd(r.quantidade),
            "Por cota": ui.num(r.provento.valor_por_cota, 4),
            "Bruto": ui.brl(r.valor_bruto),
            "IR retido": ui.brl(r.imposto_retido) if r.imposto_retido else "—",
            "Líquido": ui.brl(r.valor_liquido),
            "Fonte": r.provento.fonte,
        }
        for r in v.recebidos
    ]
    if linhas:
        st.dataframe(pd.DataFrame(linhas), hide_index=True)
        st.caption(
            "* data-ex: o Yahoo Finance não informa a data de pagamento nem separa dividendo de JCP. "
            "Corrija abaixo quando precisar — sua correção é mantida nas próximas atualizações."
        )
    else:
        st.info("Nenhum provento encontrado para as datas em que você tinha os ativos.")


with _aba2:
    # ---- Cadastro manual ----
    with st.expander("Cadastrar provento manualmente", icon=":material/add:"):
        st.caption("Use o extrato da corretora. Um provento manual substitui o automático do mesmo ativo em datas próximas.")
        tickers = sorted(v.ativos)
        c1, c2 = st.columns(2)
        m_ticker = c1.selectbox("Ativo", tickers, key="pm_ticker")
        m_tipo = c2.selectbox("Tipo", TIPOS_PROVENTO, format_func=NOMES_PROVENTO.get, key="pm_tipo")
        c3, c4 = st.columns(2)
        m_com = c3.date_input("Último dia para ter direito (data-com)", value=dia, format="DD/MM/YYYY", key="pm_com", help=ajuda("data_com"))
        m_pag = c4.date_input("Data de pagamento", value=None, format="DD/MM/YYYY", key="pm_pag")
        m_valor = st.number_input("Valor por cota (R$, bruto)", min_value=0.0, step=0.0001, format="%.6f", key="pm_valor")
        if st.button("Salvar provento", type="primary"):
            if not m_ticker or m_valor <= 0:
                st.error("Escolha o ativo e informe um valor maior que zero.")
            else:
                banco.salvar_provento(Provento(m_ticker, m_tipo, m_com, m_valor, FONTE_MANUAL, data_pagamento=m_pag), ui.usuario())
                st.toast("Provento salvo.", icon=":material/check_circle:")
                st.rerun()

    # ---- Correções ----
    with st.expander("Corrigir tipo, data de pagamento ou excluir", icon=":material/edit:"):
        registros = [p for p in banco.listar_proventos(ui.usuario()) if p.ticker in v.ativos]
        if not registros:
            st.caption("Nada para corrigir.")
        else:
            base = pd.DataFrame(
                [
                    {
                        "id": p.id, "Ativo": p.ticker, "Data-com": p.data_com, "Tipo": p.tipo,
                        "Pagamento": p.data_pagamento, "Por cota": p.valor_por_cota, "Fonte": p.fonte, "Excluir": False,
                    }
                    for p in sorted(registros, key=lambda p: p.data_com, reverse=True)
                ]
            )
            editado = st.data_editor(
                base,
                hide_index=True,
                disabled=["id", "Ativo", "Data-com", "Por cota", "Fonte"],
                column_config={
                    "id": None,
                    "Tipo": st.column_config.SelectboxColumn(options=TIPOS_PROVENTO, required=True),
                    "Pagamento": st.column_config.DateColumn(format="DD/MM/YYYY"),
                    "Data-com": st.column_config.DateColumn(format="DD/MM/YYYY"),
                    "Por cota": st.column_config.NumberColumn(format="%.4f"),
                    "Excluir": st.column_config.CheckboxColumn(),
                },
                key="editor_proventos",
            )
            if st.button("Salvar correções"):
                mudou = 0
                for antes, depois in zip(base.itertuples(index=False), editado.itertuples(index=False)):
                    if depois.Excluir:
                        banco.excluir_provento(ui.usuario(), int(depois.id))
                        mudou += 1
                    elif depois.Tipo != antes.Tipo or depois.Pagamento != antes.Pagamento:
                        pag = pd.Timestamp(depois.Pagamento).date() if pd.notna(depois.Pagamento) else None
                        banco.atualizar_provento(ui.usuario(), int(depois.id), depois.Tipo, pag)
                        mudou += 1
                st.toast(f"{mudou} alteração(ões) salva(s).", icon=":material/check_circle:")
                st.rerun()


ui.mostrar_avisos(v.avisos)
