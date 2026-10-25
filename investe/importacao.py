"""Importação de operações a partir de planilhas (B3, corretoras ou modelo próprio).

O leitor é flexível: reconhece as colunas pelo nome (com ou sem acento, em várias
grafias) e aceita CSV ou Excel. Linhas que não dá para entender são listadas
com o motivo, nunca importadas pela metade.
"""

from __future__ import annotations

import io
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime

import pandas as pd

from .modelos import COMPRA, VENDA, Operacao

SINONIMOS = {
    "data": ["data do negocio", "data negocio", "data do pregao", "data pregao", "data da operacao", "data operacao",
             "data", "dt", "dia"],
    "tipo": ["tipo de movimentacao", "tipo movimentacao", "compra/venda", "c/v", "cv", "tipo de operacao",
             "tipo operacao", "operacao", "natureza", "tipo", "movimentacao", "lado"],
    "ticker": ["codigo de negociacao", "codigo negociacao", "codigo do ativo", "codigo", "ticker", "ativo", "papel",
               "produto", "titulo", "simbolo", "instrumento"],
    "quantidade": ["quantidade", "qtd", "qtde", "quant", "qtd."],
    "preco": ["preco", "preco unitario", "preco medio", "valor unitario", "preco/ajuste", "cotacao", "preco (r$)"],
    "valor": ["valor", "valor total", "valor da operacao", "valor operacao", "total", "valor liquido"],
    "taxas": ["taxas", "custos", "corretagem", "emolumentos", "taxa", "despesas"],
    "mercado": ["mercado", "tipo de mercado"],
    "cambio": ["cambio", "dolar", "cotacao do dolar", "taxa de cambio"],
}
MERCADOS_ACEITOS = ("vista", "fracionario")  # opções, termo e futuro ficam de fora


def _vazio(v) -> bool:
    return v is None or (isinstance(v, float) and pd.isna(v)) or str(v).strip() in ("", "-", "nan", "NaT")


