"""Estrutura da biblioteca e as pastas especiais do Google Takeout.

O Takeout do Google Fotos traz, dentro de `Google Fotos/`:
- `Fotos de AAAA` (ou `Photos from AAAA`): a cópia "oficial" de cada foto;
- uma pasta por álbum, com uma CÓPIA de cada foto do álbum (não é duplicata
  de verdade: é o jeito do Takeout dizer "esta foto está no álbum X");
- `Lixeira`: fotos que o usuário já apagou no Google Fotos;
- `Pasta trancada`: a pasta privada do Google Fotos.

Decisões (pedido do usuário, 2026-11-13): a Lixeira sai da biblioteca (vai
para `Clio/Descartadas/Lixeira do Google`, que a varredura ignora) e a Pasta
trancada vai para `<biblioteca>/.privado`, pasta oculta que a CLIO nunca lê
nem mostra. As duas mudanças são um lote de operações e o Desfazer volta.
"""

import ctypes
import functools
import os
import re
from pathlib import Path

from clio.banco import Banco
from clio.config import NOME_PASTA_SAIDA
from clio.organizar import nome_livre

PASTA_GOOGLE = "Google Fotos"
PASTA_CELULAR = "Celular"
PASTA_STEAM = "Steam"
PASTA_WHATSAPP = "WhatsApp"   # <biblioteca>/WhatsApp/<álbum>/: fotos do rolê que o THOTH manda (2026-12-05)
PASTA_PRIVADA = ".privado"
LIXEIRA_DESTINO = Path(NOME_PASTA_SAIDA) / "Descartadas" / "Lixeira do Google"

NOMES_LIXEIRA = {"lixeira", "trash", "bin"}
NOMES_TRANCADA = {"pasta trancada", "locked folder"}
_PASTA_ANO = re.compile(r"^(fotos de|photos from) \d{4}$", re.IGNORECASE)


@functools.lru_cache(maxsize=8)
def _prefixo(biblioteca: str) -> str:
    """A biblioteca normalizada, em minúsculas no Windows, com a barra final."""
    return os.path.normcase(os.path.normpath(biblioteca).rstrip("\\/")) + os.sep


def partes_na_biblioteca(caminho: Path | str, biblioteca: Path | str) -> tuple[str, ...] | None:
    """As partes de `caminho` dentro da biblioteca, ou None se estiver fora.
    Mesmo resultado de `relative_to(...).parts`, comparando texto (o
    `relative_to` do pathlib levava ~0,5 ms por arquivo, 5 s por
    reclassificação; medido em 2026-12-06)."""
    texto = str(caminho)
    if "/" in texto or ".." in texto:
        texto = os.path.normpath(texto)
    prefixo = _prefixo(str(biblioteca))
    baixo = os.path.normcase(texto)
    if baixo == prefixo[:-1]:
        return ()
    if not baixo.startswith(prefixo):
        return None
    return tuple(p for p in texto[len(prefixo):].split(os.sep) if p)


def origem(caminho: Path | str, biblioteca: Path) -> tuple[str, str | None]:
    """("ano" | "album" | "celular" | "steam" | "outro", nome do álbum ou None)."""
    partes = partes_na_biblioteca(caminho, biblioteca)
    if partes is None:
        return "outro", None
    if len(partes) >= 3 and partes[0] == PASTA_GOOGLE:
        pasta = partes[1]
        if _PASTA_ANO.match(pasta):
            return "ano", None
        return "album", pasta
    if partes and partes[0] == PASTA_CELULAR:
        return "celular", None
    if len(partes) >= 3 and partes[0] == PASTA_STEAM:
        return "steam", None
    if len(partes) >= 3 and partes[0] == PASTA_WHATSAPP:
        return "album", partes[1]
    return "outro", None


def do_whatsapp(caminho: Path | str, biblioteca: Path) -> bool:
    """Arquivo em `<biblioteca>/WhatsApp/<álbum>/` (fotos de rolê trazidas pelo THOTH)."""
    partes = partes_na_biblioteca(caminho, biblioteca)
    if partes is None:
        return False
    return len(partes) >= 3 and partes[0] == PASTA_WHATSAPP


def destino_takeout(primeira_pasta: str) -> str:
    """Para onde vai uma pasta de dentro de `Google Fotos/` do ZIP:
    "lixeira" (não importa), "privado" ou "normal"."""
    nome = primeira_pasta.lower()
    if nome in NOMES_LIXEIRA:
        return "lixeira"
    if nome in NOMES_TRANCADA:
        return "privado"
    return "normal"


def ocultar(pasta: Path) -> None:
    """Atributo "oculto" do Windows (só esconde no Explorer; não é criptografia)."""
    try:
        ctypes.windll.kernel32.SetFileAttributesW(str(pasta), 0x02)   # FILE_ATTRIBUTE_HIDDEN
    except (AttributeError, OSError):
        pass


def _mover_conteudo(origem_pasta: Path, destino_pasta: Path, banco: Banco, lote: int) -> int:
    movidos = 0
    for arquivo in sorted(p for p in origem_pasta.rglob("*") if p.is_file()):
        destino = nome_livre(destino_pasta / arquivo.relative_to(origem_pasta))
        destino.parent.mkdir(parents=True, exist_ok=True)
        os.rename(arquivo, destino)
        banco.executar("INSERT INTO operacoes (lote, modo, origem, destino) VALUES (?, 'mover', ?, ?)",
                       (lote, str(arquivo), str(destino)))
        movidos += 1
    for pasta in sorted((p for p in origem_pasta.rglob("*") if p.is_dir()), key=lambda p: len(p.parts), reverse=True):
        if not any(pasta.iterdir()):
            pasta.rmdir()
    if not any(origem_pasta.iterdir()):
        origem_pasta.rmdir()
    return movidos


def arrumar_pastas_especiais(biblioteca: Path, banco: Banco) -> dict:
    """Tira a Lixeira e a Pasta trancada já extraídas de `Google Fotos/`.
    Devolve quantos arquivos foram para cada lugar."""
    google = biblioteca / PASTA_GOOGLE
    resultado = {"lixeira": 0, "privado": 0}
    if not google.is_dir():
        return resultado
    especiais = [(p, destino_takeout(p.name)) for p in google.iterdir() if p.is_dir()]
    especiais = [(p, tipo) for p, tipo in especiais if tipo != "normal"]
    if not especiais:
        return resultado
    lote = banco.consultar("SELECT COALESCE(MAX(lote), 0) + 1 AS lote FROM operacoes")[0]["lote"]
    for pasta, tipo in especiais:
        if tipo == "lixeira":
            resultado["lixeira"] += _mover_conteudo(pasta, biblioteca / LIXEIRA_DESTINO, banco, lote)
        else:
            privada = biblioteca / PASTA_PRIVADA
            resultado["privado"] += _mover_conteudo(pasta, privada, banco, lote)
            ocultar(privada)
    return resultado
