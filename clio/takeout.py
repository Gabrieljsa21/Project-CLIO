"""Importação dos ZIPs do Google Takeout para a biblioteca.

Cada ZIP (`takeout-AAAAMMDDTHHMMSSZ-NNN.zip`) traz `Takeout/Google Fotos/...`
(ou `Google Photos`, se a conta estiver em inglês). Só essa parte é extraída,
para `<biblioteca>/Google Fotos/...`, mantendo as subpastas e a data de cada
arquivo (assim a análise incremental reconhece o que já viu).

Regras: nunca sobrescreve (arquivo igual, mesmo tamanho, é pulado; diferente
ganha " (2)"), nunca apaga o ZIP, e cada ZIP importado fica registrado no
banco para não ser lido de novo.
"""

import logging
import os
import time
import zipfile
from pathlib import Path

from clio.banco import Banco
from clio.organizar import nome_livre

log = logging.getLogger("clio.takeout")

PASTA_DESTINO = "Google Fotos"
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


def importar(zip_caminho: Path, biblioteca: Path, banco: Banco, ao_avancar=None) -> int:
    """Extrai as fotos de um ZIP para a biblioteca. Devolve quantos arquivos
    novos foram gravados. `ao_avancar()` é chamado a cada arquivo lido."""
    destino_base = biblioteca / PASTA_DESTINO
    novos = 0
    with zipfile.ZipFile(zip_caminho) as arquivo_zip:
        for info, relativo in membros_de_fotos(arquivo_zip):
            destino = destino_base / relativo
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
    banco.executar("INSERT OR IGNORE INTO importacoes (nome, tamanho, arquivos) VALUES (?, ?, ?)",
                   (zip_caminho.name, zip_caminho.stat().st_size, novos))
    log.info("Takeout %s: %d arquivos novos", zip_caminho.name, novos)
    return novos
