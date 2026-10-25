"""Comparação com CDI, IPCA e Ibovespa.

Pergunta respondida: "quanto eu teria hoje se cada aporte, venda e provento
tivesse acontecido, nas mesmas datas, num investimento que rende o CDI
(ou o IPCA, ou o Ibovespa)?". Assim os aportes ao longo do tempo não
distorcem a comparação.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import pandas as pd

from .modelos import COMPRA, VENDA, Operacao
from .proventos import ProventoRecebido


def fluxos_de_caixa(operacoes: list[Operacao], recebidos: list[ProventoRecebido], hoje: date) -> list[tuple[date, float]]:
    """Aportes (+) e retiradas (−): compras, vendas e proventos já pagos."""
    fluxos = []
    for o in operacoes:
        fx = o.cambio or 1.0  # em reais, pelo câmbio do dia da operação
        if o.tipo == COMPRA:
            fluxos.append((o.data, (o.quantidade * o.preco + o.taxas) * fx))
        elif o.tipo == VENDA:
            fluxos.append((o.data, -(o.quantidade * o.preco - o.taxas) * fx))
    for r in recebidos:
        if r.data_referencia <= hoje:
            fluxos.append((r.data_referencia, -r.valor_liquido))
    return sorted(fluxos)


def _como_datas(s: pd.Series) -> pd.Series:
    s = s.copy()
    s.index = pd.to_datetime(list(s.index))
    return s.sort_index()


def indice_diario(taxas_pct_dia: pd.Series) -> pd.Series:
    """CDI/Selic: índice acumulado, com o rendimento do próprio dia já incluído."""
    return _como_datas((1 + taxas_pct_dia / 100).cumprod())


def indice_mensal(taxas_pct_mes: pd.Series) -> pd.Series:
    """IPCA/IGP-M: índice acumulado, marcado no fim de cada mês (aproximação mensal)."""
    s = _como_datas((1 + taxas_pct_mes / 100).cumprod())
    s.index = s.index + pd.offsets.MonthEnd(0)
    return s


def indice_precos(historico: pd.DataFrame) -> pd.Series:
    """Ibovespa (ou outro ativo): fechamento diário."""
    s = pd.Series(historico["fechamento"].values, index=historico["data"])
    return _como_datas(s.dropna())


def valor_replicado(fluxos: list[tuple[date, float]], indice: pd.Series) -> float:
    """Valor hoje dos mesmos fluxos aplicados no índice."""
    if indice.empty:
        raise ValueError("índice vazio")
    final = float(indice.iloc[-1])
    primeiro = float(indice.iloc[0])
    total = 0.0
    for d, v in fluxos:
        base = indice.asof(pd.Timestamp(d))
        base = primeiro if pd.isna(base) else float(base)
        total += v * final / base
    return total


@dataclass
class LinhaComparacao:
    nome: str
    valor_hoje: float
    diferenca_vs_carteira: float  # positivo = carteira ganhou


def comparar(valor_carteira: float, fluxos: list[tuple[date, float]], indices: dict[str, pd.Series]) -> list[LinhaComparacao]:
    linhas = []
    for nome, indice in indices.items():
        replica = valor_replicado(fluxos, indice)
        linhas.append(LinhaComparacao(nome, replica, valor_carteira - replica))
    return linhas
