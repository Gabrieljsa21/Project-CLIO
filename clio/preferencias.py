"""Preferências do usuário em `data/config.json`.

- `biblioteca`: pasta onde ficam as fotos (a última escolhida em "Escolher
  pasta"). O Takeout é extraído para `<biblioteca>/Google Fotos` e o celular
  sincroniza para `<biblioteca>/Celular`.
- `pasta_takeout`: onde os ZIPs do Google Takeout chegam ao serem baixados.
"""

import json
import threading
from pathlib import Path

from clio.config import PASTA_DADOS

ARQUIVO = PASTA_DADOS / "config.json"
_lock = threading.Lock()


def _pasta_downloads_padrao() -> str:
    # Neste PC os downloads vão para E:\Downloads; nos outros, a do Windows.
    for candidato in (Path("E:/Downloads"), Path.home() / "Downloads"):
        if candidato.is_dir():
            return str(candidato)
    return str(Path.home() / "Downloads")


def carregar() -> dict:
    with _lock:
        try:
            dados = json.loads(ARQUIVO.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            dados = {}
    dados.setdefault("biblioteca", None)
    dados.setdefault("pasta_takeout", _pasta_downloads_padrao())
    return dados


def salvar(**mudancas) -> dict:
    dados = carregar()
    dados.update(mudancas)
    with _lock:
        ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
        temporario = ARQUIVO.with_suffix(".tmp")
        temporario.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
        temporario.replace(ARQUIVO)
    return dados
