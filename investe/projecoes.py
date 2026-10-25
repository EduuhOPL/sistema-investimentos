"""Projeção de renda passiva com base nos proventos dos últimos 12 meses.

Premissa central: os próximos 12 meses pagam o mesmo que os últimos 12.
Isso é uma estimativa, não uma promessa.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from .carteira import Posicao
from .impostos import imposto_retido_na_fonte
from .modelos import Provento

AVISO = "Estimativa com base em dados passados. Não é recomendação de investimento."


@dataclass
class ProjecaoAtivo:
    ticker: str
    classe: str
    quantidade: float
    preco_atual: float | None
    preco_medio: float
    por_cota_12m_bruto: float
    por_cota_12m_liquido: float
    pagamentos_12m: int
    cambio: float = 1.0  # reais por unidade da moeda do ativo (1 para ativos da B3)

    @property
    def renda_anual(self) -> float:
        """Em reais."""
        return self.quantidade * self.por_cota_12m_liquido * self.cambio

    @property
    def renda_mensal(self) -> float:
        return self.renda_anual / 12

    @property
    def valor_mercado(self) -> float | None:
        """Em reais."""
        return self.quantidade * self.preco_atual * self.cambio if self.preco_atual else None

    @property
    def dy_12m(self) -> float | None:
        """Dividend yield bruto dos últimos 12 meses sobre o preço atual, em %."""
        return self.por_cota_12m_bruto / self.preco_atual * 100 if self.preco_atual else None

    @property
    def yield_on_cost(self) -> float | None:
        """Proventos brutos de 12 meses sobre o seu preço médio, em %."""
        return self.por_cota_12m_bruto / self.preco_medio * 100 if self.preco_medio > 0 else None


def _data_evento(p: Provento) -> date:
    return p.data_ex or p.data_com


def por_cota_12m(proventos: list[Provento], ticker: str, hoje: date, regras: dict) -> tuple[float, float, int]:
    """(bruto, líquido, número de pagamentos) por cota nos 12 meses até hoje."""
    inicio = hoje - timedelta(days=365)
    bruto = liquido = 0.0
    n = 0
    for p in proventos:
        if p.ticker != ticker or not (inicio < _data_evento(p) <= hoje):
            continue
        bruto += p.valor_por_cota
        liquido += p.valor_por_cota - imposto_retido_na_fonte(p.tipo, p.valor_por_cota, regras, p.moeda)
        n += 1
    return bruto, liquido, n


def projetar(
    posicoes: dict[str, Posicao],
    classes: dict[str, str],
    precos: dict[str, float | None],
    proventos: list[Provento],
    regras: dict,
    hoje: date,
    cambios: dict[str, float] | None = None,
) -> list[ProjecaoAtivo]:
    cambios = cambios or {}
    resultado = []
    for ticker, pos in posicoes.items():
        if not pos.aberta:
            continue
        bruto, liquido, n = por_cota_12m(proventos, ticker, hoje, regras)
        resultado.append(
            ProjecaoAtivo(
                ticker=ticker, classe=classes.get(ticker, ""), quantidade=pos.quantidade,
                preco_atual=precos.get(ticker), preco_medio=pos.preco_medio,
                por_cota_12m_bruto=bruto, por_cota_12m_liquido=liquido, pagamentos_12m=n,
                cambio=cambios.get(ticker, 1.0),
            )
        )
    return sorted(resultado, key=lambda p: p.renda_anual, reverse=True)


@dataclass
class ResumoRenda:
    renda_anual: float
    valor_mercado: float
    ativos_sem_preco: list[str]

    @property
    def renda_mensal(self) -> float:
        return self.renda_anual / 12

    @property
    def rendimento_liquido_carteira(self) -> float | None:
        """Renda líquida anual sobre o valor de mercado, em %."""
        return self.renda_anual / self.valor_mercado * 100 if self.valor_mercado > 0 else None


def resumir(projecoes: list[ProjecaoAtivo]) -> ResumoRenda:
    com_preco = [p for p in projecoes if p.valor_mercado is not None]
    return ResumoRenda(
        renda_anual=sum(p.renda_anual for p in projecoes),
        valor_mercado=sum(p.valor_mercado for p in com_preco),
        ativos_sem_preco=[p.ticker for p in projecoes if p.valor_mercado is None],
    )


@dataclass
class Meta:
    renda_mensal_desejada: float
    rendimento_anual_pct: float
    capital_necessario: float
    valor_atual: float

    @property
    def falta(self) -> float:
        return max(self.capital_necessario - self.valor_atual, 0.0)

    @property
    def progresso_pct(self) -> float:
        return min(self.valor_atual / self.capital_necessario * 100, 100.0) if self.capital_necessario else 0.0


def calcular_meta(renda_mensal_desejada: float, rendimento_anual_pct: float, valor_atual: float) -> Meta:
    """Capital necessário para gerar a renda desejada a um dado rendimento anual líquido."""
    if rendimento_anual_pct <= 0:
        raise ValueError("O rendimento anual precisa ser maior que zero.")
    capital = renda_mensal_desejada * 12 / (rendimento_anual_pct / 100)
    return Meta(renda_mensal_desejada, rendimento_anual_pct, capital, valor_atual)
