"""Yahoo Finance via biblioteca yfinance — gratuito, mas NÃO oficial.

Usado para histórico de preços, proventos, fundamentos, eventos e como
segunda opção de cotação. Pode falhar ou mudar sem aviso; por isso tudo
passa pelo cache e pelo agregador.

Limitações conhecidas para a B3:
- O Yahoo informa a data-ex, não a data-com nem a data de pagamento.
- Não separa dividendo de JCP (o tipo pode ser corrigido na tela Proventos).
"""

from __future__ import annotations

from datetime import date, timezone

import pandas as pd

from ..modelos import DIVIDENDO, FII, RENDIMENTO, Cotacao, Provento
from .base import COLUNAS_HISTORICO, ErroFonte, Provedor, dia_util_anterior, simbolo_yahoo

FONTE_YAHOO = "Yahoo Finance"


class Yahoo(Provedor):
    nome = FONTE_YAHOO

    def __init__(self, modulo_yf=None):
        self._yf = modulo_yf

    @property
    def yf(self):
        if self._yf is None:
            import yfinance

            self._yf = yfinance
        return self._yf

    def _ticker(self, ticker: str, bolsa: str):
        return self.yf.Ticker(simbolo_yahoo(ticker, bolsa))

    @staticmethod
    def _moeda(t, bolsa: str) -> str:
        if bolsa in ("B3", "INDICE"):
            return "BRL"
        try:
            return t.fast_info["currency"] or "USD"
        except Exception:
            return "USD"

    def cotacao(self, ticker: str, bolsa: str = "B3") -> Cotacao:
        try:
            t = self._ticker(ticker, bolsa)
            h = t.history(period="5d", interval="1d", auto_adjust=False)
        except Exception as e:  # yfinance levanta vários tipos de erro
            raise ErroFonte(f"Yahoo: {e}") from e
        if h is None or h.empty or "Close" not in h:
            raise ErroFonte(f"Yahoo: sem cotação para {ticker}")
        h = h.dropna(subset=["Close"])
        if h.empty:
            raise ErroFonte(f"Yahoo: sem cotação para {ticker}")
        ultimo = float(h["Close"].iloc[-1])
        anterior = float(h["Close"].iloc[-2]) if len(h) > 1 else None
        horario = pd.Timestamp(h.index[-1]).to_pydatetime()
        if horario.tzinfo is None:
            horario = horario.replace(tzinfo=timezone.utc)
        return Cotacao(
            ticker=ticker.upper(),
            preco=ultimo,
            moeda=self._moeda(t, bolsa),
            fonte=FONTE_YAHOO,
            horario=horario,
            variacao_dia=((ultimo / anterior) - 1) * 100 if anterior else None,
            fechamento_anterior=anterior,
            volume=float(h["Volume"].iloc[-1]) if "Volume" in h else None,
        )

    def historico(self, ticker: str, bolsa: str, inicio: date) -> pd.DataFrame:
        try:
            h = self._ticker(ticker, bolsa).history(
                start=inicio.isoformat(), interval="1d", auto_adjust=False, actions=False
            )
        except Exception as e:
            raise ErroFonte(f"Yahoo: {e}") from e
        if h is None or h.empty:
            raise ErroFonte(f"Yahoo: sem histórico para {ticker}")
        return normalizar_historico_yahoo(h)

    def proventos(self, ticker: str, bolsa: str, classe: str, inicio: date) -> list[Provento]:
        try:
            t = self._ticker(ticker, bolsa)
            serie = t.dividends
        except Exception as e:
            raise ErroFonte(f"Yahoo: {e}") from e
        return converter_dividendos_yahoo(serie, ticker, classe, inicio, self._moeda(t, bolsa))

    def fundamentos(self, ticker: str, bolsa: str = "B3") -> dict:
        try:
            info = self._ticker(ticker, bolsa).info or {}
        except Exception as e:
            raise ErroFonte(f"Yahoo: {e}") from e
        if not info:
            raise ErroFonte(f"Yahoo: sem fundamentos para {ticker}")
        return converter_info_yahoo(info)

    def eventos(self, ticker: str, bolsa: str = "B3") -> list[dict]:
        try:
            splits = self._ticker(ticker, bolsa).splits
        except Exception as e:
            raise ErroFonte(f"Yahoo: {e}") from e
        eventos = []
        if splits is not None:
            for idx, fator in splits.items():
                if not fator:
                    continue
                d = pd.Timestamp(idx).date()
                if fator >= 1:
                    eventos.append({"data": d.isoformat(), "tipo": "DESDOBRAMENTO", "fator": float(fator)})
                else:
                    eventos.append({"data": d.isoformat(), "tipo": "GRUPAMENTO", "fator": round(1 / float(fator), 6)})
        return eventos


def normalizar_historico_yahoo(h: pd.DataFrame) -> pd.DataFrame:
    df = pd.DataFrame(
        {
            "data": [pd.Timestamp(i).date() for i in h.index],
            "abertura": h.get("Open"),
            "maxima": h.get("High"),
            "minima": h.get("Low"),
            "fechamento": h.get("Close"),
            "fechamento_ajustado": h["Adj Close"] if "Adj Close" in h else h.get("Close"),
            "volume": h.get("Volume"),
        }
    ).reset_index(drop=True)
    return df[COLUNAS_HISTORICO].dropna(subset=["fechamento"])


def converter_dividendos_yahoo(serie, ticker: str, classe: str, inicio: date, moeda: str) -> list[Provento]:
    if serie is None or len(serie) == 0:
        return []
    tipo = RENDIMENTO if classe == FII else DIVIDENDO
    resultado = []
    for idx, valor in serie.items():
        data_ex = pd.Timestamp(idx).date()
        if data_ex < inicio or not valor or valor <= 0:
            continue
        resultado.append(
            Provento(
                ticker=ticker.upper(),
                tipo=tipo,
                data_com=dia_util_anterior(data_ex),
                data_ex=data_ex,
                valor_por_cota=float(valor),
                fonte=FONTE_YAHOO,
                moeda=moeda,
            )
        )
    return resultado


def _pct(v):
    """Yahoo devolve frações (0,15 = 15%)."""
    try:
        return float(v) * 100 if v is not None else None
    except (TypeError, ValueError):
        return None


def _num(v):
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def converter_info_yahoo(info: dict) -> dict:
    return {
        "nome": info.get("longName") or info.get("shortName"),
        "setor": info.get("sector"),
        "pl": _num(info.get("trailingPE")),
        "pvp": _num(info.get("priceToBook")),
        "roe": _pct(info.get("returnOnEquity")),
        "margem_liquida": _pct(info.get("profitMargins")),
        "payout": _pct(info.get("payoutRatio")),
        "lpa": _num(info.get("trailingEps")),
        "vpa": _num(info.get("bookValue")),
        "valor_mercado": _num(info.get("marketCap")),
    }

