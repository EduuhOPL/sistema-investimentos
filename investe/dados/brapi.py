"""brapi.dev — cotações da B3.

No plano gratuito a cotação tem cerca de 15 minutos de atraso. Sem token,
só PETR4, VALE3, MGLU3 e ITUB4 respondem; com um token gratuito, os demais.
Dividendos e fundamentos da brapi ficam nos planos pagos, por isso aqui ela
é usada só para cotação.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd
import requests

from ..modelos import Cotacao
from .base import ErroFonte, Provedor, SemCobertura

URL_BASE = "https://brapi.dev/api"

# Ativos que a brapi responde sem token
SEM_TOKEN = {"PETR4", "VALE3", "MGLU3", "ITUB4"}


class Brapi(Provedor):
    nome = "brapi"

    def __init__(self, token: str | None = None, sessao: requests.Session | None = None, timeout: float = 10):
        self.token = (token or "").strip() or None
        self.sessao = sessao or requests.Session()
        self.timeout = timeout

    def _get(self, caminho: str, params: dict) -> dict:
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        try:
            r = self.sessao.get(f"{URL_BASE}{caminho}", params=params, headers=headers, timeout=self.timeout)
        except requests.RequestException as e:
            raise ErroFonte(f"brapi inacessível: {e}") from e
        if r.status_code == 429:
            raise ErroFonte("brapi: limite de requisições atingido")
        if r.status_code in (401, 403):
            raise ErroFonte("brapi: ativo exige token (gere um gratuito em brapi.dev e salve em Configurações)")
        if r.status_code != 200:
            raise ErroFonte(f"brapi respondeu {r.status_code}")
        try:
            return r.json()
        except ValueError as e:
            raise ErroFonte("brapi: resposta inválida") from e

    def cotacao(self, ticker: str, bolsa: str = "B3") -> Cotacao:
        ticker = ticker.upper()
        if bolsa != "B3":
            raise SemCobertura("brapi cobre só a B3")
        if not self.token and ticker not in SEM_TOKEN:
            raise SemCobertura("brapi sem token só responde PETR4, VALE3, MGLU3 e ITUB4")
        # Endpoint atual (v2); se falhar, tenta o formato antigo (v1).
        try:
            dados = self._get("/v2/stocks/quote", {"symbols": ticker})
        except ErroFonte:
            dados = self._get(f"/quote/{ticker}", {})
        return interpretar_cotacao(dados, ticker)

    def lista_mercado(self, tipo: str, limite: int) -> pd.DataFrame:
        """Lista do mercado ordenada por volume (não exige token). tipo: 'stock' ou 'fund'."""
        dados = self._get(
            "/quote/list", {"type": tipo, "sortBy": "volume", "sortOrder": "desc", "limit": limite}
        )
        return interpretar_lista(dados)


def interpretar_cotacao(dados: dict, ticker: str) -> Cotacao:
    """Lê a resposta da brapi nos formatos v2 (results[].data) e v1 (results[])."""
    resultados = dados.get("results") or []
    if not resultados:
        raise ErroFonte(f"brapi: sem resultado para {ticker}")
    item = resultados[0]
    d = item.get("data") if isinstance(item.get("data"), dict) else item
    preco = d.get("regularMarketPrice")
    if preco is None:
        raise ErroFonte(f"brapi: {ticker} sem preço")
    horario = _ler_horario(d.get("regularMarketTime"))
    return Cotacao(
        ticker=ticker,
        preco=float(preco),
        moeda=d.get("currency") or "BRL",
        fonte="brapi",
        horario=horario,
        variacao_dia=_float(d.get("regularMarketChangePercent")),
        fechamento_anterior=_float(d.get("regularMarketPreviousClose")),
        volume=_float(d.get("regularMarketVolume")),
        nome=d.get("longName") or d.get("shortName"),
    )


def _ler_horario(valor) -> datetime:
    if isinstance(valor, (int, float)):
        return datetime.fromtimestamp(valor, tz=timezone.utc)
    if isinstance(valor, str) and valor:
        try:
            return datetime.fromisoformat(valor.replace("Z", "+00:00"))
        except ValueError:
            pass
    return datetime.now(timezone.utc)


def _float(v) -> float | None:
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def interpretar_lista(dados: dict) -> pd.DataFrame:
    itens = dados.get("stocks") or []
    linhas = [
        {
            "ticker": i.get("stock"), "nome": i.get("name"), "preco": _float(i.get("close")),
            "variacao": _float(i.get("change")), "volume": _float(i.get("volume")), "setor": i.get("sector"),
        }
        for i in itens
        if i.get("stock")
    ]
    if not linhas:
        raise ErroFonte("brapi: lista do mercado vazia")
    return pd.DataFrame(linhas)
