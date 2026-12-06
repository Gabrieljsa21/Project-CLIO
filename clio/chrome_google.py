"""Chrome próprio da CLIO para o Google Fotos (pedido do usuário, 2026-11-14:
"o mais automatizado possível, e de preferência feito totalmente pelo
projeto").

A API oficial do Google Fotos não apaga fotos, então a CLIO usa a página do
Google com a sessão do usuário, num Chrome com perfil só dela
(`data/chrome_google`), separado do Chrome do dia a dia:

- Entrar: abre esse Chrome numa janela comum, sem porta de depuração (o
  Google recusa login em navegador controlado por programa). O usuário entra
  uma vez e fecha a janela; os cookies ficam no perfil.
- Trabalhar: abre o mesmo perfil em segundo plano (`--headless=new`) com a
  porta de depuração (CDP) e roda `google_lixeira.js` na página pelo
  `Runtime.evaluate`. As chamadas internas são as do Google Photos Toolkit
  (xob0t, MIT).
"""

import json
import logging
import os
import socket
import subprocess
import time
from pathlib import Path

import httpx
from websockets.sync.client import connect

from clio.config import PASTA_DADOS

log = logging.getLogger("clio.chrome_google")

PERFIL = PASTA_DADOS / "chrome_google"
URL_FOTOS = "https://photos.google.com/"
URL_LOGIN = "https://accounts.google.com/ServiceLogin?continue=https%3A%2F%2Fphotos.google.com%2F"
SCRIPT = Path(__file__).with_name("google_lixeira.js")
ESPERA_PAGINA_S = 40


class SemLogin(RuntimeError):
    """O perfil da CLIO não está logado no Google Fotos."""


def achar_chrome() -> Path | None:
    """Chrome (ou Edge, que também é Chromium) instalado."""
    candidatos = [
        Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "Google/Chrome/Application/chrome.exe",
        Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")) / "Google/Chrome/Application/chrome.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Google/Chrome/Application/chrome.exe",
        Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")) / "Microsoft/Edge/Application/msedge.exe",
        Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "Microsoft/Edge/Application/msedge.exe",
    ]
    return next((c for c in candidatos if c.is_file()), None)


def _porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _versao(chrome: Path) -> str:
    """Versão principal pela pasta ao lado do executável ("150.0.7871.129")."""
    versoes = sorted((p.name for p in chrome.parent.iterdir() if p.is_dir() and p.name[:1].isdigit()),
                     key=lambda v: [int(x) for x in v.split(".") if x.isdigit()])
    return versoes[-1].split(".")[0] if versoes else "150"


def abrir_login() -> subprocess.Popen:
    """Janela comum do Chrome da CLIO na tela de login do Google."""
    chrome = achar_chrome()
    if not chrome:
        raise RuntimeError("Chrome não encontrado")
    PERFIL.mkdir(parents=True, exist_ok=True)
    return subprocess.Popen([str(chrome), f"--user-data-dir={PERFIL}", "--no-first-run",
                             "--no-default-browser-check", "--new-window", URL_LOGIN])


