"""Estruturas de dados do sistema."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Generic, TypeVar

# Classes de ativo
ACAO = "ACAO"
FII = "FII"
ETF = "ETF"
BDR = "BDR"
CLASSES = [ACAO, FII, ETF, BDR]
NOMES_CLASSES = {ACAO: "Ação", FII: "FII", ETF: "ETF", BDR: "BDR"}

# Tipos de operação
COMPRA = "COMPRA"
VENDA = "VENDA"
DESDOBRAMENTO = "DESDOBRAMENTO"
GRUPAMENTO = "GRUPAMENTO"
BONIFICACAO = "BONIFICACAO"
TIPOS_OPERACAO = [COMPRA, VENDA, DESDOBRAMENTO, GRUPAMENTO, BONIFICACAO]
NOMES_OPERACAO = {
    COMPRA: "Compra",
    VENDA: "Venda",
    DESDOBRAMENTO: "Desdobramento",
    GRUPAMENTO: "Grupamento",
    BONIFICACAO: "Bonificação",
}

# Tipos de provento
DIVIDENDO = "DIVIDENDO"
JCP = "JCP"
RENDIMENTO = "RENDIMENTO"
OUTRO = "OUTRO"
TIPOS_PROVENTO = [DIVIDENDO, JCP, RENDIMENTO, OUTRO]
NOMES_PROVENTO = {DIVIDENDO: "Dividendo", JCP: "JCP", RENDIMENTO: "Rendimento (FII)", OUTRO: "Outro"}

FONTE_MANUAL = "Manual"


@dataclass
class Ativo:
    ticker: str
    classe: str
    nome: str | None = None
    bolsa: str = "B3"
    moeda: str = "BRL"
    fuso: str = "America/Sao_Paulo"


@dataclass
class Operacao:
    data: date
    ticker: str
    tipo: str
    quantidade: float = 0.0
    preco: float = 0.0
    taxas: float = 0.0
    fator: float | None = None
    observacao: str | None = None
    id: int | None = None


@dataclass
class Provento:
    ticker: str
    tipo: str
    data_com: date
    valor_por_cota: float
    fonte: str
    data_ex: date | None = None
    data_pagamento: date | None = None
    moeda: str = "BRL"
    id: int | None = None

    @property
    def data_referencia(self) -> date:
        """Data usada para agrupar por mês: pagamento, ou data-ex, ou data-com."""
        return self.data_pagamento or self.data_ex or self.data_com


@dataclass
class Cotacao:
    ticker: str
    preco: float
    moeda: str
    fonte: str
    horario: datetime  # momento do preço, segundo a fonte (com fuso)
    variacao_dia: float | None = None  # em %
    fechamento_anterior: float | None = None
    volume: float | None = None
    nome: str | None = None


T = TypeVar("T")


@dataclass
class Resultado(Generic[T]):
    """Valor vindo de uma fonte de dados, sempre com origem e horário."""

    valor: T | None
    fonte: str | None = None
    atualizado_em: datetime | None = None
    aviso: str | None = None
    extras: dict[str, Any] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.valor is not None


def sugerir_classe(ticker: str) -> str:
    """Palpite de classe pelo código. Tickers terminados em 11 podem ser FII, ETF ou unit."""
    t = ticker.upper().strip()
    if t[-2:] in {"32", "33", "34", "35", "39"}:
        return BDR
    if t.endswith("11"):
        return FII
    return ACAO