def _norm(texto) -> str:
    t = unicodedata.normalize("NFD", str(texto).strip().lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", t)


def detectar_colunas(colunas) -> dict[str, str]:
    """{campo: nome da coluna no arquivo}. Primeiro nomes exatos, depois nomes que começam igual."""
    normalizadas = {_norm(c): c for c in colunas}
    achadas: dict[str, str] = {}
    usadas: set[str] = set()
    for exato in (True, False):
        for campo, nomes in SINONIMOS.items():
            if campo in achadas:
                continue
            for n in nomes:
                for cn, original in normalizadas.items():
                    if original in usadas:
                        continue
                    if (cn == n) if exato else cn.startswith(n):
                        achadas[campo] = original
                        usadas.add(original)
                        break
                if campo in achadas:
                    break
    return achadas


def numero(v) -> float | None:
    """'R$ 1.234,56' → 1234.56 · '1234.56' → 1234.56 · 12 → 12.0 · '' → None"""
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    t = re.sub(r"[^\d,.\-]", "", str(v))
    if not t or t in "-.,":
        return None
    if "," in t and "." in t:
        t = t.replace(".", "").replace(",", ".") if t.rfind(",") > t.rfind(".") else t.replace(",", "")
    elif "," in t:
        t = t.replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return None


def data_de(v) -> date | None:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    t = str(v).strip()[:10]
    for formato in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(t, formato).date()
        except ValueError:
            continue
    return None


def tipo_de(v) -> str | None:
    if _vazio(v):
        return None
    t = _norm(v)
    if t in ("c", "compra") or t.startswith("compra") or t.startswith("credito"):
        return COMPRA
    if t in ("v", "venda") or t.startswith("venda") or t.startswith("debito"):
        return VENDA
    return None


def ticker_de(v) -> str | None:
    """'PETR4 - PETROLEO BRASILEIRO' → 'PETR4'; 'PETR4F' (fracionário) → 'PETR4'."""
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    t = str(v).strip().upper().split(" - ")[0].split()[0] if str(v).strip() else ""
    if re.fullmatch(r"[A-Z]{4}\d{1,2}F", t):
        t = t[:-1]
    return t or None


def ler_arquivo(nome: str, conteudo: bytes) -> pd.DataFrame:
    """CSV (vírgula ou ponto e vírgula, UTF-8 ou Latin-1) ou Excel."""
    if nome.lower().endswith((".xlsx", ".xls")):
        return pd.read_excel(io.BytesIO(conteudo), dtype=object)
    for codificacao in ("utf-8-sig", "latin-1"):
        try:
            texto = conteudo.decode(codificacao)
            break
        except UnicodeDecodeError:
            continue
    separador = ";" if texto.splitlines()[0].count(";") >= texto.splitlines()[0].count(",") else ","
    return pd.read_csv(io.StringIO(texto), sep=separador, dtype=str, keep_default_na=False)


@dataclass
class Leitura:
    operacoes: list[Operacao] = field(default_factory=list)
    ignoradas: list[tuple[int, str]] = field(default_factory=list)  # (linha da planilha, motivo)
    colunas: dict[str, str] = field(default_factory=dict)


def interpretar(df: pd.DataFrame) -> Leitura:
    col = detectar_colunas(df.columns)
    faltando = [c for c in ("data", "tipo", "ticker", "quantidade") if c not in col]
    if "preco" not in col and "valor" not in col:
        faltando.append("preço ou valor")
    if faltando:
        nomes = {"data": "data", "tipo": "compra/venda", "ticker": "código do ativo", "quantidade": "quantidade"}
        raise ValueError("Não encontrei as colunas: " + ", ".join(nomes.get(f, f) for f in faltando) + ".")
    leitura = Leitura(colunas=col)
    for i, linha in enumerate(df.to_dict(orient="records"), start=2):
        d = data_de(linha.get(col["data"]))
        tipo = tipo_de(linha.get(col["tipo"]))
        ticker = ticker_de(linha.get(col["ticker"]))
        qtd = numero(linha.get(col["quantidade"]))
        preco = numero(linha.get(col["preco"])) if "preco" in col else None
        if (preco is None or preco == 0) and "valor" in col and qtd:
            total = numero(linha.get(col["valor"]))
            preco = abs(total) / abs(qtd) if total else None
        taxas = numero(linha.get(col["taxas"])) if "taxas" in col else None
        cambio = numero(linha.get(col["cambio"])) if "cambio" in col else None
        if not (d or tipo or qtd):
            continue  # linha vazia ou de total
        bruto_mercado = linha.get(col["mercado"]) if "mercado" in col else None
        mercado = "" if _vazio(bruto_mercado) else _norm(bruto_mercado)
        if mercado and not any(m in mercado for m in MERCADOS_ACEITOS):
            leitura.ignoradas.append((i, f"mercado \"{bruto_mercado}\" (só à vista e fracionário)"))
            continue
        motivo = (
            "data inválida" if not d else
            "não diz se é compra ou venda" if not tipo else
            "sem código do ativo" if not ticker else
            "quantidade inválida" if not qtd else
            "sem preço" if not preco else None
        )
        if motivo:
            leitura.ignoradas.append((i, motivo))
            continue
        leitura.operacoes.append(Operacao(d, ticker, tipo, abs(qtd), preco, abs(taxas or 0.0), cambio=cambio))
    return leitura


def _chave(o: Operacao) -> tuple:
    return (o.data, o.ticker, o.tipo, round(o.quantidade, 6), round(o.preco, 4))


def separar_duplicadas(novas: list[Operacao], existentes: list[Operacao]) -> tuple[list[Operacao], list[Operacao]]:
    """(realmente novas, já cadastradas). Conta repetições: duas compras iguais no mesmo dia são válidas."""
    restantes = Counter(_chave(o) for o in existentes)
    ineditas, repetidas = [], []
    for o in novas:
        k = _chave(o)
        if restantes[k] > 0:
            restantes[k] -= 1
            repetidas.append(o)
        else:
            ineditas.append(o)
    return ineditas, repetidas
