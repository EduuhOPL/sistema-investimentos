import streamlit as st

from investe import ui, visual
from investe.textos import ajuda, nome
from investe.carteira import ErroOperacao, checar_nova_operacao
from investe.modelos import COMPRA, NOMES_CLASSES, Operacao
from investe.projecoes import projetar, resumir
from investe.simuladores import e_se_comprar

st.title("E se eu comprar?")
ui.selo_demo()
st.write("Veja o efeito de uma compra na sua renda, no preço médio e no peso da carteira antes de decidir.")

dados, regras, banco, dia = ui.obter_dados(), ui.regras(), ui.obter_banco(), ui.hoje()

ticker = ui.escolher_ticker("sc")
if not ticker:
    st.info("Toque num dos seus ativos acima ou digite o código de um ativo da B3.")
    st.stop()
st.session_state["ativo_ticker"] = ticker

with st.spinner("Buscando preço, proventos e sua carteira…"):
    info = ui.info_ativo(dados, regras, ticker)
    v = ui.montar_visao(dados, regras)
if not info.preco:
    st.error(" ".join(info.avisos) or f"Não encontrei cotação de {ticker}.")
    st.stop()

c1, c2 = st.columns(2)
c1.metric(info.nome, ui.brl(info.preco), ui.pct(info.variacao) if info.variacao is not None else None)
c2.metric(nome("dy"), ui.pct(info.dy_12m), f"pagou {info.pagamentos_12m}× em 12 meses", delta_color="off", help=ajuda("dy"))