class Sessao:
    """Chrome da CLIO em segundo plano, com a página do Google Fotos aberta."""

    def __init__(self):
        chrome = achar_chrome()
        if not chrome:
            raise RuntimeError("Chrome não encontrado")
        PERFIL.mkdir(parents=True, exist_ok=True)
        self.porta = _porta_livre()
        agente = (f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                  f"Chrome/{_versao(chrome)}.0.0.0 Safari/537.36")
        self.processo = subprocess.Popen(
            [str(chrome), f"--user-data-dir={PERFIL}", f"--remote-debugging-port={self.porta}",
             "--headless=new", "--no-first-run", "--no-default-browser-check", "--window-size=1280,900",
             f"--user-agent={agente}", "about:blank"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self._id = 0
        self._seletor = None
        self.ws = None
        inicio = time.time()
        try:
            self._conectar()
            self._abrir(URL_FOTOS)
            log.info("Chrome da CLIO pronto em %.1f s (porta %d)", time.time() - inicio, self.porta)
        except Exception:
            self.fechar()
            raise

    def _conectar(self) -> None:
        limite = time.time() + 20
        while True:
            try:
                alvos = httpx.get(f"http://127.0.0.1:{self.porta}/json/list", timeout=2).json()
                pagina = next(a for a in alvos if a.get("type") == "page")
                break
            except Exception:
                if self.processo.poll() is not None:
                    raise RuntimeError("O Chrome da CLIO fechou ao abrir (a janela de login ainda está aberta?)")
                if time.time() > limite:
                    raise RuntimeError("O Chrome da CLIO não respondeu")
                time.sleep(0.3)
        self.ws = connect(pagina["webSocketDebuggerUrl"], max_size=None, open_timeout=10)

    def _cdp(self, metodo: str, parametros: dict | None = None, espera: float = 120) -> dict:
        self._id += 1
        meu = self._id
        self.ws.send(json.dumps({"id": meu, "method": metodo, "params": parametros or {}}))
        limite = time.time() + espera
        while True:
            restante = limite - time.time()
            if restante <= 0:
                raise TimeoutError(f"{metodo} sem resposta")
            mensagem = json.loads(self.ws.recv(timeout=restante))
            if mensagem.get("method") == "Page.fileChooserOpened":
                self._seletor = mensagem["params"]   # chega no meio de outra resposta
            if mensagem.get("id") == meu:
                if "error" in mensagem:
                    raise RuntimeError(mensagem["error"].get("message"))
                return mensagem.get("result", {})

    def enviar_arquivos(self, caminhos: list[str]) -> None:
        """Entrega os arquivos ao "Importar fotos do seu computador" do Google
        Fotos: abre o menu, clica com o mouse (o Chrome só abre o seletor com
        um clique de verdade), intercepta o seletor e põe os arquivos nele.
        O envio continua na página; quem chama confere depois pelo hash."""
        self._seletor = None
        self._cdp("Page.enable")
        self._cdp("Page.setInterceptFileChooserDialog", {"enabled": True})
        try:
            x, y = self.avaliar("window.__clio.pontoDoEnvio()", 30)
            for tipo in ("mouseMoved", "mousePressed", "mouseReleased"):
                self._cdp("Input.dispatchMouseEvent", {"type": tipo, "x": x, "y": y, "button": "left", "clickCount": 1})
            limite = time.time() + 10
            while self._seletor is None:
                if time.time() > limite:
                    raise RuntimeError("o Google Fotos não abriu o seletor de arquivos")
                self.avaliar("1", 5)   # lê os eventos que chegaram
                time.sleep(0.3)
            self._cdp("DOM.enable")
            self._cdp("DOM.setFileInputFiles", {"files": caminhos, "backendNodeId": self._seletor["backendNodeId"]})
        finally:
            self._cdp("Page.setInterceptFileChooserDialog", {"enabled": False})

    def avaliar(self, expressao: str, espera: float = 180):
        resultado = self._cdp("Runtime.evaluate", {"expression": expressao, "awaitPromise": True,
                                                   "returnByValue": True}, espera)
        if "exceptionDetails" in resultado:
            detalhe = resultado["exceptionDetails"]
            raise RuntimeError((detalhe.get("exception") or {}).get("description") or detalhe.get("text"))
        return resultado.get("result", {}).get("value")

    def _abrir(self, url: str) -> None:
        self._cdp("Page.navigate", {"url": url})
        limite = time.time() + ESPERA_PAGINA_S
        while time.time() < limite:
            time.sleep(0.5)
            try:
                pronto = self.avaliar("document.readyState === 'complete' && location.href", 10)
            except Exception:
                continue
            if pronto:
                break
        self.avaliar(SCRIPT.read_text(encoding="utf-8"), 30)

    def recarregar(self) -> None:
        """Abre o Google Fotos de novo (com o script da CLIO)."""
        self._abrir(URL_FOTOS)

    def conta(self) -> dict:
        """{"logado": bool, "conta": e-mail, "url": página atual}."""
        return self.avaliar("window.__clio.conta()", 30)

    def fechar(self) -> None:
        try:
            if self.ws:
                self.ws.close()
        except Exception:
            pass
        if self.processo.poll() is None:
            self.processo.terminate()
            try:
                self.processo.wait(10)
            except subprocess.TimeoutExpired:
                self.processo.kill()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.fechar()
