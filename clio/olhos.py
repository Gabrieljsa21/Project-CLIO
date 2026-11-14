"""Olho fechado (pedido do usuário, 2026-11-14: "ela consegue checar se alguem
da foto ficou com olho fechado?").

MediaPipe Face Landmarker (modelo de ~3,7 MB, CPU): acha os rostos e dá a
nota de piscada de cada olho (blendshapes `eyeBlinkLeft/Right`). Medido na
biblioteca do usuário: olho aberto em rosto grande fica entre 0,25 e 0,33;
óculos escuros e rostos minúsculos dão falso positivo. Por isso:
- só contam rostos com pelo menos 6% da largura da foto e 50 px;
- fechado = piscada >= 0,55 no olho mais fechado;
- é um selo e um critério de preferência na revisão, nunca motivo de descarte.

Calculado sob demanda (~175 ms por foto) e guardado por SHA na tabela `olhos`.
"""

import logging
import ssl
import threading

import httpx
import numpy as np
import truststore
from PIL import Image, ImageOps

from clio.banco import Banco
from clio.config import PASTA_MODELOS

log = logging.getLogger("clio.olhos")

URL_MODELO = ("https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/"
              "float16/1/face_landmarker.task")
ARQUIVO_MODELO = PASTA_MODELOS / "face_landmarker.task"
LIMIAR_FECHADO = 0.55
ROSTO_MIN_FRACAO = 0.06
ROSTO_MIN_PX = 50
LADO_ANALISE = 1280

_detector = None
_lock = threading.Lock()
_lock_detectar = threading.Lock()


def _obter_detector():
    global _detector
    with _lock:
        if _detector is None:
            import mediapipe as mp

            if not ARQUIVO_MODELO.exists():
                ARQUIVO_MODELO.parent.mkdir(parents=True, exist_ok=True)
                contexto = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
                resposta = httpx.get(URL_MODELO, timeout=60, follow_redirects=True, verify=contexto)
                resposta.raise_for_status()
                ARQUIVO_MODELO.write_bytes(resposta.content)
            opcoes = mp.tasks.vision.FaceLandmarkerOptions(
                base_options=mp.tasks.BaseOptions(model_asset_path=str(ARQUIVO_MODELO)),
                output_face_blendshapes=True, num_faces=12, min_face_detection_confidence=0.5)
            _detector = mp.tasks.vision.FaceLandmarker.create_from_options(opcoes)
        return _detector


def analisar(caminho: str) -> dict:
    """{"rostos": n, "fechados": k, "piscada": maior nota entre os rostos contados}."""
    import mediapipe as mp

    with Image.open(caminho) as bruta:
        imagem = ImageOps.exif_transpose(bruta).convert("RGB")
    imagem.thumbnail((LADO_ANALISE, LADO_ANALISE))
    largura = imagem.width
    detector = _obter_detector()
    with _lock_detectar:   # o detector não é seguro entre threads (rotas rodam em paralelo)
        resultado = detector.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.asarray(imagem)))
    rostos = fechados = 0
    pior = 0.0
    for pontos, formas in zip(resultado.face_landmarks, resultado.face_blendshapes):
        xs = [p.x for p in pontos]
        fracao = max(xs) - min(xs)
        if fracao < ROSTO_MIN_FRACAO or fracao * largura < ROSTO_MIN_PX:
            continue   # rosto pequeno demais: nota pouco confiável
        notas = {b.category_name: b.score for b in formas}
        piscada = max(notas.get("eyeBlinkLeft", 0.0), notas.get("eyeBlinkRight", 0.0))
        rostos += 1
        pior = max(pior, piscada)
        if piscada >= LIMIAR_FECHADO:
            fechados += 1
    return {"rostos": rostos, "fechados": fechados, "piscada": round(pior, 3)}


def para_arquivos(banco: Banco, ids: list[int]) -> dict[int, dict]:
    """Resultado por id, calculando só o que ainda não está no cache (por SHA)."""
    if not ids:
        return {}
    linhas = banco.consultar(
        f"SELECT id, caminho, sha256, tipo FROM arquivos WHERE id IN ({','.join('?' * len(ids))})", ids)
    shas = [l["sha256"] for l in linhas if l["sha256"]]
    cache = {l["sha256"]: dict(l) for l in banco.consultar(
        f"SELECT sha256, rostos, fechados, piscada FROM olhos WHERE sha256 IN ({','.join('?' * len(shas))})",
        shas)} if shas else {}
    resultado: dict[int, dict] = {}
    for linha in linhas:
        if linha["tipo"] != "foto" or not linha["sha256"]:
            continue
        if linha["sha256"] not in cache:
            try:
                medida = analisar(linha["caminho"])
            except Exception as erro:   # arquivo sumiu, formato estranho: sem selo
                log.warning("Olhos de %s: %s", linha["caminho"], erro)
                continue
            banco.executar("INSERT OR REPLACE INTO olhos (sha256, rostos, fechados, piscada) VALUES (?, ?, ?, ?)",
                           (linha["sha256"], medida["rostos"], medida["fechados"], medida["piscada"]))
            cache[linha["sha256"]] = medida
        dados = cache[linha["sha256"]]
        resultado[linha["id"]] = {k: dados[k] for k in ("rostos", "fechados", "piscada")}
    return resultado
