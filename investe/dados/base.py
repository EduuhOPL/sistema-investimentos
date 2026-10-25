"""Interface comum das fontes de dados.

Cada fonte implementa só o que sabe fazer; o resto levanta ErroFonte e o
agregador tenta a próxima fonte da lista.
"""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from ..modelos import Cotacao, Provento

COLUNAS_HISTORICO = ["data", "abertura", "maxima", "minima", "fechamento", "fechamento_ajustado", "volume"]

# Símbolos especiais de índices
INDICES_YAHOO = {"IBOV": "^BVSP", "IFIX": "IFIX.SA", "USDBRL": "BRL=X"}


class ErroFonte(Exception):
    """A fonte não conseguiu entregar o dado (fora do ar, sem cobertura, limite, etc.)."""


class SemCobertura(ErroFonte):
    """A fonte nem tenta: o ativo está fora do que ela cobre. Não é falha."""


class Provedor:
    nome = "fonte"

    def cotacao(self, ticker: str, bolsa: str = "B3") -> Cotacao:
        raise ErroFonte(f"{self.nome} não fornece cotação")

    def historico(self, ticker: str, bolsa: str, inicio: date) -> pd.DataFrame:
        raise ErroFonte(f"{self.nome} não fornece histórico")

    def proventos(self, ticker: str, bolsa: str, classe: str, inicio: date) -> list[Provento]:
        raise ErroFonte(f"{self.nome} não fornece proventos")

    def fundamentos(self, ticker: str, bolsa: str = "B3") -> dict:
        raise ErroFonte(f"{self.nome} não fornece fundamentos")

    def eventos(self, ticker: str, bolsa: str = "B3") -> list[dict]:
        """Desdobramentos e grupamentos registrados pela fonte."""
        raise ErroFonte(f"{self.nome} não fornece eventos")

    def lista_mercado(self, tipo: str, limite: int) -> pd.DataFrame:
        """Ativos mais negociados do dia (colunas: ticker, nome, preco, variacao, volume, setor)."""
        raise ErroFonte(f"{self.nome} não fornece a lista do mercado")


def simbolo_yahoo(ticker: str, bolsa: str = "B3") -> str:
    """Converte o código do ativo para o formato do Yahoo Finance."""
    t = ticker.upper().strip()
    if t in INDICES_YAHOO:
        return INDICES_YAHOO[t]
    if t.startswith("^") or bolsa != "B3":
        return t
    return f"{t}.SA"


def dia_util_anterior(d: date) -> date:
    """Dia útil anterior (ignora feriados — irrelevante aqui, pois não há negócios em feriados)."""
    anterior = d - timedelta(days=1)
    while anterior.weekday() >= 5:
        anterior -= timedelta(days=1)
    return anterior
