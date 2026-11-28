"""Cidade mais próxima de um ponto, sem internet depois do primeiro download.

Base: GeoNames `cities1000` (cidades com mais de mil habitantes, CC-BY 4.0,
geonames.org) e `countryInfo` (nome do país). Baixada uma vez pela análise e
guardada compacta em `data/modelos/cidades.npz` (~170 mil cidades). Serve para
dar nome às viagens (`viagens.py`).
"""

import io
import logging
import ssl
import zipfile
from pathlib import Path

import httpx
import numpy as np
import truststore

from clio.config import PASTA_MODELOS

log = logging.getLogger(__name__)

FONTE = "https://download.geonames.org/export/dump"
ARQUIVO = PASTA_MODELOS / "cidades.npz"

_cache: dict[Path, "Cidades"] = {}


def _baixar_texto(nome: str) -> bytes:
    contexto = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)   # rede com inspeção SSL (ver ia.py)
    resposta = httpx.get(f"{FONTE}/{nome}", follow_redirects=True, timeout=120, verify=contexto)
    resposta.raise_for_status()
    return resposta.content


def baixar_se_faltar(arquivo: Path = ARQUIVO) -> bool:
    """Baixa e compacta a base, se ainda não existe. False se não conseguiu."""
    if arquivo.exists():
        return True
    try:
        paises = {}
        for linha in _baixar_texto("countryInfo.txt").decode("utf-8").splitlines():
            if linha and not linha.startswith("#"):
                colunas = linha.split("\t")
                paises[colunas[0]] = colunas[4]
        nomes, lats, lngs, codigos = [], [], [], []
        with zipfile.ZipFile(io.BytesIO(_baixar_texto("cities1000.zip"))) as z, z.open("cities1000.txt") as f:
            for linha in io.TextIOWrapper(f, encoding="utf-8"):
                colunas = linha.rstrip("\n").split("\t")
                nomes.append(colunas[1])
                lats.append(float(colunas[4]))
                lngs.append(float(colunas[5]))
                codigos.append(colunas[8])
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        parcial = arquivo.with_suffix(".parcial.npz")
        np.savez_compressed(parcial, nomes=np.array(nomes), lats=np.array(lats, dtype=np.float32),
                            lngs=np.array(lngs, dtype=np.float32), paises=np.array(codigos),
                            nomes_paises=np.array([f"{k}\t{v}" for k, v in paises.items()]))
        parcial.replace(arquivo)
        log.info("Base de cidades baixada: %d cidades", len(nomes))
        return True
    except (httpx.HTTPError, OSError, zipfile.BadZipFile) as erro:
        log.warning("Não baixou a base de cidades (viagens ficam sem o nome do destino): %s", erro)
        return False


class Cidades:
    def __init__(self, arquivo: Path):
        dados = np.load(arquivo)
        self.nomes = dados["nomes"]
        self.paises = dados["paises"]
        self.nomes_paises = dict(l.split("\t", 1) for l in dados["nomes_paises"].tolist())
        self._lat = np.radians(dados["lats"].astype(np.float64))
        self._lng = np.radians(dados["lngs"].astype(np.float64))

    def mais_proxima(self, lat: float, lng: float) -> tuple[str, str]:
        """(cidade, código do país)."""
        la, lo = np.radians(lat), np.radians(lng)
        haversine = np.sin((self._lat - la) / 2) ** 2 + np.cos(la) * np.cos(self._lat) * np.sin((self._lng - lo) / 2) ** 2
        i = int(haversine.argmin())
        return str(self.nomes[i]), str(self.paises[i])

    def pais(self, codigo: str) -> str:
        return self.nomes_paises.get(codigo, codigo)


def carregar(arquivo: Path = ARQUIVO) -> Cidades | None:
    """A base, se já foi baixada (sem baixar: quem baixa é a análise)."""
    if arquivo not in _cache:
        if not arquivo.exists():
            return None
        _cache[arquivo] = Cidades(arquivo)
    return _cache[arquivo]
