from datetime import timedelta

import pandas as pd
import streamlit as st

from investe import ui
from investe.textos import ajuda, nome
from investe.dados.agregador import horario_local
from investe.modelos import ACAO_EXT, ETF_EXT, e_da_b3, novo_ativo, CLASSES, NOMES_CLASSES, NOMES_OPERACAO, NOMES_PROVENTO, Ativo, sugerir_classe
from investe.projecoes import por_cota_12m

st.title("Pesquisar ativo")
ui.selo_demo()

dados, regras, dia = ui.obter_dados(), ui.regras(), ui.hoje()
banco = dados.banco

ticker = ui.escolher_ticker("pa", "Código")
if not ticker:
    st.info("Toque num dos seus ativos ou digite um código: da B3 (PETR4) ou dos EUA (AAPL, VOO).")
    st.stop()
salvo = banco.obter_ativo(ticker)
classe = salvo.classe if salvo else sugerir_classe(ticker)
if not salvo and ticker.endswith("11"):
    classe = st.segmented_control(
        "Tipo do ativo", CLASSES, default=classe, format_func=NOMES_CLASSES.get, key=f"ativo_classe_{ticker}",
        help="Códigos terminados em 11 podem ser FII, ETF ou unit.",
    ) or classe
if not salvo and not e_da_b3(ticker):
    classe = st.segmented_control(
        "Tipo do ativo", [ACAO_EXT, ETF_EXT], default=ACAO_EXT, format_func=NOMES_CLASSES.get, key=f"ativo_classe_{ticker}",
    ) or classe
ativo = salvo or novo_ativo(ticker, classe)

# ---- Cotação ----
cot = dados.cotacao(ativo)
if cot.ok:
    c = cot.valor
    st.subheader(c.nome or ticker)
    st.metric(ticker, ui.dinheiro(c.preco, c.moeda), ui.pct(c.variacao_dia) if c.variacao_dia is not None else None)
    if c.moeda != "BRL":
        fx = dados.cambio(c.moeda)
        if fx.ok:
            st.caption(f"≈ {ui.brl(c.preco * fx.valor)} com {ui.SIMBOLOS.get(c.moeda, c.moeda)} 1 = {ui.brl(fx.valor)}")
    st.caption(f"Fonte: {c.fonte} · preço de {horario_local(c.horario)} (pode ter até 15 min de atraso)")
    if cot.aviso:
        st.warning(cot.aviso)
else:
    st.error(cot.aviso or f"Não encontrei {ticker}.")
    st.stop()

_aba0, _aba1, _aba2 = st.tabs(['Preço', 'Proventos', 'Indicadores'])

with _aba0:
    # ---- Histórico ----
    periodos = {"1 mês": 31, "6 meses": 183, "1 ano": 366, "5 anos": 5 * 366}
    escolha = st.segmented_control("Período", list(periodos), default="1 ano", key="ativo_periodo") or "1 ano"
    ajustado = st.toggle("Preço ajustado por proventos e desdobramentos", value=False)
    hist = dados.historico(ticker, ativo.bolsa, dia - timedelta(days=periodos[escolha]))
    if hist.ok and not hist.valor.empty:
        coluna = "fechamento_ajustado" if ajustado else "fechamento"
        serie = hist.valor.set_index("data")[coluna].rename(f"Preço ({ui.SIMBOLOS.get(cot.valor.moeda, cot.valor.moeda)})")
        serie.index = pd.to_datetime(serie.index)
        st.line_chart(serie, height=280)
        st.caption(f"Fonte: {hist.fonte or '—'}")
        if hist.aviso:
            st.warning(hist.aviso)
    else:
        st.warning(hist.aviso or "Histórico indisponível.")


with _aba1:
    # ---- Proventos ----
    sinc = dados.sincronizar_proventos(ativo, dia - timedelta(days=5 * 366))
    if sinc.aviso:
        st.warning(sinc.aviso)
    lista = banco.listar_proventos(ui.usuario(), ticker)
    bruto, liquido, n = por_cota_12m(lista, ticker, dia, regras)
    k1, k2 = st.columns(2)
    k1.metric("Proventos por cota (12m)", ui.dinheiro(bruto, cot.valor.moeda), help=f"{n} pagamento(s) nos últimos 12 meses")
    k2.metric(nome("dy"), ui.pct(bruto / cot.valor.preco * 100 if cot.valor.preco else None), help=ajuda("dy"))
    if lista:
        por_ano = pd.Series(
            {ano: sum(p.valor_por_cota for p in lista if (p.data_ex or p.data_com).year == ano)
             for ano in sorted({(p.data_ex or p.data_com).year for p in lista})}
        )
        por_ano.index = por_ano.index.astype(str)
        st.bar_chart(por_ano.rename("R$ por cota"), height=220)
        st.dataframe(
            pd.DataFrame(
                [
                    {"Último dia p/ ter direito": ui.data_br(p.data_com), "Data-ex": ui.data_br(p.data_ex), "Tipo": NOMES_PROVENTO[p.tipo],
                     "Por cota": ui.num(p.valor_por_cota, 4), "Fonte": p.fonte}
                    for p in sorted(lista, key=lambda p: p.data_com, reverse=True)[:24]
                ]
            ),
            hide_index=True,
        )
    else:
        st.caption("Nenhum provento registrado nos últimos 5 anos.")


with _aba2:
    # ---- Fundamentos ----
    fund = dados.fundamentos(ativo)
    if fund.ok:
        f = fund.valor
        itens = [
            ("pl", ui.num(f.get("pl"), 1)), ("pvp", ui.num(f.get("pvp"))), ("roe", ui.pct(f.get("roe"))),
            ("payout", ui.pct(f.get("payout"))),
        ]
        cols = st.columns(2)
        for i, (chave, valor) in enumerate(itens):
            cols[i % 2].metric(nome(chave), valor, help=ajuda(chave))
        st.caption(f"Setor: {f.get('setor') or '—'}. Margem de lucro: {ui.pct(f.get('margem_liquida'))}. Fonte: {fund.fonte}. "
                   "Para fundos imobiliários, o Yahoo costuma não ter esses números.")
    else:
        st.caption(fund.aviso or "Indicadores indisponíveis.")

    # ---- Eventos ----
    eventos = dados.eventos(ativo)
    if eventos.ok and eventos.valor:
        st.subheader("Desdobramentos e grupamentos")
        minhas_ops = banco.listar_operacoes(ui.usuario(), ticker)
        lancados = {(o.data.isoformat(), o.tipo) for o in minhas_ops}
        tem_posicao = bool(minhas_ops)
        for e in sorted(eventos.valor, key=lambda e: e["data"], reverse=True):
            txt = f"{ui.data_br(pd.Timestamp(e['data']).date())}: {NOMES_OPERACAO[e['tipo']]}, fator {ui.num(e['fator'], 2)}"
            if tem_posicao and (e["data"], e["tipo"]) not in lancados:
                txt += " — não lançado na sua carteira"
            st.write(f"- {txt}")
        if tem_posicao:
            st.caption("Se você tinha o ativo na data, lance o evento em Carteira → Lançar operação.")

