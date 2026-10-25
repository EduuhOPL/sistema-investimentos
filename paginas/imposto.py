from datetime import date

import pandas as pd
import streamlit as st

from investe import ui, visual
from investe.carteira import ErroOperacao
from investe.ir import COMUM, NOMES_CATEGORIA, apurar, resumo_anual
from investe.modelos import NOMES_CLASSES
from investe.textos import ajuda

st.title("Imposto de renda")
ui.selo_demo()

dados, regras, dia = ui.obter_dados(), ui.regras(), ui.hoje()
with st.spinner("Calculando…"):
    v = ui.montar_visao(dados, regras)
if v.erro:
    st.error(v.erro)
    st.stop()

ra, rd = regras["acoes"], regras["darf"]
limite = ra["isencao_vendas_mensais"]
try:
    meses = apurar(v.operacoes, v.classes, regras)
except ErroOperacao as e:
    st.error(f"Não deu para calcular: {e}")
    st.stop()
mes_atual = dia.strftime("%Y-%m")
atual = next((m for m in meses if m.mes == mes_atual), None)
pendentes = [m for m in meses if m.darf > 0 and m.vencimento >= dia]
atrasados = [m for m in meses if m.darf > 0 and m.vencimento < dia and m.mes >= f"{dia.year - 1}"]

# ---------------- Situação agora ----------------
if not meses:
    visual.cartao(
        "Situação", "Nada a pagar",
        "Imposto sobre a bolsa só aparece quando você <b>vende</b> com lucro. Proventos têm regras próprias, "
        "já descontadas automaticamente.", "positivo",
    )
elif pendentes:
    m = pendentes[0]
    visual.cartao(
        "Você tem imposto a pagar", ui.brl(m.darf),
        f"Pague até <b>{ui.data_br(m.vencimento)}</b> com a guia DARF código <b>{rd['codigo']}</b>, "
        f"referente às vendas de {ui.mes_extenso(m.mes)}. Veja na aba <b>Guia de pagamento</b> como emitir.", "alerta",
    )
else:
    visual.cartao("Situação", "Nada pendente", "Nenhuma guia de imposto em aberto.", "positivo")
for m in atrasados:
    st.warning(
        f"A guia de {ui.mes_extenso(m.mes)} ({ui.brl(m.darf)}) venceu em {ui.data_br(m.vencimento)}. "
        "Ainda dá para pagar, com multa e juros: o próprio site da Receita calcula ao emitir a guia.",
        icon=":material/schedule:",
    )

# Quanto ainda dá para vender de ações sem imposto
vendido = atual.vendas_acoes if atual else 0.0
restante = max(limite - vendido, 0.0)
st.markdown(f"**Vendas de ações em {ui.mes_extenso(mes_atual)}**")
st.progress(min(vendido / limite, 1.0), text=f"{ui.brl(vendido)} de {ui.brl(limite)}")
if restante > 0:
    st.caption(
        f"Você ainda pode vender até {ui.brl(restante)} em ações neste mês sem pagar imposto sobre o lucro. "
        "Vale só para ações; fundos imobiliários, fundos de índice e BDRs pagam imposto sobre qualquer lucro."
    )
else:
    st.caption("Você passou de R$ 20 mil em vendas de ações neste mês: o lucro dessas vendas paga 15%.")

aba_mes, aba_guia, aba_decl, aba_como = st.tabs(["Mês a mês", "Guia de pagamento", "Declaração anual", "Como funciona"])

