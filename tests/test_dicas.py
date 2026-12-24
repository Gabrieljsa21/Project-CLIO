"""Dicas (hover) da tela: toda dica escrita no html ou no js tem título e texto curto.

As marcas (`# Título`, `- Escolha: explicação`) são do componente `clio/web/js/dica.js`.
"""
import re
from pathlib import Path

import pytest

WEB = Path(__file__).parent.parent / "clio" / "web"
TEXTO_MAXIMO = 180   # letras do texto corrido; as listas não contam
_ATRIBUTO = re.compile(r'(?:\btitle|data-dica)="([^"]*)"')
_LINHA_JS = re.compile(r"\.title = .+|\bINFO\w*: .+")   # inclui o ternário e as constantes INFO


def _dicas():
    for arquivo in [WEB / "index.html", *sorted((WEB / "js").glob("*.js"))]:
        if arquivo.name == "dica.js":
            continue
        fonte = arquivo.read_text(encoding="utf-8")
        textos = _ATRIBUTO.findall(fonte)
        for linha in _LINHA_JS.findall(fonte):
            textos += [t for t in re.findall(r"'([^']*)'|`(.*)`", linha) for t in t if t and t != "erro"]
        for texto in textos:
            texto = texto.replace("&#10;", "\n").replace("\\n", "\n")
            if texto and not re.fullmatch(r"\$\{.*\}?", texto, re.S):   # só variável: nome de arquivo repetido inteiro
                yield pytest.param(texto, id=f"{arquivo.name}: {texto[:40]!r}")


def _titulo_e_corrido(texto):
    primeira, *resto = texto.split("\n")
    tem = primeira.startswith("# ") or (len(primeira) <= 45 and not primeira.endswith((".", ",", ";", ":")))
    corrido = " ".join(linha for linha in ([] if tem else [primeira]) + resto if not linha.startswith("- "))
    return tem, corrido


@pytest.mark.parametrize("texto", list(_dicas()))
def test_dica_tem_titulo_e_texto_curto(texto):
    tem, corrido = _titulo_e_corrido(texto)
    assert tem, "dica sem título"
    assert len(corrido) <= TEXTO_MAXIMO, f"{len(corrido)} letras"


def test_componente_carregado_antes_dos_outros():
    scripts = re.findall(r'<script src="js/(\w+)\.js', (WEB / "index.html").read_text(encoding="utf-8"))
    assert scripts[0] == "dica"
