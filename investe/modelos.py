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
ACAO_EXT = "ACAO_EXT"
ETF_EXT = "ETF_EXT"
CLASSES = [ACAO, FII, ETF, BDR, ACAO_EXT, ETF_EXT]
CLASSES_EXTERIOR = {ACAO_EXT, ETF_EXT}
NOMES_CLASSES = {
    ACAO: "Ação", FII: "Fundo imobiliário", ETF: "Fundo de índice", BDR: "Ação de fora (BDR)",
    ACAO_EXT: "Ação dos EUA", ETF_EXT: "Fundo dos EUA (ETF)",
}

EXTERIOR = "EXTERIOR"  # bolsa de ativos negociados fora do Brasil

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
    # Reais por unidade da moeda do ativo no dia da operação (ex.: dólar a 5,40). Vazio = ativo em reais.
    cambio: float | None = None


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


def e_da_b3(ticker: str) -> bool:
    """Códigos da B3 têm 4 letras e 1 ou 2 números (PETR4, TAEE11, AAPL34). O resto é de fora (AAPL, VOO)."""
    import re

    return bool(re.fullmatch(r"[A-Z]{4}\d{1,2}F?", ticker.upper().strip()))


def sugerir_bolsa(ticker: str) -> str:
    return "B3" if e_da_b3(ticker) else EXTERIOR


def novo_ativo(ticker: str, classe: str | None = None, nome: str | None = None) -> "Ativo":
    """Cria o ativo com bolsa e moeda certas a partir do código."""
    t = ticker.upper().strip()
    if e_da_b3(t):
        return Ativo(t, classe or sugerir_classe(t), nome)
    return Ativo(t, classe or sugerir_classe(t), nome, bolsa=EXTERIOR, moeda="USD", fuso="America/New_York")


def sugerir_classe(ticker: str) -> str:
    """Palpite de classe pelo código. Tickers terminados em 11 podem ser FII, ETF ou unit."""
    t = ticker.upper().strip()
    if not e_da_b3(t):
        return ACAO_EXT
    if t[-2:] in {"32", "33", "34", "35", "39"}:
        return BDR
    if t.endswith("11"):
        return FII
    return ACAO
