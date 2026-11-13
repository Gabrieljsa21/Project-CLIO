"""Ponto de entrada: `uv run clio` (abre o navegador) ou `pythonw -m clio.main --sem-navegador`."""

import logging
import sys
import threading
import webbrowser

import uvicorn

from clio.api import criar_app
from clio.config import HOST, PORTA, RAIZ


class _Duplicador:
    """Escreve no console (se houver) e no arquivo de log ao mesmo tempo."""

    def __init__(self, *destinos):
        self.destinos = [d for d in destinos if d is not None]

    def write(self, texto: str) -> int:
        for destino in self.destinos:
            try:
                destino.write(texto)
            except (OSError, ValueError):
                pass
        return len(texto)

    def flush(self) -> None:
        for destino in self.destinos:
            try:
                destino.flush()
            except (OSError, ValueError):
                pass

    def isatty(self) -> bool:
        return False


def _garantir_saida() -> None:
    """Saída também em `logs/clio.log`: com `pythonw` não há console."""
    pasta = RAIZ / "logs"
    pasta.mkdir(exist_ok=True)
    arquivo = open(pasta / "clio.log", "a", encoding="utf-8", buffering=1)  # noqa: SIM115
    sys.stdout = _Duplicador(sys.stdout, arquivo)
    sys.stderr = _Duplicador(sys.stderr, arquivo)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s",
                        stream=sys.stderr)


def main() -> None:
    _garantir_saida()
    app = criar_app()
    if "--sem-navegador" not in sys.argv:
        threading.Timer(1.2, lambda: webbrowser.open(f"http://127.0.0.1:{PORTA}/app/")).start()
    uvicorn.run(app, host=HOST, port=PORTA, log_level="warning")


if __name__ == "__main__":
    main()
