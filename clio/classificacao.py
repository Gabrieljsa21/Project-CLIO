"""Regras que transformam os dados de cada arquivo na categoria final.

Funções puras (sem disco nem IA) para poderem ser testadas. Ordem de
precedência, da mais forte para a mais fraca:
correção manual > outros > duplicata > vídeo > print > quase igual > borrada
> viagem > categoria da IA (ou "Dia a dia" se a confiança for baixa).
"""

import math
import re
from collections import Counter

import numpy as np

from clio.config import (
    DISTANCIA_VIAGEM_KM,
    LIMIAR_CONFIANCA_IA,
    LIMIAR_NITIDEZ,
    RAJADA_DHASH_MAX,
    RAJADA_SEGUNDOS,
    RAJADA_SIMILARIDADE_IA,
)
from clio.midia import distancia_dhash

_NOME_PRINT = re.compile(r"screenshot|screen[ _-]?shot|captura|print[ _-]?screen|^scr_|^snip", re.IGNORECASE)
# Proporções de tela comuns (altura/largura do lado maior pelo menor).
_PROPORCOES_TELA = (16 / 9, 16 / 10, 19.5 / 9, 20 / 9, 19 / 9, 18 / 9, 21 / 9, 4 / 3)
# Categorias em que pouca nitidez é normal (céu liso, texto, desenho).
_SEM_TESTE_NITIDEZ = {"paisagens", "prints", "documentos", "memes"}
_VIRAM_VIAGEM = {"paisagens", "cidade", "dia_a_dia", "comida"}


def categoria_video(duracao: float | None) -> str:
    if duracao is None or duracao < 10:
        return "video_curto"
    return "video_medio" if duracao <= 60 else "video_longo"


def parece_print(nome: str, camera: str | None, largura: int | None, altura: int | None) -> bool:
    """Captura de tela: pelo nome, ou PNG sem câmera no formato de uma tela."""
    if _NOME_PRINT.search(nome):
        return True
    if camera or not largura or not altura or not nome.lower().endswith(".png"):
        return False
    proporcao = max(largura, altura) / min(largura, altura)
    return any(abs(proporcao - p) < 0.03 for p in _PROPORCOES_TELA)


def distancia_km(lat1, lng1, lat2, lng2) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def calcular_casa(coordenadas: list[tuple[float, float]]) -> tuple[float, float] | None:
    """Lugar com mais fotos: célula de ~50 km mais frequente, média dentro dela."""
    if not coordenadas:
        return None
    celulas = Counter((round(lat * 2) / 2, round(lng * 2) / 2) for lat, lng in coordenadas)
    celula = celulas.most_common(1)[0][0]
    dentro = [(lat, lng) for lat, lng in coordenadas if (round(lat * 2) / 2, round(lng * 2) / 2) == celula]
    return sum(p[0] for p in dentro) / len(dentro), sum(p[1] for p in dentro) / len(dentro)


def agrupar_rajadas(fotos: list[dict]) -> dict[int, int]:
    """Agrupa fotos tiradas em sequência e parecidas entre si.

    `fotos`: dicts com id, data_foto, dhash e, se houver, embedding (np.ndarray).
    Devolve {id: grupo} só para fotos que têm ao menos uma parceira. O grupo é
    o id da primeira foto da sequência.
    """
    ordenadas = sorted((f for f in fotos if f.get("data_foto") and f.get("dhash")), key=lambda f: f["data_foto"])
    grupos: dict[int, int] = {}
    anterior = None
    for foto in ordenadas:
        if anterior is not None and foto["data_foto"] - anterior["data_foto"] <= RAJADA_SEGUNDOS:
            parecida = distancia_dhash(foto["dhash"], anterior["dhash"]) <= RAJADA_DHASH_MAX
            if not parecida and foto.get("embedding") is not None and anterior.get("embedding") is not None:
                parecida = float(np.dot(foto["embedding"], anterior["embedding"])) >= RAJADA_SIMILARIDADE_IA
            if parecida:
                grupo = grupos.get(anterior["id"], anterior["id"])
                grupos[anterior["id"]] = grupo
                grupos[foto["id"]] = grupo
        anterior = foto
    return grupos


def melhores_das_rajadas(fotos: list[dict], grupos: dict[int, int]) -> set[int]:
    """A foto mais nítida (desempate: maior resolução) de cada rajada."""
    por_grupo: dict[int, list[dict]] = {}
    for foto in fotos:
        if foto["id"] in grupos:
            por_grupo.setdefault(grupos[foto["id"]], []).append(foto)
    return {max(lista, key=lambda f: (f.get("nitidez") or 0, (f.get("largura") or 0) * (f.get("altura") or 0)))["id"]
            for lista in por_grupo.values()}


def categoria_final(arquivo: dict, *, duplicata: bool, rajada_descartada: bool,
                    casa: tuple[float, float] | None) -> str:
    """Decide a categoria de um arquivo a partir dos dados já calculados."""
    if arquivo.get("categoria_manual"):
        return arquivo["categoria_manual"]
    if arquivo["tipo"] == "outro" or arquivo.get("erro"):
        return "outros"
    if duplicata:
        return "duplicatas"
    if arquivo["tipo"] == "video":
        return categoria_video(arquivo.get("duracao"))
    if parece_print(arquivo["nome"], arquivo.get("camera"), arquivo.get("largura"), arquivo.get("altura")):
        return "prints"
    if rajada_descartada:
        return "quase_iguais"

    ia = arquivo.get("categoria_ia")
    confianca = arquivo.get("confianca") or 0
    categoria = ia if ia and confianca >= LIMIAR_CONFIANCA_IA else "dia_a_dia"
    if ia == "prints" and arquivo.get("camera"):
        categoria = "dia_a_dia"  # foto de uma tela tirada com câmera não é print

    nitidez = arquivo.get("nitidez")
    if nitidez is not None:
        # Muito borrada vale para qualquer categoria; um pouco borrada só onde
        # nitidez baixa não é normal (céu liso, texto e desenho são).
        if nitidez < LIMIAR_NITIDEZ / 4 or (nitidez < LIMIAR_NITIDEZ and categoria not in _SEM_TESTE_NITIDEZ):
            return "borradas"

    if casa and arquivo.get("lat") is not None and categoria in _VIRAM_VIAGEM:
        if distancia_km(arquivo["lat"], arquivo["lng"], *casa) >= DISTANCIA_VIAGEM_KM:
            return "viagens"
    return categoria
