"""Fonte FICTÍCIA para o modo demonstração e para os testes.

Gera preços e proventos inventados, sempre iguais para o mesmo ativo.
Nunca é usada no modo normal.
"""

from __future__ import annotations

import math
import zlib
from datetime import date, datetime, timedelta, timezone

import pandas as pd

from ..modelos import DIVIDENDO, FII, JCP, RENDIMENTO, Cotacao, Provento
from .base import COLUNAS_HISTORICO, ErroFonte, Provedor, dia_util_anterior

FONTE_EXEMPLO = "Exemplo (fictício)"

PRECOS_BASE = {
    "USDBRL=X": 5.4, "EURBRL=X": 5.9, "AAPL": 190.0, "VOO": 480.0, "O": 55.0,
    "PETR4": 37.0, "VALE3": 58.0, "ITUB4": 36.0, "BBAS3": 25.0, "TAEE11": 36.0, "WEGE3": 44.0,
    "HGLG11": 158.0, "MXRF11": 9.6, "KNRI11": 140.0, "BOVA11": 125.0, "IVVB11": 360.0,
    "IBOV": 130000.0, "AAPL34": 60.0,
}


def _semente(ticker: str) -> int:
    return zlib.crc32(ticker.encode())


def preco_em(ticker: str, d: date) -> float:
    base = PRECOS_BASE.get(ticker.upper(), 20.0 + _semente(ticker) % 80)
    s = _semente(ticker)
    dias = (d - date(2020, 1, 1)).days
    tendencia = 1 + 0.00015 * dias
    onda = 1 + 0.08 * math.sin(dias / (30 + s % 40)) + 0.03 * math.sin(dias / 7.3 + s % 5)
    return round(base * tendencia * onda / (1 + 0.00015 * 2100), 2)


