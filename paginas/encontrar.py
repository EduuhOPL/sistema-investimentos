import pandas as pd
import streamlit as st

from investe import ui, visual
from investe.screener import BUSCAS, Criterios, filtrar
from investe.textos import ajuda, nome

st.title("Encontrar ativos")
ui.selo_demo()
st.write(
    "Diga o que você procura e o sistema filtra entre os ativos mais negociados da bolsa hoje. "
    "É um filtro com os números de hoje, **não uma recomendação**."
)

dados, regras, banco, dono = ui.obter_dados(), ui.regras(), ui.obter_banco(), ui.usuario()

# ---------------- 1. O que você procura ----------------
opcoes = list(BUSCAS) + ["minha"]
rotulos = {k: b.titulo for k, b in BUSCAS.items()} | {"minha": "Montar meu filtro"}
escolha = st.pills(
    "O que você procura?", opcoes, format_func=lambda k: rotulos[k], default="renda_mensal", key="enc_busca",
) or "renda_mensal"

if escolha == "minha":
    tipo = st.segmented_control(
        "Tipo de ativo", ["stock", "fund"], default="stock", key="enc_tipo",
        format_func=lambda t: "Ações" if t == "stock" else "Fundos imobiliários",
    ) or "stock"
    with st.container(border=True):
        dy = st.slider("Retorno em proventos ao ano (%)", 0.0, 30.0, (6.0, 20.0), 0.5, help=ajuda("dy"))
        pagamentos = st.slider("Pagamentos nos últimos 12 meses (mínimo)", 0, 12, 1)
        preco_max = st.number_input("Preço máximo por ação ou cota (R$, 0 = sem limite)", 0.0, 10000.0, 0.0, 5.0)
        if tipo == "stock":
            lucro = st.toggle("Só empresas com lucro", value=True)
            pl = st.slider("Preço em anos de lucro (máximo, 0 = sem limite)", 0.0, 40.0, 0.0, 1.0, help=ajuda("pl"))
            pvp = st.slider("Preço comparado ao patrimônio (máximo, 0 = sem limite)", 0.0, 5.0, 0.0, 0.1, help=ajuda("pvp"))
            roe = st.slider("Lucro sobre o patrimônio (mínimo %, 0 = sem limite)", 0.0, 40.0, 0.0, 1.0, help=ajuda("roe"))
        else:
            lucro, pl, pvp, roe = False, 0, 0, 0
    criterios = Criterios(
        dy_min=dy[0] or None, dy_max=dy[1] if dy[1] < 30 else None, pagamentos_min=pagamentos or None,
        preco_max=preco_max or None, lucro_positivo=lucro, pl_max=pl or None, pvp_max=pvp or None, roe_min=roe or None,
    )
    titulo = "Meu filtro"
else:
    busca = BUSCAS[escolha]
    tipo, criterios, titulo = busca.tipo, busca.criterios, busca.titulo
    st.caption(busca.descricao)

with st.expander("Quais regras estão sendo usadas?", icon=":material/rule:"):
    for frase in criterios.descrever() or ["nenhuma: mostra todos"]:
        st.write(f"- {frase}")

quantos = st.segmented_control("Procurar entre os", [50, 100], default=50, key="enc_quantos",
                               format_func=lambda n: f"{n} mais negociados") or 50

# ---------------- 2. Buscar ----------------
chave_cache = f"{tipo}:{quantos}"
if st.button("Procurar", type="primary", icon=":material/search:", width="stretch"):
    barra = st.progress(0.0, text="Buscando preços e proventos…")
    try:
        tabela = ui.dados_para_filtro(
            dados, regras, tipo, quantos,
            lambda i, n: barra.progress(i / n, text=f"Analisando {i} de {n} ativos…"),
        )
    except RuntimeError as e:
        barra.empty()
        st.error(str(e))
        st.stop()
    barra.empty()
    st.session_state["enc_dados"] = (chave_cache, tabela, ui.hoje())

guardado = st.session_state.get("enc_dados")
if not guardado or guardado[0] != chave_cache:
    st.info("Toque em **Procurar**. Na primeira vez leva cerca de um minuto; depois fica mais rápido.", icon=":material/hourglass_top:")
    st.stop()

