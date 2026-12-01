"""CLIP local (ONNX Runtime): classificação zero-shot e embeddings.

O modelo de imagem roda na placa de vídeo pelo DirectML (qualquer GPU no
Windows, sem PyTorch nem CUDA); o de texto roda na CPU, só uma vez por
inicialização, para os prompts das categorias. Os arquivos (~420 MB) são
baixados do Hugging Face na primeira vez e ficam em `data/modelos/`.
"""

import logging
import ssl
import threading
from pathlib import Path

import httpx
import numpy as np
import truststore
from PIL import Image

from clio.categorias import CATEGORIAS, CATEGORIAS_TELA, POR_ID
from clio.config import PASTA_MODELOS

log = logging.getLogger("clio.ia")

REPOSITORIO = "https://huggingface.co/Xenova/clip-vit-base-patch32/resolve/main"
ARQUIVOS = {
    "visao": "onnx/vision_model.onnx",
    "texto": "onnx/text_model_quantized.onnx",
    "tokenizer": "tokenizer.json",
}
_MEDIA = np.array([0.48145466, 0.4578275, 0.40821073], dtype=np.float32)
_DESVIO = np.array([0.26862954, 0.26130258, 0.27577711], dtype=np.float32)
_ESCALA_LOGIT = 100.0
LADO = 224


def _normalizar(vetores: np.ndarray) -> np.ndarray:
    return vetores / np.linalg.norm(vetores, axis=-1, keepdims=True).clip(min=1e-8)


def preparar(imagem: Image.Image) -> np.ndarray:
    """Redimensiona o lado menor para 224, corta o centro e normaliza (CHW)."""
    imagem = imagem.convert("RGB")
    largura, altura = imagem.size
    escala = LADO / min(largura, altura)
    imagem = imagem.resize((max(LADO, round(largura * escala)), max(LADO, round(altura * escala))),
                           Image.Resampling.BICUBIC)
    largura, altura = imagem.size
    esquerda, topo = (largura - LADO) // 2, (altura - LADO) // 2
    imagem = imagem.crop((esquerda, topo, esquerda + LADO, topo + LADO))
    matriz = (np.asarray(imagem, dtype=np.float32) / 255.0 - _MEDIA) / _DESVIO
    return matriz.transpose(2, 0, 1)