class Exemplo(Provedor):
    nome = FONTE_EXEMPLO

    def __init__(self, hoje: date | None = None, falhar: bool = False):
        self.hoje = hoje or date.today()
        self.falhar = falhar

    def _checar(self):
        if self.falhar:
            raise ErroFonte("fonte de exemplo configurada para falhar")

    def cotacao(self, ticker: str, bolsa: str = "B3") -> Cotacao:
        self._checar()
        hoje = self.hoje
        while hoje.weekday() >= 5:
            hoje -= timedelta(days=1)
        preco = preco_em(ticker, hoje)
        anterior = preco_em(ticker, dia_util_anterior(hoje))
        return Cotacao(
            ticker=ticker.upper(), preco=preco, moeda="USD" if bolsa == "EXTERIOR" else "BRL", fonte=self.nome,
            horario=datetime(hoje.year, hoje.month, hoje.day, 20, 0, tzinfo=timezone.utc),
            variacao_dia=(preco / anterior - 1) * 100, fechamento_anterior=anterior,
            volume=1_000_000.0, nome=f"{ticker.upper()} (fictício)",
        )

    def historico(self, ticker: str, bolsa: str, inicio: date) -> pd.DataFrame:
        self._checar()
        dias = pd.bdate_range(inicio, self.hoje)
        fech = [preco_em(ticker, d.date()) for d in dias]
        return pd.DataFrame(
            {
                "data": [d.date() for d in dias], "abertura": fech, "maxima": [f * 1.01 for f in fech],
                "minima": [f * 0.99 for f in fech], "fechamento": fech, "fechamento_ajustado": fech,
                "volume": [1_000_000.0] * len(fech),
            }
        )[COLUNAS_HISTORICO]

    def proventos(self, ticker: str, bolsa: str, classe: str, inicio: date) -> list[Provento]:
        self._checar()
        t = ticker.upper()
        if t in {"IBOV", "BOVA11", "IVVB11"}:
            return []
        resultado = []
        d = date(inicio.year, inicio.month, 1)
        while d <= self.hoje:
            mensal = classe == FII
            trimestral = d.month in (3, 6, 9, 12)
            if mensal or trimestral:
                data_ex = d + timedelta(days=14)
                while data_ex.weekday() >= 5:
                    data_ex += timedelta(days=1)
                if inicio <= data_ex <= self.hoje + timedelta(days=20):
                    preco = preco_em(t, data_ex)
                    if mensal:
                        tipo, valor = RENDIMENTO, round(preco * 0.0085, 4)
                    else:
                        tipo = JCP if d.month == 12 else DIVIDENDO
                        valor = round(preco * 0.018, 4)
                    resultado.append(
                        Provento(
                            ticker=t, tipo=tipo, data_com=dia_util_anterior(data_ex), data_ex=data_ex,
                            data_pagamento=data_ex + timedelta(days=10), valor_por_cota=valor, fonte=self.nome,
                            moeda="USD" if bolsa == "EXTERIOR" else "BRL",
                        )
                    )
            d = (d.replace(day=28) + timedelta(days=4)).replace(day=1)
        return resultado

    def fundamentos(self, ticker: str, bolsa: str = "B3") -> dict:
        self._checar()
        s = _semente(ticker)
        return {
            "nome": f"{ticker.upper()} (fictício)", "setor": "Exemplo",
            "pl": 4 + s % 20, "pvp": round(0.6 + (s % 30) / 10, 2), "roe": 5 + s % 25,
            "margem_liquida": 3 + s % 30, "payout": 25 + s % 60, "lpa": None, "vpa": None, "valor_mercado": None,
        }

    def eventos(self, ticker: str, bolsa: str = "B3") -> list[dict]:
        self._checar()
        return []

    def lista_mercado(self, tipo: str, limite: int) -> pd.DataFrame:
        self._checar()
        nomes = [t for t in PRECOS_BASE if t not in {"IBOV", "AAPL34"}]
        nomes = [t for t in nomes if (t.endswith("11") and t not in {"TAEE11"}) == (tipo == "fund")]
        extras = [f"EXMP{i}{'11' if tipo == 'fund' else '3'}" for i in range(1, 9)]
        linhas = []
        for t in (nomes + extras)[:limite]:
            c = self.cotacao(t)
            linhas.append({"ticker": t, "nome": f"{t} (fictício)", "preco": c.preco, "variacao": c.variacao_dia,
                           "volume": 1e6 + _semente(t) % 9e6, "setor": "Exemplo"})
        return pd.DataFrame(linhas)

    def titulos(self) -> pd.DataFrame:
        self._checar()
        base = self.hoje
        linhas = [
            ("Tesouro Selic", date(base.year + 3, 3, 1), 0.08, 16500.0),
            ("Tesouro Prefixado", date(base.year + 4, 1, 1), 13.2, 680.0),
            ("Tesouro IPCA+", date(base.year + 9, 5, 15), 7.1, 2300.0),
            ("Tesouro IPCA+ com Juros Semestrais", date(base.year + 14, 8, 15), 6.9, 4200.0),
        ]
        return pd.DataFrame(
            [{"tipo": t, "vencimento": v, "data_base": base, "taxa_compra": tx, "preco_compra": pu} for t, v, tx, pu in linhas]
        )

    # Séries macro fictícias (mesmo formato da API do Banco Central)
    def serie(self, codigo: int, inicio: date, fim: date | None = None) -> pd.Series:
        self._checar()
        fim = fim or self.hoje
        if codigo in (12, 11):  # CDI/Selic diários
            dias = pd.bdate_range(inicio, fim)
            return pd.Series([0.0415] * len(dias), index=[d.date() for d in dias], dtype=float)
        valores_fixos = {432: 10.75, 4389: 10.65, 13522: 4.4, 1: 5.42, 21619: 5.9}
        if codigo == 189:  # IGP-M mensal
            meses = pd.date_range(date(inicio.year, inicio.month, 1), fim, freq="MS")
            return pd.Series([0.3] * len(meses), index=[m.date() for m in meses], dtype=float)
        if codigo in valores_fixos:
            dias = pd.bdate_range(inicio, fim)
            return pd.Series([valores_fixos[codigo]] * len(dias), index=[d.date() for d in dias], dtype=float)
        meses = pd.date_range(date(inicio.year, inicio.month, 1), fim, freq="MS")
        return pd.Series([0.38] * len(meses), index=[m.date() for m in meses], dtype=float)
