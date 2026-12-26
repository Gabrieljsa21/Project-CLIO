"""Número de tela no formato brasileiro: tudo passa por Clio.formatarNumero (clio/web/js/util.js)."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

JS = Path(__file__).parents[1] / "clio" / "web" / "js"


def test_nenhuma_tela_formata_decimal_por_conta_propria():
    fora = [arq.name for arq in JS.glob("*.js") if re.search(r"\.toFixed\(", arq.read_text(encoding="utf-8"))]
    assert not fora, f"use Clio.formatarNumero(valor, casas): {fora}"


@pytest.mark.skipif(not shutil.which("node"), reason="sem Node para rodar o util.js")
def test_formatador():
    codigo = (
        "globalThis.window = globalThis; globalThis.Clio = {};"
        "globalThis.document = { addEventListener() {}, getElementById() {} };"
        + re.search(r"Clio\.formatarBytes = .*?Clio\.formatarNumero = .*?;\n", (JS / "util.js").read_text(encoding="utf-8"), re.S)[0]
        + "console.log([Clio.formatarNumero(1234567), Clio.formatarNumero(999), Clio.formatarNumero(1234.56, 1),"
        " Clio.formatarBytes(1234567890), Clio.formatarBytes(2500000)].join('|'))"
    )
    saida = subprocess.run(["node", "-e", codigo], capture_output=True, text=True, encoding="utf-8", check=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    assert saida.stdout.strip() == "1.234.567|999|1.234,6|1,2 GB|2,5 MB"