# ---------------- Mês a mês ----------------
with aba_mes:
    if not meses:
        st.info("Quando você registrar uma venda, o cálculo aparece aqui.")
    else:
        grafico = pd.DataFrame(
            {"Mês": [ui.mes_extenso(m.mes, curto=True) for m in meses], "Resultado": [m.resultado_total for m in meses]}
        ).set_index("Mês")["Resultado"]
        st.markdown("**Lucro ou prejuízo nas vendas, por mês**")
        visual.barras_horizontais(grafico.iloc[::-1], formato=ui.brl)
        for m in reversed(meses):
            if m.darf > 0:
                status, tom = f"Pagar {ui.brl(m.darf)}", "alerta"
            elif m.imposto > 0 and m.acumulado_proximo > 0:
                status, tom = f"{ui.brl(m.acumulado_proximo)} acumulado (abaixo de {ui.brl(rd['minimo'])})", "info"
            elif m.resultado_total < 0:
                status, tom = "Prejuízo guardado para abater", "negativo"
            else:
                status, tom = "Sem imposto", "positivo"
            with st.expander(f"{ui.mes_extenso(m.mes).capitalize()} · {status}"):
                c1, c2 = st.columns(2)
                c1.metric("Total vendido", ui.brl(m.total_vendido))
                c2.metric("Lucro ou prejuízo", ui.brl(m.resultado_total))
                linhas_txt = []
                if m.vendas_acoes:
                    linhas_txt.append(
                        f"Vendas de ações: {ui.brl(m.vendas_acoes)} — "
                        + ("até R$ 20 mil, então o lucro com ações é **isento**." if m.isento else "acima de R$ 20 mil, então o lucro paga 15%.")
                    )
                if m.abatido_comum or m.abatido_mesmo_dia or m.abatido_fii:
                    linhas_txt.append(f"Perdas antigas abatidas: {ui.brl(m.abatido_comum + m.abatido_mesmo_dia + m.abatido_fii)}.")
                if m.imposto:
                    linhas_txt.append(f"Imposto do mês: {ui.brl(m.imposto)}.")
                if m.irrf_usado:
                    linhas_txt.append(f"Já descontado pela corretora (estimado): {ui.brl(m.irrf_usado)}.")
                if m.acumulado_anterior:
                    linhas_txt.append(f"Somado ao que ficou de meses anteriores: {ui.brl(m.acumulado_anterior)}.")
                sobra = m.perda_comum_final + m.perda_mesmo_dia_final + m.perda_fii_final
                if sobra:
                    linhas_txt.append(f"Perdas que ainda podem ser abatidas no futuro: {ui.brl(sobra)}.")
                for t in linhas_txt:
                    st.write(f"- {t}")
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "Dia": ui.data_br(x.data), "Ativo": x.ticker,
                                "Tipo": "No mesmo dia da compra" if x.modalidade != COMUM else NOMES_CATEGORIA[x.categoria],
                                "Quantidade": ui.qtd(x.quantidade), "Vendido por": ui.brl(x.valor_venda),
                                "Custou": ui.brl(x.custo), "Resultado": ui.brl(x.resultado),
                            }
                            for x in m.vendas
                        ]
                    ),
                    hide_index=True,
                )

# ---------------- Guia de pagamento ----------------
with aba_guia:
    guias = [m for m in meses if m.darf > 0]
    if not guias:
        st.info("Nenhuma guia de imposto até agora.")
    else:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Vendas de": ui.mes_extenso(m.mes), "Valor": ui.brl(m.darf), "Vence em": ui.data_br(m.vencimento),
                        "Situação": "Em aberto" if m.vencimento >= dia else "Vencida",
                    }
                    for m in reversed(guias)
                ]
            ),
            hide_index=True,
        )
    st.markdown("**Como pagar a guia (DARF)**")
    visual.passos([
        "Acesse o <b>Sicalc Web</b>, no site da Receita Federal (busque por \"Sicalc DARF\").",
        f"Escolha pessoa física, informe seu CPF e use o código de receita <b>{rd['codigo']}</b>.",
        "No período de apuração, coloque o último dia do mês das vendas (ex.: 31/03/2026).",
        "Informe o valor, gere a guia e pague pelo app do banco (boleto ou Pix, se disponível).",
    ])
    st.caption(
        "O vencimento é o último dia útil do mês seguinte às vendas; confira feriados. "
        f"Guias abaixo de {ui.brl(rd['minimo'])} não são pagas: o valor passa para o mês seguinte. "
        "O imposto descontado pela corretora é uma estimativa; o valor exato está na nota de corretagem."
    )