# ---- A compra ----
modo = st.radio("Quanto comprar", ["Valor em reais", "Quantidade"], horizontal=True)
c1, c2 = st.columns(2)
preco = c1.number_input("Preço por cota (R$)", min_value=0.01, value=float(round(info.preco, 2)), step=0.01, format="%.2f")
if modo == "Valor em reais":
    st.session_state.setdefault("sc_valor", 1000.0)
    valor = c2.number_input("Valor (R$)", min_value=0.0, step=100.0, key="sc_valor")
    st.pills(
        "Valores rápidos", [500.0, 1000.0, 5000.0, 10000.0], format_func=ui.brl, key="sc_valor_rapido",
        on_change=lambda: st.session_state.update(sc_valor=st.session_state["sc_valor_rapido"] or st.session_state["sc_valor"]),
        label_visibility="collapsed",
    )
    quantidade = int(valor // preco)
    st.caption(f"Dá {quantidade} cotas ({ui.brl(quantidade * preco)}).")
else:
    quantidade = int(c2.number_input("Quantidade", min_value=1, value=100, step=1))
taxas = st.number_input("Taxas (R$)", min_value=0.0, value=0.0, step=0.5)

if quantidade <= 0:
    st.warning("O valor não compra nenhuma cota a esse preço.")
    st.stop()

# ---- Contexto da carteira ----
pos = v.posicoes.get(ticker)
resumo = resumir(projetar(v.abertas, v.classes, v.precos, v.proventos, regras, dia, v.cambios))
valor_ativo = (pos.quantidade * info.preco) if pos and pos.aberta else 0.0
cdi = dados.indicador("CDI_ANUAL")
cdi_aa = cdi.valor[1] if cdi.ok else 0.0

r = e_se_comprar(
    quantidade, preco, taxas, info.bruto_12m, info.liquido_12m,
    quantidade_atual=pos.quantidade if pos and pos.aberta else 0.0,
    custo_atual=pos.custo_total if pos and pos.aberta else 0.0,
    valor_carteira=resumo.valor_mercado, valor_ativo_na_carteira=valor_ativo,
    renda_anual_carteira=resumo.renda_anual, cdi_aa=cdi_aa,
)

_aba0, _aba1, _aba2 = st.tabs(['O que muda', 'Pontos de atenção', 'Registrar compra'])

with _aba0:
    visual.frase(
        f"Comprando {visual.b(ui.qtd(quantidade) + ' ' + ticker)} por {visual.b(ui.brl(r.custo_total))}, "
        f"sua renda estimada em proventos passa de {visual.b(ui.brl(r.renda_mensal_antes))} para "
        f"{visual.b(ui.brl(r.renda_mensal_depois) + ' por mês')} (mais {ui.brl(r.renda_mensal_extra)})."
        + (f" O mesmo dinheiro na renda fixa (CDI) renderia cerca de {visual.b(ui.brl(r.cdi_mensal_equivalente))} por mês."
           if cdi.ok else "")
    )
    m1, m2 = st.columns(2)
    m1.metric("Custo total", ui.brl(r.custo_total))
    m2.metric("Renda extra por mês", ui.brl(r.renda_mensal_extra), "estimada, líquida", delta_color="off")
    m3, m4 = st.columns(2)
    m3.metric("Sua renda mensal", ui.brl(r.renda_mensal_depois),
              f"era {ui.brl(r.renda_mensal_antes)}", delta_color="off")
    m4.metric("Preço médio", ui.brl(r.preco_medio_depois),
              f"era {ui.brl(r.preco_medio_antes)}" if r.preco_medio_antes else "primeira compra", delta_color="off")
    m5, m6 = st.columns(2)
    m5.metric(f"Peso de {ticker} na carteira", ui.pct(r.peso_depois, 1),
              f"era {ui.pct(r.peso_antes, 1)}" if r.peso_antes is not None else None, delta_color="off")
    m6.metric("Proventos devolvem o valor em",
              f"{ui.num(r.anos_para_se_pagar, 1)} anos" if r.anos_para_se_pagar else "—",
              "sem contar valorização", delta_color="off")

    if cdi.ok:
        diferenca = r.renda_mensal_extra - r.cdi_mensal_equivalente
        st.write(
            f"**Comparação:** o mesmo {ui.brl(r.custo_total)} no CDI ({ui.pct(cdi_aa)} a.a.) renderia cerca de "
            f"{ui.brl(r.cdi_mensal_equivalente)} por mês, já descontados 15% de IR. Em proventos, a compra gera "
            f"{ui.brl(r.renda_mensal_extra)} por mês ({'mais' if diferenca >= 0 else 'menos'} {ui.brl(abs(diferenca))}). "
            "O resultado da ação ou do FII também depende de quanto a cota valorizar ou cair, o que o CDI não tem."
        )


with _aba1:
    # ---- Pontos de atenção (fatos, não recomendação) ----
    atencao = []
    if info.pagamentos_12m == 0:
        atencao.append(f"{ticker} não pagou proventos nos últimos 12 meses; a renda extra estimada é zero.")
    if info.dy_12m and info.dy_12m > 15:
        atencao.append(
            f"Retorno em proventos de {ui.pct(info.dy_12m, 1)} é alto. Pode vir de um pagamento extraordinário ou de queda no preço; "
            "confira o histórico em Pesquisar ativo."
        )
    if r.peso_depois and r.peso_depois > 25 and resumo.valor_mercado > 0:
        atencao.append(f"{ticker} passaria a ser {ui.pct(r.peso_depois, 0)} da carteira, uma concentração alta num só ativo.")
    if info.ativo.classe == "ACAO" and info.pagamentos_12m and info.pagamentos_12m < 4:
        atencao.append("Ações costumam pagar de forma irregular; a média dos últimos 12 meses pode não se repetir.")
    if atencao:
        for a in atencao:
            st.write(f"- {a}")
    else:
        st.write("Nenhum ponto de atenção com os dados de hoje.")

    st.caption(
        "Estimativa com base nos proventos dos últimos 12 meses e na cotação de hoje (até 15 min de atraso). "
        "Não é recomendação de investimento."
    )


with _aba2:
    # ---- Registrar ----
    st.write("Se você fez a compra, registre aqui para ela entrar na sua carteira.")
    data_compra = st.date_input("Data da compra", value=dia, max_value=dia, format="DD/MM/YYYY")
    st.caption(f"{quantidade} × {ui.brl(preco)} + taxas {ui.brl(taxas)} · classe: {NOMES_CLASSES.get(info.ativo.classe)}")
    if st.button("Registrar compra", type="primary"):
        if info.moeda != "BRL":  # guarda em dólar, com o câmbio do dia, como no lançamento manual
            fx_dia = dados.cambio_em(info.moeda, data_compra)
            op = Operacao(data_compra, ticker, COMPRA, float(quantidade), preco / info.cambio, taxas / info.cambio,
                          cambio=fx_dia.valor if fx_dia.ok else info.cambio)
        else:
            op = Operacao(data_compra, ticker, COMPRA, float(quantidade), preco, taxas)
        try:
            checar_nova_operacao(banco.listar_operacoes(ui.usuario(), ticker), op)
        except ErroOperacao as e:
            st.error(str(e))
        else:
            info.ativo.nome = info.ativo.nome or info.nome
            banco.salvar_ativo(info.ativo)
            banco.adicionar_operacao(ui.usuario(), op)
            st.toast("Compra registrada na carteira.", icon=":material/check_circle:")

