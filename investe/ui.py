"""Peças compartilhadas pelas telas (Streamlit)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date, timedelta

import pandas as pd
import streamlit as st

from .carteira import ErroOperacao, Posicao, calcular_posicoes
from . import config
from .config import carregar_regras_impostos, modo_demo
from .dados.agregador import Dados, horario_local
from .db import Banco
from .modelos import NOMES_CLASSES, Ativo, Cotacao, Operacao, Provento, Resultado
from .projecoes import AVISO
from .proventos import ProventoRecebido, calcular_recebidos, consolidar, separar_pagos
from .registro import configurar_log
from .segredos import segredo

# Quanto tempo antes da 1ª compra buscar proventos (para o DY de 12 meses)
MARGEM_PROVENTOS_DIAS = 400


# ---------- Recursos ----------
def destino_banco() -> str:
    """Banco na nuvem se houver URL nos segredos; senão, arquivo local.
    O modo demonstração sempre usa arquivo local, para nunca tocar nos dados reais."""
    url = None if modo_demo() else segredo("banco", "url")
    return url or str(config.CAMINHO_BANCO)


@st.cache_resource
def _banco(destino: str) -> Banco:
    configurar_log(config.CAMINHO_LOG)
    return Banco(destino)


def obter_banco() -> Banco:
    return _banco(destino_banco())


@st.cache_resource
def _dados(destino: str, token: str | None, demo: bool) -> Dados:
    banco = _banco(destino)
    return Dados.exemplo(banco) if demo else Dados.padrao(banco, token)


def obter_dados() -> Dados:
    token = segredo("brapi", "token") or obter_banco().config_ler("brapi_token")
    return _dados(destino_banco(), token, modo_demo())


def regras() -> dict:
    return carregar_regras_impostos()


def hoje() -> date:
    return date.today()


# ---------- Formatação (padrão brasileiro) ----------
def num(v: float | None, casas: int = 2) -> str:
    if v is None or pd.isna(v):
        return "—"
    s = f"{v:,.{casas}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


SIMBOLOS = {"BRL": "R$", "USD": "US$", "EUR": "€", "GBP": "£", "GBp": "p"}


def dinheiro(v: float | None, moeda: str = "BRL") -> str:
    """Valor com o símbolo da moeda (R$, US$, €…)."""
    if moeda == "BRL":
        return brl(v)
    if v is None or pd.isna(v):
        return "—"
    simbolo = SIMBOLOS.get(moeda, moeda)
    return f"-{simbolo} {num(-v)}" if v < 0 else f"{simbolo} {num(v)}"


def brl(v: float | None) -> str:
    if v is None or pd.isna(v):
        return "—"
    return f"-R$ {num(-v)}" if v < 0 else f"R$ {num(v)}"


def pct(v: float | None, casas: int = 2) -> str:
    return "—" if v is None or pd.isna(v) else f"{num(v, casas)}%"


def qtd(v: float) -> str:
    return num(v, 0) if abs(v - round(v)) < 1e-9 else num(v, 4)


def data_br(d: date | None) -> str:
    return d.strftime("%d/%m/%Y") if d else "—"


def aviso_projecao() -> None:
    st.caption(f":material/info: {AVISO}")


def selo_demo() -> None:
    if modo_demo():
        st.warning("MODO DEMONSTRAÇÃO — todos os preços e proventos são fictícios.", icon=":material/science:")


# ---------- Visão consolidada da carteira ----------
@dataclass
class VisaoCarteira:
    ativos: dict[str, Ativo]
    operacoes: list[Operacao]
    posicoes: dict[str, Posicao]
    cotacoes: dict[str, Resultado[Cotacao]]
    proventos: list[Provento]
    recebidos: list[ProventoRecebido]
    erro: str | None = None
    avisos: list[str] = field(default_factory=list)
    cambios: dict[str, float] = field(default_factory=dict)  # ativo → reais por unidade da moeda dele
    moedas: dict[str, str] = field(default_factory=dict)  # ativo → moeda do preço

    @property
    def abertas(self) -> dict[str, Posicao]:
        return {t: p for t, p in self.posicoes.items() if p.aberta}

    @property
    def classes(self) -> dict[str, str]:
        return {t: a.classe for t, a in self.ativos.items()}

    def preco(self, ticker: str) -> float | None:
        r = self.cotacoes.get(ticker)
        return r.valor.preco if r and r.ok else None

    @property
    def precos(self) -> dict[str, float | None]:
        """Na moeda de cada ativo."""
        return {t: self.preco(t) for t in self.abertas}

    def preco_brl(self, ticker: str) -> float | None:
        p = self.preco(ticker)
        return p * self.cambios.get(ticker, 1.0) if p is not None else None

    def pagos_e_futuros(self, dia: date) -> tuple[list[ProventoRecebido], list[ProventoRecebido]]:
        return separar_pagos(self.recebidos, dia)


def sincronizar_proventos(dados: Dados, ativos: list[tuple[Ativo, date]], forcar: bool = False) -> list[str]:
    if not ativos:
        return []
    with ThreadPoolExecutor(max_workers=min(4, len(ativos))) as ex:
        resultados = list(ex.map(lambda par: dados.sincronizar_proventos(par[0], par[1], forcar), ativos))
    return [r.aviso for r in resultados if r.aviso]


def usuario() -> str:
    from .acesso import usuario_atual

    return usuario_atual()


def montar_visao(dados: Dados, regras_: dict, forcar: bool = False) -> VisaoCarteira:
    """Carteira da pessoa conectada, com cotações e proventos atualizados."""
    banco = dados.banco
    dono = usuario()
    operacoes = banco.listar_operacoes(dono)
    meus = {o.ticker for o in operacoes}
    ativos = {a.ticker: a for a in banco.listar_ativos() if a.ticker in meus}
    try:
        posicoes = calcular_posicoes(operacoes)
        erro = None
    except ErroOperacao as e:
        posicoes, erro = {}, f"Há uma inconsistência nas operações: {e} Corrija em Carteira → Histórico."

    abertas = [ativos[t] for t, p in posicoes.items() if p.aberta and t in ativos]
    cotacoes = dados.cotacoes(abertas, forcar)
    avisos = [f"{t}: {r.aviso}" for t, r in cotacoes.items() if r.aviso]

    primeira: dict[str, date] = {}
    for o in operacoes:
        primeira.setdefault(o.ticker, o.data)
    pares = [
        (ativos[t], d - timedelta(days=MARGEM_PROVENTOS_DIAS)) for t, d in primeira.items() if t in ativos
    ]
    avisos += sincronizar_proventos(dados, pares, forcar)

    # Câmbio de hoje para ativos e proventos em outra moeda
    moedas = {}
    for t, a in ativos.items():
        cot = cotacoes.get(t)
        moedas[t] = cot.valor.moeda if cot and cot.ok else a.moeda
    proventos = consolidar(banco.listar_proventos(dono))
    todas = set(moedas.values()) | {p.moeda for p in proventos if p.ticker in ativos}
    cambio_moeda = {"BRL": 1.0}
    for m in todas - {"BRL"}:
        r = dados.cambio(m)
        if r.ok:
            cambio_moeda[m] = r.valor
        else:
            avisos.append(f"Câmbio {m}: {r.aviso}")
    cambios = {t: cambio_moeda[m] for t, m in moedas.items() if m in cambio_moeda}
    for a in abertas:
        if a.ticker not in cambios:  # sem câmbio, não dá para somar em reais
            cotacoes[a.ticker] = Resultado(None, aviso=f"sem câmbio de {moedas[a.ticker]}")

    recebidos = calcular_recebidos(operacoes, proventos, regras_, cambio_moeda) if not erro else []
    return VisaoCarteira(ativos, operacoes, posicoes, cotacoes, proventos, recebidos, erro, avisos, cambios, moedas)


def tabela_posicoes(v: VisaoCarteira, dia: date) -> pd.DataFrame:
    """Linhas numéricas por ativo aberto (para cálculos e para exibir)."""
    pagos, _ = v.pagos_e_futuros(dia)
    prov_por_ticker: dict[str, float] = {}
    for r in pagos:
        prov_por_ticker[r.provento.ticker] = prov_por_ticker.get(r.provento.ticker, 0.0) + r.valor_liquido
    linhas = []
    for t, p in v.abertas.items():
        preco = v.preco(t)
        preco_brl = v.preco_brl(t)
        valor = p.quantidade * preco_brl if preco_brl is not None else None
        valorizacao = valor - p.custo_brl if valor is not None else None
        prov = prov_por_ticker.get(t, 0.0)
        cot = v.cotacoes.get(t)
        linhas.append(
            {
                "Ativo": t,
                "Classe": NOMES_CLASSES.get(v.classes.get(t, ""), ""),
                "Moeda": v.moedas.get(t, "BRL"),
                "Quantidade": p.quantidade,
                "Preço médio": p.preco_medio,
                "Preço atual": preco,
                "Valor de mercado": valor,
                "Custo": p.custo_brl,
                "Valorização": valorizacao,
                "Valorização %": valorizacao / p.custo_brl * 100 if valorizacao is not None and p.custo_brl else None,
                "Proventos recebidos": prov,
                "Lucro realizado": p.lucro_realizado_brl,
                "Resultado total": (valorizacao or 0.0) + prov + p.lucro_realizado_brl if valorizacao is not None else None,
                "Cotação": f"{cot.valor.fonte} · {horario_local(cot.valor.horario)}" if cot and cot.ok else "indisponível",
            }
        )
    df = pd.DataFrame(linhas)
    if not df.empty:
        total = df["Valor de mercado"].sum(skipna=True)
        df["Peso %"] = df["Valor de mercado"] / total * 100 if total else None
        df = df.sort_values("Valor de mercado", ascending=False, na_position="last").reset_index(drop=True)
    return df


def formatar_para_exibir(df: pd.DataFrame, moeda: list[str], porcentagem: list[str], quantidade: list[str] = ()) -> pd.DataFrame:
    out = df.copy()
    for c in moeda:
        if c in out:
            out[c] = out[c].map(brl)
    for c in porcentagem:
        if c in out:
            out[c] = out[c].map(pct)
    for c in quantidade:
        if c in out:
            out[c] = out[c].map(qtd)
    return out


def mostrar_avisos(avisos: list[str]) -> None:
    if avisos:
        with st.expander(f"Avisos das fontes de dados ({len(avisos)})", icon=":material/warning:"):
            for a in avisos:
                st.write(f"- {a}")


# ---------- Informações de um ativo (usadas pelos simuladores) ----------
@dataclass
class InfoAtivo:
    ativo: Ativo
    cotacao: Resultado[Cotacao]
    bruto_12m: float
    liquido_12m: float
    pagamentos_12m: int
    avisos: list[str] = field(default_factory=list)

    moeda: str = "BRL"
    cambio: float = 1.0  # reais por unidade da moeda do ativo

    @property
    def preco_original(self) -> float | None:
        return self.cotacao.valor.preco if self.cotacao.ok else None

    @property
    def preco(self) -> float | None:
        """Em reais (convertido pelo câmbio de hoje, se o ativo for de fora)."""
        return self.preco_original * self.cambio if self.preco_original is not None else None

    @property
    def nome(self) -> str:
        return (self.cotacao.valor.nome if self.cotacao.ok else None) or self.ativo.ticker

    @property
    def variacao(self) -> float | None:
        return self.cotacao.valor.variacao_dia if self.cotacao.ok else None

    @property
    def dy_12m(self) -> float | None:
        return self.bruto_12m / self.preco * 100 if self.preco else None


def ativo_por_codigo(ticker: str) -> Ativo:
    from .modelos import novo_ativo

    ticker = ticker.upper().strip()
    return obter_banco().obter_ativo(ticker) or novo_ativo(ticker)


def info_ativo(dados: Dados, regras_: dict, ticker: str) -> InfoAtivo:
    from .projecoes import por_cota_12m

    ativo = ativo_por_codigo(ticker)
    cot = dados.cotacao(ativo)
    avisos = [cot.aviso] if cot.aviso else []
    sinc = dados.sincronizar_proventos(ativo, hoje() - timedelta(days=MARGEM_PROVENTOS_DIAS))
    if sinc.aviso:
        avisos.append(sinc.aviso)
    lista = consolidar(dados.banco.listar_proventos(usuario(), ativo.ticker))
    bruto, liquido, n = por_cota_12m(lista, ativo.ticker, hoje(), regras_)
    moeda, fx = "BRL", 1.0
    if cot.ok and cot.valor.moeda != "BRL":
        moeda = cot.valor.moeda
        r = dados.cambio(moeda)
        if r.ok:
            fx = r.valor
        else:
            avisos.append(r.aviso)
            cot = Resultado(None, aviso=r.aviso)
    return InfoAtivo(ativo, cot, bruto * fx, liquido * fx, n, avisos, moeda, fx)


def infos_ativos(dados: Dados, regras_: dict, tickers: list[str]) -> dict[str, InfoAtivo]:
    if not tickers:
        return {}
    with ThreadPoolExecutor(max_workers=min(6, len(tickers))) as ex:
        resultado = list(ex.map(lambda t: info_ativo(dados, regras_, t), tickers))
    return {t: r for t, r in zip(tickers, resultado)}


def codigos(texto: str) -> list[str]:
    """'petr4, taee11 mxrf11' → ['PETR4', 'TAEE11', 'MXRF11'] (sem repetir)."""
    vistos = []
    for parte in texto.replace(";", ",").replace(" ", ",").split(","):
        t = parte.strip().upper()
        if t and t not in vistos:
            vistos.append(t)
    return vistos


def ir_para(pagina: str, ticker: str | None = None) -> None:
    if ticker:
        st.session_state["ativo_ticker"] = ticker
    st.switch_page(pagina)


# ---------- Facilidades para celular ----------
def atalhos_ativos(limite: int = 10) -> list[str]:
    """Ativos da carteira + lista de acompanhamento, para tocar em vez de digitar."""
    banco, dono = obter_banco(), usuario()
    vistos: list[str] = []
    for o in banco.listar_operacoes(dono):
        if o.ticker not in vistos:
            vistos.append(o.ticker)
    for t in banco.pref_ler(dono, "acompanho", []) or []:
        if t not in vistos:
            vistos.append(t)
    return vistos[:limite]


def _copiar_atalho(chave: str) -> None:
    escolhido = st.session_state.get(f"{chave}_atalho")
    if escolhido:
        st.session_state[f"{chave}_texto"] = escolhido


def escolher_ticker(chave: str, rotulo: str = "Ativo", exemplo: str = "Ex.: TAEE11") -> str:
    """Campo de código com atalhos tocáveis (seus ativos). Lembra o último ativo usado."""
    st.session_state.setdefault(f"{chave}_texto", st.session_state.get("ativo_ticker", ""))
    atalhos = atalhos_ativos()
    if atalhos:
        st.pills(
            "Seus ativos", atalhos, selection_mode="single", key=f"{chave}_atalho",
            on_change=_copiar_atalho, args=(chave,), label_visibility="collapsed",
        )
    ticker = st.text_input(rotulo, key=f"{chave}_texto", placeholder=exemplo).upper().strip()
    if ticker:
        st.session_state["ativo_ticker"] = ticker
    return ticker


# ---------- Linguagem do dia a dia ----------
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro",
         "outubro", "novembro", "dezembro"]


def mes_extenso(mes: str, curto: bool = False) -> str:
    """'2026-03' → 'março de 2026' (ou 'mar/26')."""
    ano, m = int(mes[:4]), int(mes[5:7])
    return f"{MESES[m - 1][:3]}/{str(ano)[2:]}" if curto else f"{MESES[m - 1]} de {ano}"


def sobe_desce(variacao: float | None) -> str:
    if variacao is None or pd.isna(variacao):
        return "está sem variação disponível"
    if abs(variacao) < 0.05:
        return "está estável"
    return f"{'sobe' if variacao > 0 else 'cai'} {pct(abs(variacao))}"


# ---------- Dados para "Encontrar ativos" ----------
def dados_para_filtro(dados: Dados, regras_: dict, tipo: str, limite: int, ao_avancar=None) -> pd.DataFrame:
    """Mais negociados do dia + retorno em proventos e indicadores de cada um."""
    from concurrent.futures import as_completed

    from .modelos import ACAO, FII
    from .projecoes import por_cota_12m

    lista = dados.lista_mercado(tipo, limite)
    if not lista.ok or lista.valor.empty:
        raise RuntimeError(lista.aviso or "Lista do mercado indisponível agora.")
    base = lista.valor.dropna(subset=["preco"]).reset_index(drop=True)
    classe = FII if tipo == "fund" else ACAO
    inicio = hoje() - timedelta(days=MARGEM_PROVENTOS_DIAS)

    def um(linha) -> dict:
        ativo = Ativo(linha["ticker"], classe, nome=linha.get("nome"))
        dados.sincronizar_proventos(ativo, inicio)
        provs = dados.banco.listar_proventos(None, ativo.ticker)
        bruto, _, n = por_cota_12m(provs, ativo.ticker, hoje(), regras_)
        f = dados.fundamentos(ativo).valor or {} if classe == ACAO else {}
        preco = linha["preco"]
        return {
            "ticker": ativo.ticker, "nome": linha.get("nome") or ativo.ticker, "classe": classe,
            "preco": preco, "variacao": linha.get("variacao"), "volume": linha.get("volume"),
            "dy": bruto / preco * 100 if preco else None, "pagamentos": n,
            "pl": f.get("pl"), "pvp": f.get("pvp"), "roe": f.get("roe"), "setor": linha.get("setor") or f.get("setor"),
        }

    linhas = []
    with ThreadPoolExecutor(max_workers=8) as ex:
        futuros = [ex.submit(um, l) for l in base.to_dict(orient="records")]
        for i, fut in enumerate(as_completed(futuros), 1):
            try:
                linhas.append(fut.result())
            except Exception:  # um ativo com problema não derruba a busca
                pass
            if ao_avancar:
                ao_avancar(i, len(futuros))
    return pd.DataFrame(linhas)
