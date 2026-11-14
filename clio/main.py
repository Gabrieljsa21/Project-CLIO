"""Ponto de entrada.

- `uv run clio` / `pythonw -m clio.main`: janela própria do Windows (WebView2,
  o motor do Edge, via pywebview). Fechar a janela encerra a CLIO.
- `--navegador`: só o servidor, com a página aberta no navegador padrão.
- `--sem-janela`: só o servidor (testes, integração).
- `--vigiar`: importa ZIPs novos do Takeout, analisa o que mudou na biblioteca,
  escreve o resumo em JSON na saída e sai. Com a CLIO aberta, pede a ela.
"""

import ctypes
import json
import logging
import sys
import threading
import time
import webbrowser

import httpx
import uvicorn

from clio.api import criar_app
from clio.config import HOST, PASTA_DADOS, PASTA_WEB, PORTA, RAIZ

URL = f"http://127.0.0.1:{PORTA}/app/"
ID_APP_WINDOWS = "Nordware.Clio"   # agrupa a janela na barra de tarefas com ícone próprio

# Tela enquanto o servidor sobe (Doherty: a janela aparece na hora).
_CARREGANDO = """<!doctype html><html><body style="margin:0;height:100vh;display:flex;align-items:center;
justify-content:center;background:#0d0d0f;color:#8f8d8a;font:15px 'Segoe UI',sans-serif">Abrindo a Clio...</body></html>"""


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
    caminho = pasta / "clio.log"
    if caminho.exists() and caminho.stat().st_size > 5 * 1024 * 1024:   # mais logs: guarda um anterior e começa outro
        caminho.replace(pasta / "clio.log.1")
    arquivo = open(caminho, "a", encoding="utf-8", buffering=1)  # noqa: SIM115
    sys.stdout = _Duplicador(sys.stdout, arquivo)
    sys.stderr = _Duplicador(sys.stderr, arquivo)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s",
                        stream=sys.stderr)
    logging.getLogger("httpx").setLevel(logging.WARNING)   # uma linha por download enchia o log


def _ja_rodando() -> bool:
    try:
        return httpx.get(f"http://127.0.0.1:{PORTA}/api/saude", timeout=0.5).status_code == 200
    except httpx.HTTPError:
        return False


def _servidor() -> uvicorn.Server:
    servidor = uvicorn.Server(uvicorn.Config(criar_app(), host=HOST, port=PORTA, log_level="warning"))
    threading.Thread(target=servidor.run, daemon=True, name="clio-servidor").start()
    return servidor


def _definir_icone(titulo: str) -> None:
    """Ícone da janela e da barra de tarefas a partir de `clio/web/icone.ico`,
    se existir (o emblema da CLIO ainda vai ser criado)."""
    icone = PASTA_WEB / "icone.ico"
    if not icone.exists():
        return
    user32 = ctypes.windll.user32
    hwnd = user32.FindWindowW(None, titulo)
    if not hwnd:
        return
    for tamanho, tipo in ((16, 0), (32, 1)):   # ICON_SMALL, ICON_BIG
        handle = user32.LoadImageW(None, str(icone), 1, tamanho, tamanho, 0x10)   # IMAGE_ICON, LR_LOADFROMFILE
        if handle:
            user32.SendMessageW(hwnd, 0x80, tipo, handle)   # WM_SETICON


def _focar_janela_existente() -> None:
    user32 = ctypes.windll.user32
    hwnd = user32.FindWindowW(None, "Clio")
    if hwnd:
        user32.ShowWindow(hwnd, 9)   # SW_RESTORE
        user32.SetForegroundWindow(hwnd)


def _abrir_janela(servidor: uvicorn.Server) -> None:
    import webview

    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(ID_APP_WINDOWS)
    except (AttributeError, OSError):
        pass
    titulo = "Clio"
    janela = webview.create_window(titulo, html=_CARREGANDO, width=1440, height=900, min_size=(1000, 640),
                                   background_color="#0d0d0f", text_select=True)

    def _quando_abrir():
        _definir_icone(titulo)
        limite = time.time() + 60
        while not servidor.started and time.time() < limite:
            time.sleep(0.05)
        janela.load_url(URL)

    webview.start(_quando_abrir, gui="edgechromium", private_mode=False,
                  storage_path=str(PASTA_DADOS / "janela"))


def _vigiar() -> int:
    """Modo da GAIA (agendador diário). Devolve o código de saída."""
    from pathlib import Path

    from clio import preferencias

    biblioteca = preferencias.carregar()["biblioteca"]
    if not biblioteca or not Path(biblioteca).is_dir():
        print(json.dumps({"erro": "sem_biblioteca"}), file=sys.__stdout__ or sys.stdout)
        return 2
    base = f"http://127.0.0.1:{PORTA}/api"
    if _ja_rodando():
        resposta = httpx.post(f"{base}/vigiar", timeout=10)
        if resposta.status_code != 200:   # CLIO aberta é de uma versão sem /vigiar
            print(json.dumps({"erro": f"clio_aberto_{resposta.status_code}"}), file=sys.__stdout__ or sys.stdout)
            return 1
        limite = time.time() + 6 * 3600
        while time.time() < limite:
            time.sleep(2)
            estado = httpx.get(f"{base}/estado", timeout=10).json()["analise"]
            if estado["fase"] in ("pronta", "erro"):
                break
        else:
            print(json.dumps({"erro": "tempo_esgotado"}), file=sys.__stdout__ or sys.stdout)
            return 1
    else:
        from clio.analise import Analise
        from clio.banco import Banco
        from clio.config import CAMINHO_BANCO
        from clio.ia import Clip

        analise = Analise(Banco(CAMINHO_BANCO), Clip())
        analise.iniciar(Path(biblioteca).resolve())
        while analise.rodando:
            time.sleep(1)
        estado = analise.estado()
    resultado = estado.get("resumo") or {"erro": estado.get("detalhe") or estado["fase"]}
    print(json.dumps(resultado, ensure_ascii=False), file=sys.__stdout__ or sys.stdout)
    return 0 if estado["fase"] == "pronta" else 1


def main() -> None:
    _garantir_saida()
    if "--vigiar" in sys.argv:
        sys.exit(_vigiar())
    if _ja_rodando():
        # Já aberto: não sobe um segundo servidor; traz a janela para a frente.
        if "--navegador" in sys.argv:
            webbrowser.open(URL)
        else:
            _focar_janela_existente()
        return
    servidor = _servidor()
    if "--sem-janela" in sys.argv:
        while True:
            time.sleep(3600)
    if "--navegador" in sys.argv:
        threading.Timer(1.2, lambda: webbrowser.open(URL)).start()
        while True:
            time.sleep(3600)
    _abrir_janela(servidor)
    # Janela fechada: encerra o servidor junto.
    servidor.should_exit = True


if __name__ == "__main__":
    main()
