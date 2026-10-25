"""Log simples das fontes de dados (arquivo fontes.log)."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

NOME_LOG = "investe.fontes"


def obter_log() -> logging.Logger:
    return logging.getLogger(NOME_LOG)


def configurar_log(caminho: Path) -> logging.Logger:
    log = obter_log()
    caminho = Path(caminho)
    ja_configurado = any(
        isinstance(h, RotatingFileHandler) and Path(h.baseFilename) == caminho.resolve() for h in log.handlers
    )
    if not ja_configurado:
        caminho.parent.mkdir(parents=True, exist_ok=True)
        h = RotatingFileHandler(caminho, maxBytes=500_000, backupCount=2, encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        log.addHandler(h)
    log.setLevel(logging.INFO)
    return log


def ultimas_linhas(caminho: Path, n: int = 100) -> list[str]:
    caminho = Path(caminho)
    if not caminho.exists():
        return []
    with open(caminho, encoding="utf-8", errors="replace") as f:
        return f.readlines()[-n:]
