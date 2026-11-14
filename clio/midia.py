"""Leitura de fotos e vídeos: metadados, miniatura, hashes e nitidez."""

import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
from PIL import ExifTags, Image, ImageOps

try:
    import pillow_heif

    pillow_heif.register_heif_opener()
except ImportError:  # sem HEIC, o resto funciona
    pass

from clio.config import LADO_MINIATURA

Image.MAX_IMAGE_PIXELS = 200_000_000

_TAG_DATA_ORIGINAL = 36867   # DateTimeOriginal
_TAG_DATA = 306              # DateTime
_TAG_FABRICANTE = 271
_TAG_MODELO = 272
_IFD_EXIF = ExifTags.IFD.Exif
_IFD_GPS = ExifTags.IFD.GPSInfo


def sha256_arquivo(caminho: Path) -> str:
    h = hashlib.sha256()
    with open(caminho, "rb") as arquivo:
        for bloco in iter(lambda: arquivo.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def dhash(imagem: Image.Image) -> str:
    """Hash de diferença de 64 bits: fotos parecidas diferem em poucos bits."""
    cinza = imagem.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
    pixels = np.asarray(cinza, dtype=np.int16)
    bits = (pixels[:, 1:] > pixels[:, :-1]).flatten()
    valor = 0
    for bit in bits:
        valor = (valor << 1) | int(bit)
    return f"{valor:016x}"


def distancia_dhash(a: str, b: str) -> int:
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def nitidez(imagem: Image.Image) -> float:
    """Variância do Laplaciano numa versão de 512 px: baixo = borrada."""
    copia = imagem.convert("L")
    copia.thumbnail((512, 512))
    return float(cv2.Laplacian(np.asarray(copia), cv2.CV_64F).var())


def _para_graus(valor, referencia) -> float | None:
    try:
        graus = float(valor[0]) + float(valor[1]) / 60 + float(valor[2]) / 3600
    except (TypeError, ValueError, IndexError, ZeroDivisionError):
        return None
    if referencia in ("S", "W"):
        graus = -graus
    return graus


def _data_exif(texto) -> float | None:
    if not texto:
        return None
    try:
        return datetime.strptime(str(texto).strip("\x00 ")[:19], "%Y:%m:%d %H:%M:%S").timestamp()
    except ValueError:
        return None


def ler_exif(imagem: Image.Image) -> dict:
    exif = imagem.getexif()
    dados: dict = {"camera": None, "data_foto": None, "lat": None, "lng": None}
    if not exif:
        return dados
    fabricante = str(exif.get(_TAG_FABRICANTE, "")).strip("\x00 ")
    modelo = str(exif.get(_TAG_MODELO, "")).strip("\x00 ")
    dados["camera"] = " ".join(p for p in (fabricante, modelo) if p) or None
    sub = exif.get_ifd(_IFD_EXIF)
    dados["data_foto"] = _data_exif(sub.get(_TAG_DATA_ORIGINAL)) or _data_exif(exif.get(_TAG_DATA))
    gps = exif.get_ifd(_IFD_GPS)
    if gps and 2 in gps and 4 in gps:
        lat = _para_graus(gps[2], gps.get(1))
        lng = _para_graus(gps[4], gps.get(3))
        if lat is not None and lng is not None and not (lat == 0 and lng == 0):
            dados["lat"], dados["lng"] = lat, lng
    return dados


def salvar_miniatura(imagem: Image.Image, destino: Path) -> Image.Image:
    copia = imagem.convert("RGB")
    copia.thumbnail((LADO_MINIATURA, LADO_MINIATURA), Image.Resampling.LANCZOS)
    destino.parent.mkdir(parents=True, exist_ok=True)
    copia.save(destino, "JPEG", quality=82)
    return copia


def analisar_foto(caminho: Path, destino_miniatura: Path) -> dict:
    """Abre a foto uma vez e devolve tudo o que dá para tirar dela."""
    with Image.open(caminho) as bruta:
        exif = ler_exif(bruta)
        imagem = ImageOps.exif_transpose(bruta)
        imagem.load()
    largura, altura = imagem.size
    miniatura = salvar_miniatura(imagem, destino_miniatura)
    return {
        **exif,
        "largura": largura,
        "altura": altura,
        "dhash": dhash(miniatura),
        "nitidez": nitidez(imagem),
        "miniatura": miniatura,
    }


def analisar_video(caminho: Path, destino_miniatura: Path) -> dict:
    """Duração e um quadro do meio do vídeo como miniatura."""
    captura = cv2.VideoCapture(str(caminho))
    try:
        if not captura.isOpened():
            raise ValueError("vídeo não abriu")
        quadros = captura.get(cv2.CAP_PROP_FRAME_COUNT) or 0
        fps = captura.get(cv2.CAP_PROP_FPS) or 0
        duracao = quadros / fps if fps > 0 else None
        largura = int(captura.get(cv2.CAP_PROP_FRAME_WIDTH)) or None
        altura = int(captura.get(cv2.CAP_PROP_FRAME_HEIGHT)) or None
        captura.set(cv2.CAP_PROP_POS_FRAMES, min(quadros / 2, (fps or 30) * 1.0) if quadros else 0)
        ok, quadro = captura.read()
    finally:
        captura.release()
    miniatura = None
    if ok:
        imagem = Image.fromarray(cv2.cvtColor(quadro, cv2.COLOR_BGR2RGB))
        miniatura = salvar_miniatura(imagem, destino_miniatura)
    return {"duracao": duracao, "largura": largura, "altura": altura, "miniatura": miniatura}


# Google Takeout: cada foto vem com um .json ao lado (às vezes com o nome
# cortado ou como "foto.jpg.supplemental-metadata.json"). O campo "title"
# guarda o nome original da foto, então o casamento é por pasta + título.
_SUFIXO_EDITADO = re.compile(r"-(editado|edited)(?=\.[^.]+$)", re.IGNORECASE)


def ler_json_takeout(caminho: Path) -> tuple[str, dict] | None:
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(dados, dict) or "title" not in dados:
        return None
    tirada = (dados.get("photoTakenTime") or {}).get("timestamp")
    geo = dados.get("geoData") or {}
    lat, lng = geo.get("latitude"), geo.get("longitude")
    info = {"data_foto": float(tirada) if tirada else None}
    if lat and lng:
        info["lat"], info["lng"] = float(lat), float(lng)
    # Pessoas marcadas no Google Fotos (só as que o usuário deu nome).
    nomes = [str(p.get("name")).strip() for p in dados.get("people") or [] if isinstance(p, dict) and p.get("name")]
    if nomes:
        info["pessoas"] = sorted(set(nomes))
    return str(dados["title"]).lower(), info


# Datas no nome do arquivo, do mais específico ao mais solto:
# Steam "20201211093104_1.jpg", celular "Screenshot_20240101-101010",
# "IMG_20230527_141500", "PXL_20230527_141500123".
_DATA_NO_NOME = [
    re.compile(r"(?<!\d)(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})(\d{2})(?!\d)"),
    re.compile(r"(?<!\d)(\d{4})(\d{2})(\d{2})[-_](\d{2})(\d{2})(\d{2})"),    re.compile(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)"),   # só o dia ("2017-07-20_975.jpg"): meio-dia
]


def data_do_nome(nome_arquivo: str) -> float | None:
    """Data e hora escritas no nome (Steam, celulares), quando o arquivo não
    tem EXIF; None se não houver ou não for uma data válida."""
    for padrao in _DATA_NO_NOME:
        achado = padrao.search(nome_arquivo)
        if not achado:
            continue
        partes = [int(g) for g in achado.groups()]
        try:
            data = datetime(*partes) if len(partes) == 6 else datetime(*partes, 12)
        except ValueError:
            continue
        if 1990 <= data.year <= datetime.now().year + 1:
            return data.timestamp()
    return None


def chave_takeout(nome_arquivo: str) -> str:
    """Nome usado para achar o .json: foto editada usa o .json da original."""
    return _SUFIXO_EDITADO.sub("", nome_arquivo).lower()