_, tabela, quando = guardado
resultado = filtrar(tabela, criterios)

# ---------------- 3. Resultado ----------------
visual.frase(
    f"{visual.b(str(len(resultado)))} de {len(tabela)} ativos atendem a <b>{titulo.lower()}</b> "
    f"(dados de {ui.data_br(quando)})."
)
if resultado.empty:
    st.info("Nenhum ativo passou nas regras. Tente afrouxar algum número em **Montar meu filtro**.")
    st.stop()

aba_cartoes, aba_grafico, aba_tabela = st.tabs(["Resultado", "Gráfico", "Tabela completa"])
acompanho = banco.pref_ler(dono, "acompanho", []) or []

with aba_cartoes:
    for i, linha in resultado.head(12).iterrows():
        with st.container(border=True):
            topo, preco_col = st.columns([3, 2])
            topo.markdown(f"**{linha['ticker']}**  \n{str(linha['nome'])[:40]}")
            var = linha["variacao"]
            preco_col.metric("Preço", ui.brl(linha["preco"]), ui.pct(var) if pd.notna(var) else None)
            chips = [f"{nome('dy')}: **{ui.pct(linha['dy'], 1)}**", f"Pagou {int(linha['pagamentos'])}× em 12 meses"]
            if pd.notna(linha.get("pvp")):
                chips.append(f"{nome('pvp')}: {ui.num(linha['pvp'])}")
            if pd.notna(linha.get("pl")):
                chips.append(f"{nome('pl')}: {ui.num(linha['pl'], 1)}")
            st.caption(" · ".join(chips))
            if pd.notna(linha["dy"]) and linha["preco"]:
                por_mil = 1000 * linha["dy"] / 100 / 12
                st.caption(f"Com R$ 1.000, os proventos dos últimos 12 meses dariam cerca de {ui.brl(por_mil)} por mês.")
            b1, b2, b3 = st.columns(3)
            if b1.button("Simular compra", key=f"enc_sim_{i}", width="stretch"):
                ui.ir_para("paginas/sim_comprar.py", linha["ticker"])
            if b2.button("Detalhes", key=f"enc_det_{i}", width="stretch"):
                ui.ir_para("paginas/ativo.py", linha["ticker"])
            ja = linha["ticker"] in acompanho
            if b3.button("Acompanhando" if ja else "Acompanhar", key=f"enc_acp_{i}", width="stretch", disabled=ja,
                         icon=":material/check:" if ja else ":material/bookmark_add:"):
                banco.pref_gravar(dono, "acompanho", acompanho + [linha["ticker"]])
                st.toast(f"{linha['ticker']} adicionado aos que você acompanha.")
                st.rerun()
    if len(resultado) > 12:
        st.caption(f"Mostrando 12 de {len(resultado)}. Veja todos na aba Tabela completa.")

with aba_grafico:
    st.markdown(f"**{nome('dy')} nos últimos 12 meses**")
    visual.barras_horizontais(resultado.head(15).set_index("ticker")["dy"], formato=lambda x: ui.pct(x, 1))
    st.caption("Retornos muito altos podem vir de um pagamento extraordinário ou de queda no preço. Confira o histórico em Detalhes.")

with aba_tabela:
    exibir = resultado.rename(columns={
        "ticker": "Ativo", "nome": "Nome", "preco": "Preço", "variacao": "Hoje", "dy": nome("dy"),
        "pagamentos": "Pagamentos (12m)", "pl": nome("pl"), "pvp": nome("pvp"), "roe": nome("roe"), "setor": "Setor",
    })
    colunas = ["Ativo", "Nome", "Preço", "Hoje", nome("dy"), "Pagamentos (12m)"]
    if tipo == "stock":
        colunas += [nome("pl"), nome("pvp"), nome("roe")]
    st.dataframe(
        ui.formatar_para_exibir(exibir[colunas], ["Preço"], ["Hoje", nome("dy")] + ([nome("roe")] if tipo == "stock" else [])),
        hide_index=True,
    )

st.caption(
    "Proventos e indicadores: Yahoo Finance (não oficial). Lista dos mais negociados: brapi. "
    "Desempenho passado não garante resultado futuro. Não é recomendação de investimento."
)