class Clip:
    """Carrega sob demanda; `estado` mostra o andamento para a interface."""

    def __init__(self, pasta: Path = PASTA_MODELOS):
        self.pasta = pasta
        self.estado = "desligada"   # desligada | baixando | carregando | pronta | erro
        self.dispositivo = None
        self.detalhe = ""
        self._lock = threading.Lock()
        self._visao = None
        self._textos = None          # [n_categorias_com_prompt, 512]
        self._sessao_texto = None
        self._tokenizer = None
        self._categorias: list[str] = []

    # --- download -------------------------------------------------------
    def _baixar(self) -> None:
        self.pasta.mkdir(parents=True, exist_ok=True)
        for relativo in ARQUIVOS.values():
            destino = self.pasta / Path(relativo).name
            if destino.exists():
                continue
            self.estado = "baixando"
            parcial = destino.with_suffix(destino.suffix + ".parcial")
            # Certificados do Windows: redes com inspeção SSL usam uma CA própria
            # que o certifi (padrão do httpx) não conhece.
            contexto = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            with httpx.stream("GET", f"{REPOSITORIO}/{relativo}", follow_redirects=True, timeout=60,
                              verify=contexto) as resposta:
                resposta.raise_for_status()
                total = int(resposta.headers.get("content-length") or 0)
                baixado = 0
                with open(parcial, "wb") as arquivo:
                    for bloco in resposta.iter_bytes(1 << 20):
                        arquivo.write(bloco)
                        baixado += len(bloco)
                        if total:
                            self.detalhe = f"{destino.name}: {baixado * 100 // total}%"
            parcial.replace(destino)

    # --- carga ----------------------------------------------------------
    def carregar(self) -> bool:
        with self._lock:
            if self._visao is not None:
                return True
            try:
                import onnxruntime as ort
                from tokenizers import Tokenizer

                self._baixar()
                self.estado = "carregando"
                self.detalhe = ""
                provedores = [p for p in ("DmlExecutionProvider", "CPUExecutionProvider")
                              if p in ort.get_available_providers()]
                opcoes = ort.SessionOptions()
                opcoes.log_severity_level = 3
                self._visao = ort.InferenceSession(str(self.pasta / "vision_model.onnx"), opcoes, providers=provedores)
                self.dispositivo = "GPU" if self._visao.get_providers()[0] == "DmlExecutionProvider" else "CPU"
                self._sessao_texto = ort.InferenceSession(str(self.pasta / "text_model_quantized.onnx"), opcoes,
                                                          providers=["CPUExecutionProvider"])
                self._tokenizer = Tokenizer.from_file(str(self.pasta / "tokenizer.json"))
                self._textos = self._codificar_textos()
                self.estado = "pronta"
                return True
            except Exception as erro:  # sem internet, modelo corrompido, GPU recusada...
                log.exception("IA indisponível")
                self._visao = None
                self.estado = "erro"
                self.detalhe = str(erro)[:200]
                return False

    def vetor_texto(self, prompts: list[str]) -> np.ndarray:
        """Média normalizada dos prompts ("prompt ensembling", o método do
        artigo do CLIP). Precisa da IA carregada (`carregar`)."""
        sessao = self._sessao_texto
        nomes = {e.name for e in sessao.get_inputs()}
        vetores = []
        for prompt in prompts:
            ids = np.array([self._tokenizer.encode(prompt).ids], dtype=np.int64)
            entradas = {"input_ids": ids}
            if "attention_mask" in nomes:
                entradas["attention_mask"] = np.ones_like(ids)
            saida = dict(zip([o.name for o in sessao.get_outputs()], sessao.run(None, entradas)))
            vetores.append(saida["text_embeds"][0])
        return _normalizar(_normalizar(np.array(vetores, dtype=np.float32)).mean(axis=0))

    def _codificar_textos(self) -> np.ndarray:
        """Um vetor por conjunto de prompts (o da categoria e as variantes);
        uma categoria com variante aparece mais de uma vez em `_categorias`."""
        conjuntos = [(c["id"], p) for c in CATEGORIAS if c["prompts"] for p in [c["prompts"], *c.get("variantes", [])]]
        self._categorias = [i for i, _ in conjuntos]
        return np.array([self.vetor_texto(p) for _, p in conjuntos], dtype=np.float32)

    # --- uso ------------------------------------------------------------
    def embeddings(self, imagens: list[Image.Image]) -> np.ndarray:
        lote = np.stack([preparar(i) for i in imagens]).astype(np.float32)
        nome_saida = "image_embeds"
        saida = self._visao.run([nome_saida], {self._visao.get_inputs()[0].name: lote})[0]
        return _normalizar(saida.astype(np.float32))

    def classificar(self, embeddings: np.ndarray, com_camera: list[bool] | None = None) -> list[tuple[str, float]]:
        """Para cada foto: (categoria, confiança = probabilidade do softmax).

        Foto com câmera que a IA acha que é tela (print ou jogo): se, sem as
        categorias de tela, ela é de pessoa (selfie no escuro, retrato com luz
        de jogo), fica nessa; senão segue como tela e a regra de
        `categoria_final` a manda para Dia a dia (foto de um monitor)."""
        logits = _ESCALA_LOGIT * embeddings @ self._textos.T
        resultado = _melhores(logits, self._categorias)
        tela = np.array([c in CATEGORIAS_TELA for c in self._categorias])
        for n, (categoria, _) in enumerate(resultado):
            if com_camera and com_camera[n] and categoria in CATEGORIAS_TELA:
                sem_tela = _melhores(np.where(tela, -np.inf, logits[n:n + 1]), self._categorias)[0]
                if POR_ID[sem_tela[0]]["grupo"] == "pessoas":
                    resultado[n] = sem_tela
        return resultado

    @staticmethod
    def assinatura() -> str:
        """Muda quando os prompts mudam: aí a classificação salva é refeita."""
        import hashlib
        import json
        prompts = {c["id"]: [c["prompts"], *c.get("variantes", [])] for c in CATEGORIAS if c["prompts"]}
        return hashlib.sha1(json.dumps(prompts, sort_keys=True).encode()).hexdigest()[:12]


def _melhores(logits: np.ndarray, categorias: list[str]) -> list[tuple[str, float]]:
    """Categoria mais provável de cada foto; as variantes de uma categoria
    somam a probabilidade."""
    logits = logits - logits.max(axis=1, keepdims=True)
    probabilidades = np.exp(logits)
    probabilidades /= probabilidades.sum(axis=1, keepdims=True)
    ids = list(dict.fromkeys(categorias))
    if len(ids) != len(categorias):
        probabilidades = np.stack([probabilidades[:, [n for n, c in enumerate(categorias) if c == i]].sum(axis=1)
                                   for i in ids], axis=1)
    return [(ids[i], float(linha[i])) for i, linha in zip(probabilidades.argmax(axis=1), probabilidades)]
