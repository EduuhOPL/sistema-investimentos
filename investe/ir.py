"""Imposto de renda sobre vendas na bolsa: apuração mês a mês, DARF e resumo para a declaração.

Regras (todas as alíquotas e limites vêm de config/impostos.toml):
- Vendas no mesmo dia da compra (day trade) são separadas das vendas comuns.
  A parte "mesmo dia" usa o custo médio das compras daquele dia; o resto usa o preço médio da posição.
- Ações: lucro de venda comum isento se as vendas de ações do mês somarem até R$ 20 mil.
  BDR e fundos de índice seguem as alíquotas de ações, sem isenção.
- Fundos imobiliários: 20% sobre o lucro, sem isenção, com perdas compensadas só entre si.
- Perdas são abatidas de lucros futuros do mesmo tipo (comum, mesmo dia, fundo imobiliário).
- O imposto antecipado pela corretora (IRRF) é estimado e abatido do DARF.
- DARF abaixo do mínimo acumula para o mês seguinte. Vence no último dia útil do mês seguinte.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

from .carteira import EPS, ErroOperacao, calcular_posicoes
from .modelos import ACAO, BDR, BONIFICACAO, CLASSES_EXTERIOR, COMPRA, DESDOBRAMENTO, DIVIDENDO, ETF, FII, GRUPAMENTO, JCP, RENDIMENTO, VENDA, Operacao

COMUM, MESMO_DIA = "comum", "mesmo_dia"
CATEGORIA = {ACAO: "acoes", BDR: "bdr", ETF: "etf", FII: "fii"}
NOMES_CATEGORIA = {"acoes": "Ações", "bdr": "BDRs", "etf": "Fundos de índice", "fii": "Fundos imobiliários"}


@dataclass
class Venda:
    data: date
    ticker: str
    categoria: str
    modalidade: str  # COMUM ou MESMO_DIA
    quantidade: float
    valor_venda: float  # bruto (quantidade × preço), usado no limite de R$ 20 mil
    receita_liquida: float  # descontadas as taxas da venda
    custo: float

    @property
    def resultado(self) -> float:
        return self.receita_liquida - self.custo


def _vendas_do_ativo(ops: list[Operacao], categoria: str) -> list[Venda]:
    """Percorre as operações de um ativo, dia a dia, separando vendas comuns e no mesmo dia."""
    quantidade = custo = 0.0
    vendas: list[Venda] = []
    por_dia: dict[date, list[Operacao]] = defaultdict(list)
    for o in ops:
        por_dia[o.data].append(o)
    for dia in sorted(por_dia):
        do_dia = por_dia[dia]
        for o in do_dia:  # eventos societários antes das negociações
            if o.tipo == DESDOBRAMENTO:
                quantidade *= o.fator
            elif o.tipo == GRUPAMENTO:
                quantidade /= o.fator
            elif o.tipo == BONIFICACAO:
                quantidade += o.quantidade
                custo += o.quantidade * o.preco
        compras = [o for o in do_dia if o.tipo == COMPRA]
        vendas_dia = [o for o in do_dia if o.tipo == VENDA]
        qc = sum(o.quantidade for o in compras)
        cc = sum(o.quantidade * o.preco + o.taxas for o in compras)
        qv = sum(o.quantidade for o in vendas_dia)
        bruto_v = sum(o.quantidade * o.preco for o in vendas_dia)
        liquido_v = sum(o.quantidade * o.preco - o.taxas for o in vendas_dia)
        ticker = do_dia[0].ticker
        mesmo_dia = min(qc, qv)
        if mesmo_dia > EPS:
            vendas.append(Venda(dia, ticker, categoria, MESMO_DIA, mesmo_dia, bruto_v * mesmo_dia / qv,
                                liquido_v * mesmo_dia / qv, cc * mesmo_dia / qc))
        sobra_compra, sobra_venda = qc - mesmo_dia, qv - mesmo_dia
        if sobra_compra > EPS:
            quantidade += sobra_compra
            custo += cc * sobra_compra / qc
        if sobra_venda > EPS:
            if sobra_venda > quantidade + EPS:
                raise ErroOperacao(
                    f"Venda de {sobra_venda:g} {ticker} em {dia:%d/%m/%Y} maior que a posição na data ({quantidade:g})."
                )
            preco_medio = custo / quantidade
            vendas.append(Venda(dia, ticker, categoria, COMUM, sobra_venda, bruto_v * sobra_venda / qv,
                                liquido_v * sobra_venda / qv, preco_medio * sobra_venda))
            quantidade -= sobra_venda
            custo -= preco_medio * sobra_venda
            if quantidade < EPS:
                quantidade = custo = 0.0
    return vendas


def listar_vendas(operacoes: list[Operacao], classes: dict[str, str]) -> list[Venda]:
    por_ticker: dict[str, list[Operacao]] = defaultdict(list)
    for o in operacoes:
        por_ticker[o.ticker].append(o)
    vendas = []
    for ticker, ops in por_ticker.items():
        classe = classes.get(ticker, ACAO)
        if classe in CLASSES_EXTERIOR:  # ativos de fora têm apuração anual (veja resumo_exterior)
            continue
        vendas += _vendas_do_ativo(ops, CATEGORIA.get(classe, "acoes"))
    return sorted(vendas, key=lambda v: (v.data, v.ticker))


def ultimo_dia_util(ano: int, mes: int) -> date:
    """Último dia útil do mês (sem contar feriados)."""
    proximo = date(ano + (mes == 12), mes % 12 + 1, 1)
    d = proximo - timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


def vencimento_darf(mes: str) -> date:
    ano, m = int(mes[:4]), int(mes[5:7])
    return ultimo_dia_util(ano + (m == 12), m % 12 + 1)


@dataclass
class MesIR:
    mes: str  # AAAA-MM
    vendas: list[Venda] = field(default_factory=list)
    vendas_acoes: float = 0.0  # soma usada no limite de R$ 20 mil
    isento: bool = False
    lucro_isento: float = 0.0
    resultado_comum: float = 0.0
    resultado_mesmo_dia: float = 0.0
    resultado_fii: float = 0.0
    abatido_comum: float = 0.0
    abatido_mesmo_dia: float = 0.0
    abatido_fii: float = 0.0
    imposto_comum: float = 0.0
    imposto_mesmo_dia: float = 0.0
    imposto_fii: float = 0.0
    irrf_estimado: float = 0.0
    irrf_usado: float = 0.0
    acumulado_anterior: float = 0.0
    darf: float = 0.0  # valor a pagar neste mês (0 se ficou abaixo do mínimo)
    acumulado_proximo: float = 0.0
    perda_comum_final: float = 0.0
    perda_mesmo_dia_final: float = 0.0
    perda_fii_final: float = 0.0

    @property
    def imposto(self) -> float:
        return self.imposto_comum + self.imposto_mesmo_dia + self.imposto_fii

    @property
    def vencimento(self) -> date:
        return vencimento_darf(self.mes)

    @property
    def total_vendido(self) -> float:
        return sum(v.valor_venda for v in self.vendas)

    @property
    def resultado_total(self) -> float:
        return sum(v.resultado for v in self.vendas)


def _abater(resultado: float, perda: float) -> tuple[float, float, float]:
    """(base tributável, perda abatida, perda restante)."""
    if resultado > 0:
        abatido = min(perda, resultado)
        return resultado - abatido, abatido, perda - abatido
    return 0.0, 0.0, perda - resultado


def apurar(operacoes: list[Operacao], classes: dict[str, str], regras: dict) -> list[MesIR]:
    """Apuração mês a mês, do primeiro mês com venda até o último."""
    ra, rf, ri, rd = regras["acoes"], regras["fii_venda"], regras["irrf"], regras["darf"]
    vendas = listar_vendas(operacoes, classes)
    por_mes: dict[str, list[Venda]] = defaultdict(list)
    for v in vendas:
        por_mes[v.data.strftime("%Y-%m")].append(v)
    meses: list[MesIR] = []
    perda_comum = perda_dia = perda_fii = 0.0
    irrf_saldo = acumulado = 0.0
    ano_irrf = None
    for mes in sorted(por_mes):
        lista = por_mes[mes]
        m = MesIR(mes, lista, acumulado_anterior=acumulado)
        if ano_irrf != mes[:4]:  # sobra de IRRF não passa de um ano para o outro
            irrf_saldo, ano_irrf = 0.0, mes[:4]

        acoes = [v for v in lista if v.categoria == "acoes"]
        m.vendas_acoes = sum(v.valor_venda for v in acoes if v.modalidade == COMUM or ra["day_trade_conta_no_limite"])
        m.isento = m.vendas_acoes <= ra["isencao_vendas_mensais"]
        res_acoes = sum(v.resultado for v in acoes if v.modalidade == COMUM)
        res_outros = sum(v.resultado for v in lista if v.modalidade == COMUM and v.categoria in ("bdr", "etf"))
        if m.isento and res_acoes > 0:
            m.lucro_isento, comum = res_acoes, res_outros
        elif m.isento and not ra["prejuizo_mes_isento_compensa"]:
            comum = res_outros
        else:
            comum = res_acoes + res_outros
        m.resultado_comum = comum
        m.resultado_mesmo_dia = sum(v.resultado for v in lista if v.modalidade == MESMO_DIA and v.categoria != "fii")
        m.resultado_fii = sum(v.resultado for v in lista if v.categoria == "fii")

        base, m.abatido_comum, perda_comum = _abater(comum, perda_comum)
        m.imposto_comum = base * ra["aliquota_swing"]
        base, m.abatido_mesmo_dia, perda_dia = _abater(m.resultado_mesmo_dia, perda_dia)
        m.imposto_mesmo_dia = base * ra["aliquota_day_trade"]
        base, m.abatido_fii, perda_fii = _abater(m.resultado_fii, perda_fii)
        m.imposto_fii = base * rf["aliquota"]
        m.perda_comum_final, m.perda_mesmo_dia_final, m.perda_fii_final = perda_comum, perda_dia, perda_fii

        irrf_comum = ri["swing"] * sum(v.valor_venda for v in lista if v.modalidade == COMUM)
        if irrf_comum <= ri["dispensa_ate"]:
            irrf_comum = 0.0
        irrf_dia = ri["day_trade"] * sum(max(v.resultado, 0) for v in lista if v.modalidade == MESMO_DIA)
        m.irrf_estimado = irrf_comum + irrf_dia
        irrf_saldo += m.irrf_estimado
        m.irrf_usado = min(irrf_saldo, m.imposto)
        irrf_saldo -= m.irrf_usado

        devido = m.imposto - m.irrf_usado + acumulado
        if devido >= rd["minimo"]:
            m.darf, acumulado = round(devido, 2), 0.0
        else:
            m.darf, acumulado = 0.0, devido
        m.acumulado_proximo = acumulado
        meses.append(m)
    return meses


# ---------------------------------------------------------------- Declaração anual
@dataclass
class ItemBem:
    ticker: str
    classe: str
    quantidade_anterior: float
    custo_anterior: float
    quantidade: float
    custo: float


@dataclass
class ResumoExterior:
    """Ativos comprados direto lá fora: 15% ao ano sobre lucros e proventos (Lei 14.754/2023)."""
    lucro_vendas: float  # em reais, pelo câmbio de cada operação
    proventos_brutos: float  # em reais (câmbio de hoje, aproximado)
    retido_fora: float  # imposto retido no país de origem
    aliquota: float

    @property
    def base(self) -> float:
        return self.lucro_vendas + self.proventos_brutos

    @property
    def imposto_estimado(self) -> float:
        return max(self.base * self.aliquota - self.retido_fora, 0.0) if self.base > 0 else 0.0


@dataclass
class ResumoAnual:
    ano: int
    bens: list[ItemBem]
    dividendos: dict[str, float]
    rendimentos_fii: dict[str, float]
    jcp_liquido: dict[str, float]
    lucro_isento_acoes: float
    meses: list[MesIR]
    exterior: ResumoExterior | None = None

    @property
    def total_darf(self) -> float:
        return sum(m.darf for m in self.meses)


def resumo_anual(ano: int, operacoes: list[Operacao], classes: dict[str, str], recebidos, regras: dict) -> ResumoAnual:
    """Números que vão para a declaração do ano (bens, proventos e renda variável)."""
    fim, fim_anterior = date(ano, 12, 31), date(ano - 1, 12, 31)
    agora = calcular_posicoes(operacoes, ate=fim)
    antes = calcular_posicoes(operacoes, ate=fim_anterior)
    bens = []
    for t in sorted(set(agora) | set(antes)):
        a, p = antes.get(t), agora.get(t)
        qa, ca = (a.quantidade, a.custo_total) if a else (0.0, 0.0)
        q, c = (p.quantidade, p.custo_total) if p else (0.0, 0.0)
        if qa > EPS or q > EPS:
            bens.append(ItemBem(t, classes.get(t, ""), qa, a.custo_brl if a else 0.0, q, p.custo_brl if p else 0.0))
    dividendos, rendimentos, jcp = defaultdict(float), defaultdict(float), defaultdict(float)
    prov_fora_bruto = retido_fora = 0.0
    for r in recebidos:
        if r.data_referencia.year != ano:
            continue
        t = r.provento.ticker
        if classes.get(t) in CLASSES_EXTERIOR:
            prov_fora_bruto += r.valor_bruto
            retido_fora += r.imposto_retido
            continue
        if r.provento.tipo == JCP:
            jcp[t] += r.valor_liquido
        elif r.provento.tipo == RENDIMENTO or classes.get(t) == FII:
            rendimentos[t] += r.valor_liquido
        elif r.provento.tipo == DIVIDENDO:
            dividendos[t] += r.valor_liquido
    meses = [m for m in apurar(operacoes, classes, regras) if m.mes.startswith(str(ano))]
    exterior = None
    de_fora = [t for t in set(agora) | set(antes) if classes.get(t) in CLASSES_EXTERIOR]
    if de_fora:
        lucro = sum((agora[t].lucro_realizado_brl if t in agora else 0.0) - (antes[t].lucro_realizado_brl if t in antes else 0.0)
                    for t in de_fora)
        exterior = ResumoExterior(lucro, prov_fora_bruto, retido_fora, regras.get("exterior", {}).get("aliquota_anual", 0.15))
    return ResumoAnual(ano, bens, dict(dividendos), dict(rendimentos), dict(jcp),
                       sum(m.lucro_isento for m in meses), meses, exterior)
