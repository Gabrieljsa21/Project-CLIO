"""Ponto de entrada.

- `uv run clio` / `pythonw -m clio.main`: janela própria do Windows (WebView2,
  o motor do Edge, via pywebview). Fechar a janela encerra a CLIO.
- `--navegador`: só o servidor, com a página aberta no navegador padrão.
- `--sem-janela`: só o servidor (testes, integração).
- `--vigiar`: importa ZIPs novos do Takeout, analisa o que mudou na biblioteca,
  escreve o resumo em JSON na saída e sai. Com a CLIO aberta, pede a ela.

Uma CLIO por vez: abrir de novo só traz a janela aberta para a frente (mutex
nomeado do Windows, ver `_reservar_instancia`).

Log em `%LOCALAPPDATA%\\Ecossistema\\CLIO\\Logs` (ver `registro.py`).
"""

import ctypes
import ctypes.wintypes as wt
import json
import logging
import os
import sys
import threading
import time
import webbrowser

import httpx
import uvicorn

from clio import registro
from clio.config import HOST, PASTA_DADOS, PASTA_WEB, PORTA

URL = f"http://127.0.0.1:{PORTA}/app/"
TITULO = "Clio"                    # a segunda abertura acha a janela por ele
ID_APP_WINDOWS = "Nordware.Clio"   # agrupa a janela na barra de tarefas com ícone próprio
ESPERA_SERVIDOR_S = 2              # ao fechar a janela, quanto o servidor tem para parar sozinho
NOME_MUTEX = r"Local\Nordware.Clio"   # marca "CLIO aberta" enquanto o processo vive
ESPERA_JANELA_S = 60               # segunda abertura: quanto espera a janela da primeira aparecer
ESPERA_VIGIA_S = 120               # --vigiar com a CLIO subindo: quanto espera o servidor responder
ERRO_JA_EXISTE = 183               # ERROR_ALREADY_EXISTS
SINCRONIZAR = 0x00100000           # SYNCHRONIZE, para só abrir o mutex e ver se existe

log = logging.getLogger(__name__)

# Tela enquanto o servidor sobe (Doherty: a janela aparece na hora).
_CARREGANDO = """<!doctype html><html><body style="margin:0;height:100vh;display:flex;align-items:center;
justify-content:center;background:#0d0d0f;color:#8f8d8a;font:15px 'Segoe UI',sans-serif">Abrindo a Clio...</body></html>"""


_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.CreateMutexW.restype = wt.HANDLE
_kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.LPCWSTR]
_kernel32.OpenMutexW.restype = wt.HANDLE
_kernel32.OpenMutexW.argtypes = [wt.DWORD, wt.BOOL, wt.LPCWSTR]
_mutex = None   # fica aberto até o processo morrer; o Windows solta sozinho


def _reservar_instancia() -> bool:
    """True se esta é a única CLIO aberta (2026-12-06). Antes a checagem era
    um GET em /api/saude com 0,5 s: com o servidor ocupado (análise, Google
    Fotos) ou ainda subindo, ela falhava e uma segunda janela abria por cima
    da primeira. O mutex não depende do servidor responder."""
    global _mutex
    _mutex = _kernel32.CreateMutexW(None, False, NOME_MUTEX)
    return bool(_mutex) and ctypes.get_last_error() != ERRO_JA_EXISTE


def _clio_aberta() -> bool:
    """Outra CLIO (janela ou servidor) está aberta, sem reservar nada."""
    handle = _kernel32.OpenMutexW(SINCRONIZAR, False, NOME_MUTEX)
    if not handle:
        return False
    _kernel32.CloseHandle(handle)
    return True


def _servidor_responde(espera_s: float) -> bool:
    limite = time.time() + espera_s
    while True:
        try:
            if httpx.get(f"http://127.0.0.1:{PORTA}/api/saude", timeout=5).status_code == 200:
                return True
        except httpx.HTTPError:
            pass
        if time.time() >= limite:
            return False
        time.sleep(1)


def _servidor() -> uvicorn.Server:
    from clio.api import criar_app   # aqui: a segunda abertura só foca a janela, sem carregar o app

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


def _focar_janela_existente() -> bool:
    """Traz a janela da CLIO já aberta para a frente. Espera um pouco: a
    primeira pode ter acabado de ser lançada e a janela ainda não existir."""
    user32 = ctypes.windll.user32
    limite = time.time() + ESPERA_JANELA_S
    while not (hwnd := user32.FindWindowW(None, TITULO)):
        if time.time() >= limite:
            return False
        time.sleep(0.2)
    # Minimizada volta ao tamanho de antes; maximizada continua maximizada.
    user32.ShowWindow(hwnd, 9 if user32.IsIconic(hwnd) else 5)   # SW_RESTORE / SW_SHOW
    user32.SetForegroundWindow(hwnd)
    return True


def _abrir_janela(servidor: uvicorn.Server) -> None:
    import webview

    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(ID_APP_WINDOWS)
    except (AttributeError, OSError):
        pass
    titulo = TITULO
    janela = webview.create_window(titulo, html=_CARREGANDO, width=1440, height=900, min_size=(1000, 640),
                                   background_color="#0d0d0f", text_select=True)

    def _quando_abrir():
        _definir_icone(titulo)
        limite = time.time() + 60
        while not servidor.started and time.time() < limite:
            time.sleep(0.05)
        janela.load_url(URL)

    # Pelo evento, não pelo retorno do start: a janela pode sumir sem o
    # start voltar, e o processo ficava vivo com ela oculta.
    janela.events.closed += lambda: threading.Thread(target=_encerrar, args=(servidor,), daemon=True).start()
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
    if _clio_aberta():
        if not _servidor_responde(ESPERA_VIGIA_S):
            print(json.dumps({"erro": "clio_aberto_sem_resposta"}), file=sys.__stdout__ or sys.stdout)
            return 1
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
    registro.configurar("CLIO")
    if "--vigiar" in sys.argv:
        sys.exit(_vigiar())
    if not _reservar_instancia():
        # Já aberta: não sobe outro servidor nem outra janela; traz a primeira.
        if "--navegador" in sys.argv:
            webbrowser.open(URL)
        elif _focar_janela_existente():
            log.info("CLIO já aberta: janela trazida para a frente")
        else:
            log.warning("CLIO já aberta, mas a janela dela não apareceu")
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
    _encerrar(servidor)


def _encerrar(servidor: uvicorn.Server) -> None:
    """Janela fechada: encerra o processo de vez (2026-11-28). Antes só pedia
    ao servidor para parar e esperava o resto terminar; o processo chegou a
    ficar vivo com a janela oculta, e a engrenagem da GAIA (que traz a janela
    à frente) não achava janela nenhuma."""
    log.info("Janela fechada, encerrando")
    servidor.should_exit = True
    limite = time.time() + ESPERA_SERVIDOR_S
    while servidor.started and time.time() < limite:
        time.sleep(0.1)
    logging.shutdown()
    os._exit(0)


if __name__ == "__main__":
    main()
