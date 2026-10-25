import pandas as pd
import streamlit as st

from investe import ui, visual
from investe.carteira import ErroOperacao, calcular_posicoes
from investe.importacao import interpretar, ler_arquivo, separar_duplicadas
from investe.modelos import CLASSES, NOMES_CLASSES, NOMES_OPERACAO, novo_ativo

st.title("Importar carteira")
ui.selo_demo()
st.write("Traga suas compras e vendas de uma vez, pelo arquivo da B3 ou da sua corretora, sem digitar uma por uma.")

dados, banco, dono = ui.obter_dados(), ui.obter_banco(), ui.usuario()

with st.expander("Como baixar o arquivo da B3", icon=":material/help:", expanded=False):
    visual.passos([
        "Entre na <b>Área do Investidor da B3</b> (site ou app), com seu CPF e senha.",
        "Abra <b>Extratos</b> → <b>Negociação</b>.",
        "Escolha o período: de preferência desde a sua primeira compra.",
        "Baixe em <b>Excel</b> e envie o arquivo aqui embaixo.",
    ])
    st.caption(
        "Também funciona com planilhas da corretora ou feitas por você, em Excel ou CSV, com as colunas: "
        "data, compra/venda, código do ativo, quantidade e preço (ou valor total). Taxas e dólar do dia são opcionais."
    )

arquivo = st.file_uploader("Arquivo (Excel ou CSV)", type=["xlsx", "xls", "csv"])
if arquivo is None:
    st.stop()

try:
    leitura = interpretar(ler_arquivo(arquivo.name, arquivo.getvalue()))
except ValueError as e:
    st.error(f"Não consegui ler o arquivo. {e}")
    st.stop()
except Exception as e:
    st.error(f"Não consegui abrir o arquivo ({type(e).__name__}). Confira se é um Excel ou CSV.")
    st.stop()

existentes = banco.listar_operacoes(dono)
novas, repetidas = separar_duplicadas(leitura.operacoes, existentes)

partes = [f"{visual.b(str(len(novas)))} novas"]
if repetidas:
    partes.append(f"{len(repetidas)} já estavam na sua carteira")
if leitura.ignoradas:
    partes.append(f"{len(leitura.ignoradas)} linhas não entendidas")
visual.frase(f"Encontrei {len(leitura.operacoes) + len(leitura.ignoradas)} linhas: " + ", ".join(partes) + ".")

if leitura.ignoradas:
    with st.expander("Linhas que ficaram de fora", icon=":material/warning:"):
        for linha, motivo in leitura.ignoradas[:50]:
            st.write(f"- Linha {linha}: {motivo}")

if not novas:
    st.info("Nada novo para importar.")
    st.stop()

# Câmbio para ativos de fora sem o dólar do dia na planilha
for o in novas:
    if o.cambio:
        continue
    ativo = banco.obter_ativo(o.ticker) or novo_ativo(o.ticker)
    if ativo.moeda != "BRL":
        r = dados.cambio_em(ativo.moeda, o.data)
        o.cambio = r.valor if r.ok else None

st.markdown("**Prévia**")
st.dataframe(
    pd.DataFrame(
        [
            {
                "Data": ui.data_br(o.data), "Ativo": o.ticker, "Operação": NOMES_OPERACAO[o.tipo],
                "Quantidade": ui.qtd(o.quantidade), "Preço": ui.num(o.preco), "Taxas": ui.num(o.taxas),
            }
            for o in sorted(novas, key=lambda o: o.data)
        ]
    ),
    hide_index=True,
    height=300,
)

# Tipo de cada ativo novo
desconhecidos = sorted({o.ticker for o in novas} - {a.ticker for a in banco.listar_ativos()})
classes_escolhidas = {}
if desconhecidos:
    st.markdown("**Confira o tipo dos ativos novos**")
    st.caption("Códigos terminados em 11 podem ser fundo imobiliário, fundo de índice ou unit de ação.")
    tabela = pd.DataFrame({"Ativo": desconhecidos, "Tipo": [novo_ativo(t).classe for t in desconhecidos]})
    editado = st.data_editor(
        tabela, hide_index=True, disabled=["Ativo"], key="imp_classes",
        column_config={"Tipo": st.column_config.SelectboxColumn(options=CLASSES, required=True,
                                                               format_func=NOMES_CLASSES.get)},
    )
    classes_escolhidas = dict(zip(editado["Ativo"], editado["Tipo"]))

# Confere se o histórico fica coerente (ex.: venda sem compra antes)
try:
    calcular_posicoes(existentes + novas)
    erro = None
except ErroOperacao as e:
    erro = str(e)
if erro:
    st.error(
        f"{erro} Isso acontece quando o arquivo não tem as compras mais antigas. "
        "Baixe um período maior (desde a primeira compra) ou lance a compra que falta em Lançar."
    )
    st.stop()

st.caption("O arquivo da B3 não traz as taxas da corretora; sem elas o preço médio fica um pouco menor. Dá para ajustar depois.")
if st.button(f"Importar {len(novas)} operações", type="primary", icon=":material/upload:", width="stretch"):
    for t in desconhecidos:
        banco.salvar_ativo(novo_ativo(t, classes_escolhidas.get(t)))
    n = banco.adicionar_operacoes(dono, novas)
    st.toast(f"{n} operações importadas.", icon=":material/check_circle:")
    st.success(f"{n} operações importadas. Os proventos e o imposto já consideram as novas operações.")
    st.page_link("paginas/inicio.py", label="Ver minha carteira", icon=":material/arrow_forward:")
