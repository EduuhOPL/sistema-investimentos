from datetime import timedelta

import pandas as pd
import streamlit as st

from investe import ui
from investe.carteira import ErroOperacao, checar_exclusao, checar_nova_operacao
from investe.comparacao import comparar, fluxos_de_caixa, indice_diario, indice_mensal, indice_precos
from investe.modelos import (
    BONIFICACAO, CLASSES, COMPRA, e_da_b3, novo_ativo, DESDOBRAMENTO, GRUPAMENTO, NOMES_CLASSES, NOMES_OPERACAO, TIPOS_OPERACAO, VENDA,
    Ativo, Operacao, sugerir_classe,
)

st.title("Carteira")
ui.selo_demo()

dados, regras, dia = ui.obter_dados(), ui.regras(), ui.hoje()
banco = dados.banco
with st.spinner("Atualizando cotações…"):
    v = ui.montar_visao(dados, regras)
if v.erro:
    st.error(v.erro)

aba_pos, aba_lancar, aba_hist, aba_comp = st.tabs(["Posições", "Lançar operação", "Histórico", "Comparar"])

# ---------------- Posições ----------------
with aba_pos:
    df = ui.tabela_posicoes(v, dia)
    if df.empty:
        st.info("Nenhuma posição aberta. Use a aba Lançar operação.")
    else:
        if st.button("Atualizar cotações agora", icon=":material/refresh:"):
            dados.cotacoes(list(v.ativos[t] for t in v.abertas), forcar=True)
            st.rerun()
        colunas = [
            "Ativo", "Classe", "Quantidade", "Preço médio", "Preço atual", "Valor de mercado", "Valorização",
            "Valorização %", "Proventos recebidos", "Lucro realizado", "Resultado total", "Peso %", "Cotação",
        ]
        exibir = df.copy()
        for col in ("Preço médio", "Preço atual"):  # na moeda do ativo (R$, US$…)
            exibir[col] = [ui.dinheiro(x, m) for x, m in zip(exibir[col], exibir["Moeda"])]
        st.dataframe(
            ui.formatar_para_exibir(
                exibir[colunas],
                moeda=["Valor de mercado", "Valorização", "Proventos recebidos",
                       "Lucro realizado", "Resultado total"],
                porcentagem=["Valorização %", "Peso %"],
                quantidade=["Quantidade"],
            ),
            hide_index=True,
            column_config={
                "Valorização": st.column_config.TextColumn("Ganho no preço", help="Quanto o preço de hoje está acima do que você pagou."),
                "Valorização %": st.column_config.TextColumn("Ganho no preço %"),
                "Lucro realizado": st.column_config.TextColumn("Lucro em vendas", help="Lucro ou prejuízo das vendas que você já fez."),
                "Peso %": st.column_config.TextColumn("Parte da carteira"),
                "Valor de mercado": st.column_config.TextColumn("Vale hoje"),
                "Preço médio": st.column_config.TextColumn("Preço médio", help="Média do que você pagou por unidade, com taxas."),
            },
        )
        st.caption(
            "Resultado total = ganho no preço + proventos recebidos (líquidos) + lucro em vendas já feitas. "
            "Preço médio inclui taxas, como pede a Receita Federal."
        )
    ui.mostrar_avisos(v.avisos)

