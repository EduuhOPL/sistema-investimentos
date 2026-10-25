"""Proventos recebidos: quem tinha o ativo na data-com recebe."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta

from .carteira import quantidade_em
from .impostos import imposto_retido_na_fonte
from .modelos import FONTE_MANUAL, Operacao, Provento

# Um provento manual "substitui" um automático do mesmo ativo com data-com até X dias de distância.
JANELA_DUPLICADO_DIAS = 5


@dataclass
class ProventoRecebido:
    provento: Provento
    quantidade: float
    valor_bruto: float
    imposto_retido: float

    @property
    def valor_liquido(self) -> float:
        return self.valor_bruto - self.imposto_retido

    @property
    def data_referencia(self) -> date:
        return self.provento.data_referencia

    @property
    def data_estimada(self) -> bool:
        """True quando a fonte não informou a data de pagamento."""
        return self.provento.data_pagamento is None


def consolidar(proventos: list[Provento]) -> list[Provento]:
    """Remove eventos automáticos que você já cadastrou à mão (o manual vale)."""
    manuais = defaultdict(list)
    for p in proventos:
        if p.fonte == FONTE_MANUAL:
            manuais[p.ticker].append(p.data_com)
    janela = timedelta(days=JANELA_DUPLICADO_DIAS)
    resultado = []
    for p in proventos:
        if p.fonte != FONTE_MANUAL and any(abs(p.data_com - d) <= janela for d in manuais[p.ticker]):
            continue
        resultado.append(p)
    return resultado


def calcular_recebidos(
    operacoes: list[Operacao], proventos: list[Provento], regras: dict, cambios: dict[str, float] | None = None,
) -> list[ProventoRecebido]:
    """Todos os proventos a que você teve direito (já pagos ou a receber), em reais.

    `cambios` = reais por unidade de cada moeda (ex.: {"USD": 5.4}); proventos de fora usam o câmbio de hoje.
    """
    cambios = {"BRL": 1.0, **(cambios or {})}
    por_ticker = defaultdict(list)
    for o in operacoes:
        por_ticker[o.ticker].append(o)
    recebidos = []
    for p in consolidar(proventos):
        ops = por_ticker.get(p.ticker)
        if not ops:
            continue
        qtd = quantidade_em(ops, p.ticker, p.data_com)
        if qtd <= 0:
            continue
        fx = cambios.get(p.moeda)
        if fx is None:  # sem câmbio, não dá para converter
            continue
        bruto = qtd * p.valor_por_cota * fx
        recebidos.append(ProventoRecebido(p, qtd, bruto, imposto_retido_na_fonte(p.tipo, bruto, regras, p.moeda)))
    return sorted(recebidos, key=lambda r: r.data_referencia, reverse=True)


def separar_pagos(recebidos: list[ProventoRecebido], hoje: date) -> tuple[list[ProventoRecebido], list[ProventoRecebido]]:
    """(já pagos, a receber). Sem data de pagamento, usa a data-ex como referência."""
    pagos = [r for r in recebidos if r.data_referencia <= hoje]
    futuros = [r for r in recebidos if r.data_referencia > hoje]
    return pagos, futuros


def total_liquido(recebidos: list[ProventoRecebido], desde: date | None = None, ate: date | None = None) -> float:
    return sum(
        r.valor_liquido
        for r in recebidos
        if (desde is None or r.data_referencia >= desde) and (ate is None or r.data_referencia <= ate)
    )


def por_mes(recebidos: list[ProventoRecebido]) -> dict[str, float]:
    """Valor líquido por mês (AAAA-MM), em ordem cronológica."""
    meses: dict[str, float] = defaultdict(float)
    for r in recebidos:
        meses[r.data_referencia.strftime("%Y-%m")] += r.valor_liquido
    return dict(sorted(meses.items()))
