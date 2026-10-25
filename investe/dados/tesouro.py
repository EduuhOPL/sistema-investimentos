"""Tesouro Direto — taxas e preços dos títulos públicos (Tesouro Transparente, dados abertos).

O arquivo oficial traz o histórico completo (vários MB); usamos só o dia mais recente.
"""

from __future__ import annotations

import io

import pandas as pd
import requests

from .base import ErroFonte

URL_CSV = (
    "https://www.tesourotransparente.gov.br/ckan/dataset/df56aa42-484a-4a59-8184-7676580c81e3/"
    "resource/796d2059-14e9-44e3-80c9-2d9e30b405c1/download/PrecoTaxaTesouroDireto.csv"
)


class TesouroDireto:
    nome = "Tesouro Transparente"

    def __init__(self, sessao: requests.Session | None = None, timeout: float = 60):
        self.sessao = sessao or requests.Session()
        self.timeout = timeout

    def titulos(self) -> pd.DataFrame:
        try:
            r = self.sessao.get(URL_CSV, timeout=self.timeout)
        except requests.RequestException as e:
            raise ErroFonte(f"Tesouro inacessível: {e}") from e
        if r.status_code != 200:
            raise ErroFonte(f"Tesouro respondeu {r.status_code}")
        return interpretar_csv(r.content)


def interpretar_csv(conteudo: bytes) -> pd.DataFrame:
    """Colunas: tipo, vencimento, data_base, taxa_compra (% a.a.), preco_compra (R$)."""
    try:
        df = pd.read_csv(io.BytesIO(conteudo), sep=";", decimal=",", encoding="latin-1")
    except Exception as e:
        raise ErroFonte(f"Tesouro: arquivo inválido ({type(e).__name__})") from e
    renomear = {
        "Tipo Titulo": "tipo", "Data Vencimento": "vencimento", "Data Base": "data_base",
        "Taxa Compra Manha": "taxa_compra", "PU Compra Manha": "preco_compra",
    }
    if not set(renomear) <= set(df.columns):
        raise ErroFonte("Tesouro: formato do arquivo mudou")
    df = df[list(renomear)].rename(columns=renomear)
    df["vencimento"] = pd.to_datetime(df["vencimento"], format="%d/%m/%Y", errors="coerce")
    df["data_base"] = pd.to_datetime(df["data_base"], format="%d/%m/%Y", errors="coerce")
    df = df.dropna(subset=["data_base", "vencimento"])
    if df.empty:
        raise ErroFonte("Tesouro: arquivo vazio")
    ultimo = df[df["data_base"] == df["data_base"].max()].copy()
    ultimo = ultimo[ultimo["vencimento"] > ultimo["data_base"]]
    ultimo["vencimento"] = ultimo["vencimento"].dt.date
    ultimo["data_base"] = ultimo["data_base"].dt.date
    return ultimo.sort_values(["tipo", "vencimento"]).reset_index(drop=True)


def nome_simples(tipo: str) -> str:
    """'Tesouro IPCA+ com Juros Semestrais' → nome curto e familiar."""
    t = tipo.lower()
    if "selic" in t:
        return "Tesouro Selic"
    if "renda+" in t or "renda +" in t:
        return "Tesouro RendA+ (aposentadoria)"
    if "educa" in t:
        return "Tesouro Educa+"
    if "igpm" in t or "igp-m" in t:
        return "Tesouro IGP-M+"
    if "ipca" in t:
        return "Tesouro IPCA+" + (" (paga juros a cada 6 meses)" if "semestr" in t else "")
    if "prefixado" in t:
        return "Tesouro Prefixado" + (" (paga juros a cada 6 meses)" if "semestr" in t else "")
    return tipo
