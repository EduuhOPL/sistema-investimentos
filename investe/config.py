"""Caminhos, tempos de cache e leitura das regras de imposto."""

from __future__ import annotations

import os
import tomllib
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

# Pasta onde ficam o banco e o log. Pode ser trocada pela variável INVESTE_DADOS.
# O modo demonstração usa outra pasta, para os dados fictícios nunca se misturarem aos seus.
_PASTA_PADRAO = "dados_demo" if os.environ.get("INVESTE_MODO_DEMO") == "1" else "dados_locais"
PASTA_DADOS = Path(os.environ.get("INVESTE_DADOS", RAIZ / _PASTA_PADRAO))
CAMINHO_BANCO = PASTA_DADOS / "investimentos.db"
CAMINHO_LOG = PASTA_DADOS / "fontes.log"
CAMINHO_IMPOSTOS = RAIZ / "config" / "impostos.toml"

FUSO = "America/Sao_Paulo"

# Por quanto tempo (em segundos) um dado salvo é considerado atual.
# Passado esse tempo, o sistema consulta a fonte de novo.
TTL = {
    "cotacao": 15 * 60,
    "historico": 6 * 60 * 60,
    "proventos": 12 * 60 * 60,
    "fundamentos": 24 * 60 * 60,
    "macro": 12 * 60 * 60,
    "eventos": 24 * 60 * 60,
}


def modo_demo() -> bool:
    """Modo demonstração: dados fictícios, sem internet. Só para conhecer a interface."""
    return os.environ.get("INVESTE_MODO_DEMO") == "1"


def carregar_regras_impostos(caminho: Path | None = None) -> dict:
    """Lê o arquivo de regras de imposto (TOML)."""
    caminho = caminho or CAMINHO_IMPOSTOS
    with open(caminho, "rb") as f:
        return tomllib.load(f)
