"""Banco Central do Brasil — API SGS (séries temporais). Oficial e gratuita."""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import requests

from .base import ErroFonte

URL_SGS = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados"

# Códigos das séries no SGS
SERIES = {
    "CDI": 12,     # CDI diário, % ao dia
    "SELIC": 11,   # Selic diária, % ao dia
    "IPCA": 433,   # IPCA mensal, % ao mês
    "IGPM": 189,   # IGP-M mensal, % ao mês
    "SELIC_META": 432,  # meta da Selic, % ao ano
    "CDI_ANUAL": 4389,  # CDI anualizado (base 252), % ao ano
    "IPCA_12M": 13522,  # IPCA acumulado em 12 meses, %
    "DOLAR_PTAX": 1,    # dólar PTAX venda, R$
    "EURO_PTAX": 21619,  # euro PTAX venda, R$
}

# O BCB limita consultas de séries diárias a janelas de até 10 anos; usamos 5.
JANELA_DIAS = 5 * 365


class BancoCentral:
    nome = "Banco Central (SGS)"

    def __init__(self, sessao: requests.Session | None = None, timeout: float = 20):
        self.sessao = sessao or requests.Session()
        self.timeout = timeout

    def serie(self, codigo: int, inicio: date, fim: date | None = None) -> pd.Series:
        """Série em % (índice = data). Vazia se não houver dados no período."""
        fim = fim or date.today()
        partes = []
        ini = inicio
        while ini <= fim:
            fim_parte = min(ini + timedelta(days=JANELA_DIAS), fim)
            partes.append(self._baixar(codigo, ini, fim_parte))
            ini = fim_parte + timedelta(days=1)
        partes = [p for p in partes if not p.empty]
        if not partes:
            return pd.Series(dtype=float)
        s = pd.concat(partes)
        return s[~s.index.duplicated()].sort_index()

    def _baixar(self, codigo: int, inicio: date, fim: date) -> pd.Series:
        params = {
            "formato": "json",
            "dataInicial": inicio.strftime("%d/%m/%Y"),
            "dataFinal": fim.strftime("%d/%m/%Y"),
        }
        try:
            r = self.sessao.get(URL_SGS.format(codigo=codigo), params=params, timeout=self.timeout)
        except requests.RequestException as e:
            raise ErroFonte(f"Banco Central inacessível: {e}") from e
        if r.status_code == 404:
            return pd.Series(dtype=float)
        if r.status_code != 200:
            raise ErroFonte(f"Banco Central respondeu {r.status_code}")
        try:
            dados = r.json()
        except ValueError as e:
            raise ErroFonte("Banco Central: resposta inválida") from e
        return interpretar_sgs(dados)


def interpretar_sgs(dados: list[dict]) -> pd.Series:
    if not dados:
        return pd.Series(dtype=float)
    datas = [pd.to_datetime(d["data"], format="%d/%m/%Y").date() for d in dados]
    valores = [float(str(d["valor"]).replace(",", ".")) for d in dados]
    return pd.Series(valores, index=datas, dtype=float)