# ---------------- Declaração anual ----------------
with aba_decl:
    anos = sorted({o.data.year for o in v.operacoes} | {dia.year - 1}, reverse=True)
    ano = st.selectbox("Ano da declaração (ano em que as coisas aconteceram)", anos, index=anos.index(dia.year - 1) if dia.year - 1 in anos else 0)
    r = resumo_anual(ano, v.operacoes, v.classes, v.recebidos, regras)
    st.caption(f"Use na declaração entregue em {ano + 1}. Confira os valores com os informes da corretora.")

    st.markdown("**1. Bens e direitos** — o que você tinha no fim do ano, pelo valor que pagou (não pelo preço de mercado)")
    if r.bens:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Ativo": b.ticker, "Tipo": NOMES_CLASSES.get(b.classe, b.classe),
                        f"Em 31/12/{ano - 1}": f"{ui.qtd(b.quantidade_anterior)} · {ui.brl(b.custo_anterior)}",
                        f"Em 31/12/{ano}": f"{ui.qtd(b.quantidade)} · {ui.brl(b.custo)}",
                    }
                    for b in r.bens
                ]
            ),
            hide_index=True,
        )
        st.caption("Formato: quantidade · valor pago. Na descrição, informe a quantidade, o nome, o código e a corretora.")
    else:
        st.caption("Nenhum ativo no período.")

    def tabela_valores(titulo, valores: dict, nota: str):
        st.markdown(titulo)
        if valores:
            st.dataframe(pd.DataFrame([{"Ativo": t, "Valor": ui.brl(x)} for t, x in sorted(valores.items())]), hide_index=True)
            st.caption(f"Total: {ui.brl(sum(valores.values()))}. {nota}")
        else:
            st.caption("Nada no ano.")

    tabela_valores("**2. Dividendos** — rendimentos isentos", r.dividendos, "Informe por empresa pagadora.")
    tabela_valores("**3. Rendimentos de fundos imobiliários** — rendimentos isentos", r.rendimentos_fii, "")
    tabela_valores("**4. Juros sobre capital próprio** — tributação exclusiva (valor já com o desconto de 15%)",
                   r.jcp_liquido, "Alguns informes pedem o valor bruto: confira no informe da corretora.")
    st.markdown("**5. Lucro com venda de ações até R$ 20 mil no mês** — rendimento isento")
    st.caption(ui.brl(r.lucro_isento_acoes))
    st.markdown("**6. Renda variável** — meses com vendas e imposto pago")
    if r.meses:
        st.dataframe(
            pd.DataFrame(
                [{"Mês": ui.mes_extenso(m.mes), "Resultado": ui.brl(m.resultado_total), "Imposto do mês": ui.brl(m.imposto),
                  "Guia paga": ui.brl(m.darf)} for m in r.meses]
            ),
            hide_index=True,
        )
    else:
        st.caption("Nenhuma venda no ano.")

    if r.exterior:
        e = r.exterior
        st.markdown("**7. Investimentos direto lá fora** — 15% ao ano, na própria declaração (sem guia mensal)")
        c1, c2 = st.columns(2)
        c1.metric("Lucro em vendas", ui.brl(e.lucro_vendas))
        c2.metric("Proventos (antes do imposto de lá)", ui.brl(e.proventos_brutos))
        c3, c4 = st.columns(2)
        c3.metric("Já retido lá fora", ui.brl(e.retido_fora))
        c4.metric("Imposto estimado no Brasil", ui.brl(e.imposto_estimado))
        st.caption(
            "Estimativa: 15% sobre lucro + proventos, descontando o que já foi retido lá fora. "
            "Os proventos usam o câmbio de hoje (a regra pede o do dia de cada pagamento). Confira com um contador."
        )

# ---------------- Como funciona ----------------
with aba_como:
    st.markdown("**O imposto na bolsa, em poucas palavras**")
    st.write(f"- **Ações:** se você vender até {ui.brl(limite)} no mês, o lucro não paga imposto. Acima disso, paga 15% do lucro.")
    st.write("- **Fundos imobiliários:** o lucro na venda paga 20%, sem isenção. Os rendimentos mensais, em geral, não pagam.")
    st.write("- **Fundos de índice e ações de fora (BDR):** pagam 15% do lucro, sem isenção.")
    st.markdown("- **Comprar e vender no mesmo dia:** paga 20% do lucro, sem isenção.", help=ajuda("day_trade"))
    st.markdown("- **Prejuízo:** fica guardado e diminui o imposto quando você lucrar depois.", help=ajuda("prejuizo_compensar"))
    st.write("- **Dividendos:** até R$ 50 mil por mês da mesma empresa não pagam imposto. Juros sobre capital próprio já vêm com 15% descontados.")
    st.write("- **Ações e fundos dos EUA comprados direto lá fora:** lucros e proventos pagam 15%, acertados uma vez por ano "
             "na declaração. Não entram na guia mensal nem na isenção de R$ 20 mil.")
    st.caption(
        "Cálculo automático com base nas operações que você lançou. Não substitui um contador. "
        "As regras ficam no arquivo de configuração e podem ser atualizadas quando a lei mudar."
    )
