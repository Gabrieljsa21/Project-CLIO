"""Importação dos ZIPs do Google Takeout para a biblioteca.

Cada ZIP (`takeout-AAAAMMDDTHHMMSSZ-NNN.zip`) traz `Takeout/Google Fotos/...`
(ou `Google Photos`, se a conta estiver em inglês). Só essa parte é extraída,
para `<biblioteca>/Google Fotos/...`, mantendo as subpastas e a data de cada
arquivo (assim a análise incremental reconhece o que já viu).

A Lixeira do Google Fotos não é importada e a Pasta trancada vai para a pasta
oculta `<biblioteca>/.privado` (ver `biblioteca.py`).

Regras: nunca sobrescreve (arquivo igual, mesmo tamanho, é pulado; diferente
ganha " (2)"), nunca apaga o ZIP, e cada ZIP importado fica registrado no
banco para não ser lido de novo.
"""

import logging
import os
import time
import zipfile
from pathlib import Path

from clio import biblioteca as estrutura
from clio.banco import Banco
from clio.organizar import nome_livre

log = logging.getLogger("clio.takeout")

PASTA_DESTINO = estrutura.PASTA_GOOGLE
_RAIZES = ("takeout/google fotos/", "takeout/google photos/")


def zips_pendentes(pasta: Path, banco: Banco) -> list[Path]:
    """ZIPs do Takeout na pasta que ainda não foram importados."""
    if not pasta.is_dir():
        return []
    feitos = {(l["nome"], l["tamanho"]) for l in banco.consultar("SELECT nome, tamanho FROM importacoes")}
    return sorted(p for p in pasta.glob("takeout-*.zip")
                  if (p.name, p.stat().st_size) not in feitos and zipfile.is_zipfile(p))


def _destino_relativo(nome_no_zip: str) -> str | None:
    minusculo = nome_no_zip.replace("\\", "/").lower()
    for raiz in _RAIZES:
        if minusculo.startswith(raiz):
            resto = nome_no_zip.replace("\\", "/")[len(raiz):]
            return resto or None
    return None


def membros_de_fotos(arquivo_zip: zipfile.ZipFile) -> list[tuple[zipfile.ZipInfo, str]]:
    return [(info, relativo) for info in arquivo_zip.infolist()
            if not info.is_dir() and (relativo := _destino_relativo(info.filename))]


class ZipSuspeito(ValueError):
    """O ZIP tem arquivo que sairia da pasta de destino; nada dele é importado."""


def _dentro(base: Path, relativo: str) -> Path:
    """`base / relativo`, ou ZipSuspeito se `..`, unidade ou caminho absoluto levar para fora de `base`.
    O ZIP vem de Downloads, onde qualquer site consegue deixar um arquivo com o nome certo."""
    destino = base / relativo
    if ":" in relativo or not destino.resolve().is_relative_to(base.resolve()):
        raise ZipSuspeito(f"arquivo fora da pasta de destino: {relativo[:120]!r}")
    return destino


def importar(zip_caminho: Path, biblioteca: Path, banco: Banco, ao_avancar=None) -> int:
    """Extrai as fotos de um ZIP para a biblioteca. Devolve quantos arquivos
    novos foram gravados. `ao_avancar()` é chamado a cada arquivo lido."""
    destino_base = biblioteca / PASTA_DESTINO
    novos = 0
    privada_usada = False
    with zipfile.ZipFile(zip_caminho) as arquivo_zip:
        membros = membros_de_fotos(arquivo_zip)
        for _info, relativo in membros:   # tudo conferido antes de gravar o primeiro
            _dentro(destino_base, relativo)
            _dentro(biblioteca / estrutura.PASTA_PRIVADA, relativo.partition("/")[2])
        for info, relativo in membros:
            primeira, _, resto = relativo.partition("/")
            tipo = estrutura.destino_takeout(primeira)
            if tipo == "lixeira" or not resto and tipo != "normal":
                if ao_avancar:
                    ao_avancar()
                continue   # fotos já apagadas no Google Fotos
            if tipo == "privado":
                destino = _dentro(biblioteca / estrutura.PASTA_PRIVADA, resto)
                privada_usada = True
            else:
                destino = _dentro(destino_base, relativo)
            if destino.exists() and destino.stat().st_size == info.file_size:
                if ao_avancar:
                    ao_avancar()
                continue   # já importado em outra exportação
            destino = nome_livre(destino)
            destino.parent.mkdir(parents=True, exist_ok=True)
            temporario = destino.with_name(destino.name + ".parcial")
            with arquivo_zip.open(info) as origem, open(temporario, "wb") as saida:
                while bloco := origem.read(1 << 20):
                    saida.write(bloco)
            temporario.replace(destino)
            data = time.mktime(info.date_time + (0, 0, -1))
            os.utime(destino, (data, data))
            if not destino.name.lower().endswith(".json"):   # conta só fotos e vídeos
                novos += 1
            if ao_avancar:
                ao_avancar()
    if privada_usada:
        estrutura.ocultar(biblioteca / estrutura.PASTA_PRIVADA)
    banco.executar("INSERT OR IGNORE INTO importacoes (nome, tamanho, arquivos) VALUES (?, ?, ?)",
                   (zip_caminho.name, zip_caminho.stat().st_size, novos))
    log.info("Takeout %s: %d arquivos novos", zip_caminho.name, novos)
    return novos