# ---------------- Lançar operação ----------------
with aba_lancar:
    st.page_link("paginas/importar.py", label="Tem muitas operações? Importe o arquivo da B3 ou da corretora",
                 icon=":material/upload_file:")
    tipo = st.selectbox("Tipo de operação", TIPOS_OPERACAO, format_func=NOMES_OPERACAO.get, key="op_tipo")
    ticker = st.text_input("Código do ativo", placeholder="Ex.: PETR4, HGLG11, BOVA11 ou AAPL (EUA)", key="op_ticker")
    ticker = ticker.upper().strip()
    de_fora = bool(ticker) and not e_da_b3(ticker)
    if de_fora:
        st.caption(":material/public: Ativo de fora do Brasil: informe o preço em dólar e o dólar do dia; o sistema converte para reais.")

    existente = banco.obter_ativo(ticker) if ticker else None
    classe_padrao = existente.classe if existente else (sugerir_classe(ticker) if ticker else CLASSES[0])
    classe = st.selectbox(
        "Classe", CLASSES, index=CLASSES.index(classe_padrao), format_func=NOMES_CLASSES.get,
        key=f"op_classe_{ticker}",
    )
    if ticker.endswith("11") and not existente:
        st.caption("Códigos terminados em 11 podem ser FII, ETF ou unit de ação. Confira a classe.")

    data_op = st.date_input("Data", value=dia, max_value=dia, format="DD/MM/YYYY", key="op_data")
    quantidade = preco = taxas = 0.0
    fator = None
    if tipo in (COMPRA, VENDA):
        c1, c2 = st.columns(2)
        quantidade = float(c1.number_input("Quantidade", min_value=0, step=1, key="op_qtd"))
        simbolo = "US$" if de_fora else "R$"
        preco = c2.number_input(f"Preço por unidade ({simbolo})", min_value=0.0, step=0.01, format="%.2f", key="op_preco")
        taxas = st.number_input(f"Taxas ({simbolo})", min_value=0.0, step=0.01, format="%.2f", key="op_taxas")
        if quantidade and preco:
            total = quantidade * preco + (taxas if tipo == COMPRA else -taxas)
            st.caption(f"Total da operação: {ui.dinheiro(total, 'USD' if de_fora else 'BRL')}")
    elif tipo in (DESDOBRAMENTO, GRUPAMENTO):
        exemplo = "1 ação virou 2 → fator 2" if tipo == DESDOBRAMENTO else "10 ações viraram 1 → fator 10"
        fator = st.number_input(f"Fator ({exemplo})", min_value=0.0, step=1.0, key="op_fator")
    else:  # bonificação
        c1, c2 = st.columns(2)
        quantidade = float(c1.number_input("Ações recebidas", min_value=0, step=1, key="op_qtd_bon"))
        preco = c2.number_input(
            "Custo atribuído por ação (R$)", min_value=0.0, step=0.01, format="%.2f", key="op_custo_bon",
            help="Valor informado pela empresa no comunicado da bonificação.",
        )
    cambio = None
    if de_fora and tipo in (COMPRA, VENDA, BONIFICACAO):
        sugerido = dados.cambio_em("USD", data_op)
        cambio = st.number_input(
            "Dólar no dia da operação (R$)", min_value=0.0001, step=0.01, format="%.4f",
            value=float(round(sugerido.valor, 4)) if sugerido.ok else 5.0, key=f"op_cambio_{data_op}",
            help="Usado para saber quanto a operação custou em reais. Já vem com a cotação oficial do dia; ajuste se seu banco usou outra.",
        )
        if quantidade and preco:
            st.caption(f"Em reais: {ui.brl((quantidade * preco + taxas) * cambio)}")
    obs = st.text_input("Observação (opcional)", key="op_obs")

    if st.button("Salvar operação", type="primary", icon=":material/save:"):
        nova = Operacao(data_op, ticker, tipo, quantidade, preco, taxas, fator, obs or None, cambio=cambio)
        try:
            checar_nova_operacao(banco.listar_operacoes(ui.usuario(), ticker) if ticker else [], nova)
        except ErroOperacao as e:
            st.error(str(e))
        else:
            ativo = novo_ativo(ticker, classe)
            if not existente:
                cot = dados.cotacao(ativo)
                if cot.ok:
                    ativo.nome = cot.valor.nome
                else:
                    st.warning(f"Não encontrei cotação para {ticker}. Confira o código; a operação foi salva mesmo assim.")
            banco.salvar_ativo(ativo)
            banco.adicionar_operacao(ui.usuario(), nova)
            st.toast(f"{NOMES_OPERACAO[tipo]} de {ticker} salva.", icon=":material/check_circle:")
            for k in ("op_ticker", "op_qtd", "op_preco", "op_taxas", "op_fator", "op_obs", "op_qtd_bon", "op_custo_bon"):
                st.session_state.pop(k, None)
            st.rerun()

