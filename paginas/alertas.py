import streamlit as st

from investe import alertas as al
from investe import ui, visual

st.title("Alertas")
ui.selo_demo()
st.write("Peça para o sistema te avisar quando um preço chegar onde você quer. Os avisos aparecem quando você abre o app.")

dados, regras, banco, dono = ui.obter_dados(), ui.regras(), ui.obter_banco(), ui.usuario()
lista = al.carregar(banco, dono)

aba_avisos, aba_criar, aba_meus = st.tabs(["Avisos", "Criar alerta", "Meus alertas"])

# ---------------- Criar ----------------
with aba_criar:
    st.markdown("**Me avise quando…**")
    ticker = ui.escolher_ticker("al", "Ativo", "Ex.: PETR4")
    tipo = st.radio("…o ativo", list(al.TIPOS), format_func=al.TIPOS.get, key="al_tipo")
    sugestao = 0.0
    if ticker:
        info = ui.info_ativo(dados, regras, ticker)
        if info.preco:
            st.caption(f"Preço agora: {ui.brl(info.preco)} · retorno em proventos (12 meses): {ui.pct(info.dy_12m)}")
            sugestao = round(info.preco * (0.95 if tipo == al.PRECO_ABAIXO else 1.05), 2) if tipo != al.DY_ACIMA else 8.0
    valor = st.number_input("Valor", min_value=0.0, value=float(sugestao), step=0.5, key=f"al_valor_{tipo}_{ticker}")
    if st.button("Criar alerta", type="primary", icon=":material/notifications_active:", width="stretch", disabled=not ticker):
        try:
            lista.append(al.novo(ticker, tipo, valor))
        except ValueError as e:
            st.error(str(e))
        else:
            al.salvar(banco, dono, lista)
            st.toast("Alerta criado.", icon=":material/check_circle:")
            st.rerun()

# ---------------- Verificar e mostrar avisos ----------------
ativos = [a for a in lista if a.status == al.ATIVO]
tickers = sorted({a.ticker for a in ativos})
if tickers:
    infos = ui.infos_ativos(dados, regras, tickers)
    if al.verificar(lista, {t: i.preco for t, i in infos.items()}, {t: i.dy_12m for t, i in infos.items()}):
        al.salvar(banco, dono, lista)

with aba_avisos:
    disparados = sorted((a for a in lista if a.status == al.DISPARADO), key=lambda a: a.disparado_em or "", reverse=True)
    if not disparados:
        visual.cartao("Avisos", "Nada por enquanto", "Quando um alerta for atingido, ele aparece aqui e na tela inicial.", "neutro")
    for a in disparados:
        valor_agora = ui.pct(a.valor_disparo) if a.tipo == al.DY_ACIMA else ui.brl(a.valor_disparo)
        visual.cartao("Alerta atingido" + ("" if a.visto else " · novo"), a.frase(), f"Valor quando avisou: <b>{valor_agora}</b>", "alerta")
        c1, c2, c3 = st.columns(3)
        if c1.button("Simular compra", key=f"al_sim_{a.id}", width="stretch"):
            ui.ir_para("paginas/sim_comprar.py", a.ticker)
        if c2.button("Avisar de novo", key=f"al_re_{a.id}", width="stretch"):
            a.status, a.disparado_em, a.valor_disparo = al.ATIVO, None, None
            al.salvar(banco, dono, lista)
            st.rerun()
        if c3.button("Apagar", key=f"al_del_{a.id}", width="stretch"):
            al.salvar(banco, dono, [x for x in lista if x.id != a.id])
            st.rerun()
    if any(not a.visto for a in disparados):
        for a in disparados:
            a.visto = True
        al.salvar(banco, dono, lista)

# ---------------- Meus alertas ----------------
with aba_meus:
    ativos = [a for a in lista if a.status == al.ATIVO]
    if not ativos:
        st.info("Nenhum alerta esperando. Crie um na aba Criar alerta.")
    for a in ativos:
        c1, c2 = st.columns([4, 1])
        c1.write(f":material/notifications: {a.frase()}")
        if c2.button("Apagar", key=f"al_meu_{a.id}"):
            al.salvar(banco, dono, [x for x in lista if x.id != a.id])
            st.rerun()

st.caption("Os preços têm até 15 minutos de atraso. Alertas não são recomendação de compra ou venda.")
