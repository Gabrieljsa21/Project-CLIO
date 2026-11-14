"""Janela nativa do Windows para escolher a pasta.

Com a janela da CLIO aberta (pywebview), usa o diálogo dela, que fica preso
à janela. Sem janela (`--navegador`), abre o do tkinter num processo
separado: o tkinter precisa da thread principal, e o servidor ocupa a dele.
"""

import subprocess
import sys

_SCRIPT = (
    "import tkinter as tk\n"
    "from tkinter import filedialog\n"
    "r = tk.Tk(); r.withdraw(); r.attributes('-topmost', True)\n"
    "p = filedialog.askdirectory(title='Escolher pasta de fotos', mustexist=True)\n"
    "print(p or '', end='')\n"
)


def _pela_janela() -> str | None | bool:
    """Caminho escolhido, None se cancelou, ou False se não há janela."""
    try:
        import webview
    except ImportError:
        return False
    if not webview.windows:
        return False
    resultado = webview.windows[0].create_file_dialog(webview.FileDialog.FOLDER)
    return resultado[0] if resultado else None


def escolher_pasta() -> str | None:
    caminho = _pela_janela()
    if caminho is not False:
        return caminho
    executavel = sys.executable
    if executavel.lower().endswith("python.exe"):
        executavel = executavel[:-10] + "pythonw.exe"
    resultado = subprocess.run(
        [executavel, "-c", _SCRIPT], capture_output=True, text=True, encoding="utf-8",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=600,
    )
    return resultado.stdout.strip() or None