# ---------------- Histórico ----------------
with aba_hist:
    ops = v.operacoes
    if not ops:
        st.info("Nenhuma operação lançada ainda.")
    else:
        filtro = st.selectbox("Filtrar por ativo", ["Todos"] + sorted({o.ticker for o in ops}))
        lista = [o for o in ops if filtro == "Todos" or o.ticker == filtro]
        tabela = pd.DataFrame(
            [
                {
                    "Nº": o.id, "Data": ui.data_br(o.data), "Ativo": o.ticker, "Tipo": NOMES_OPERACAO[o.tipo],
                    "Quantidade": ui.qtd(o.quantidade) if o.quantidade else "—",
                    "Preço": ui.brl(o.preco) if o.preco else "—",
                    "Taxas": ui.brl(o.taxas) if o.taxas else "—",
                    "Fator": ui.num(o.fator, 2) if o.fator else "—",
                    "Observação": o.observacao or "",
                }
                for o in reversed(lista)
            ]
        )
        st.dataframe(tabela, hide_index=True)

        with st.expander("Excluir uma operação", icon=":material/delete:"):
            alvo = st.selectbox(
                "Operação", [o.id for o in reversed(lista)],
                format_func=lambda i: next(
                    f"Nº {o.id} · {ui.data_br(o.data)} · {NOMES_OPERACAO[o.tipo]} · {o.ticker}" for o in lista if o.id == i
                ),
            )
            confirmar = st.checkbox("Confirmo que quero excluir esta operação")
            if st.button("Excluir", disabled=not confirmar):
                try:
                    checar_exclusao(ops, alvo)
                except ErroOperacao as e:
                    st.error(f"Não dá para excluir: sem ela, {e}")
                else:
                    banco.excluir_operacao(ui.usuario(), alvo)
                    st.toast("Operação excluída.", icon=":material/delete:")
                    st.rerun()

# ---------------- Comparar ----------------
with aba_comp:
    st.write(
        "Quanto você teria hoje se cada compra, venda e provento tivesse ido, nas mesmas datas, "
        "para o CDI, para um investimento que só repõe a inflação (IPCA) ou para o Ibovespa."
    )
    if not v.abertas:
        st.info("Lance operações para comparar.")
    elif st.button("Calcular comparação", icon=":material/compare_arrows:"):
        df = ui.tabela_posicoes(v, dia)
        sem_preco = df[df["Valor de mercado"].isna()]["Ativo"].tolist()
        if sem_preco:
            st.error(f"Sem cotação para {', '.join(sem_preco)}; tente de novo mais tarde.")
        else:
            valor_carteira = float(df["Valor de mercado"].sum())
            inicio = min(o.data for o in v.operacoes)
            fluxos = fluxos_de_caixa(v.operacoes, v.recebidos, dia)
            indices, avisos = {}, []
            with st.spinner("Buscando CDI, IPCA e Ibovespa…"):
                cdi = dados.serie_macro("CDI", inicio - timedelta(days=7))
                ipca = dados.serie_macro("IPCA", (inicio - timedelta(days=62)).replace(day=1))
                ibov = dados.historico("IBOV", "INDICE", inicio - timedelta(days=7))
            if cdi.ok:
                indices["CDI"] = indice_diario(cdi.valor)
            else:
                avisos.append(f"CDI: {cdi.aviso}")
            if ipca.ok:
                indices["IPCA (só inflação)"] = indice_mensal(ipca.valor)
            else:
                avisos.append(f"IPCA: {ipca.aviso}")
            if ibov.ok and not ibov.valor.empty:
                indices["Ibovespa"] = indice_precos(ibov.valor)
            else:
                avisos.append(f"Ibovespa: {ibov.aviso}")
            st.session_state["comparacao"] = (valor_carteira, comparar(valor_carteira, fluxos, indices), avisos, dia)

    if "comparacao" in st.session_state:
        valor_carteira, linhas, avisos, quando = st.session_state["comparacao"]
        st.metric("Sua carteira hoje", ui.brl(valor_carteira))
        if linhas:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Referência": l.nome,
                            "Você teria hoje": ui.brl(l.valor_hoje),
                            "Sua carteira": ("acima" if l.diferenca_vs_carteira >= 0 else "abaixo")
                            + f" em {ui.brl(abs(l.diferenca_vs_carteira))}",
                        }
                        for l in linhas
                    ]
                ),
                hide_index=True,
            )
        st.caption(
            f"Calculado em {ui.data_br(quando)}. Proventos contam como dinheiro retirado da carteira. "
            "IPCA usa aproximação mensal. Rentabilidade passada não garante resultado futuro."
        )
        for a in avisos:
            st.warning(a)
