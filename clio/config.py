"""Caminhos e configuração da CLIO."""

import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PASTA_DADOS = Path(os.environ.get("CLIO_DADOS", RAIZ / "data"))
CAMINHO_BANCO = PASTA_DADOS / "clio.db"
PASTA_MINIATURAS = PASTA_DADOS / "miniaturas"
PASTA_MODELOS = PASTA_DADOS / "modelos"
PASTA_WEB = Path(__file__).resolve().parent / "web"

HOST = os.environ.get("CLIO_HOST", "127.0.0.1")
PORTA = int(os.environ.get("CLIO_PORTA", "8795"))

# HESTIA: a única que fala com a conta da Steam (capturas da nuvem).
URL_HESTIA = os.environ.get("CLIO_HESTIA", "http://127.0.0.1:8770")

# Pasta criada dentro da pasta escolhida para receber os arquivos organizados.
# A varredura sempre pula essa pasta.
NOME_PASTA_SAIDA = "Clio"

EXTENSOES_FOTO = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".heic", ".heif", ".avif", ".tif", ".tiff"}
EXTENSOES_VIDEO = {".mp4", ".mov", ".m4v", ".3gp", ".webm", ".mkv", ".avi", ".mts"}
ARQUIVOS_SISTEMA = {"desktop.ini", "thumbs.db", ".ds_store"}

LADO_MINIATURA = 256

# Limiares de classificação. Calibrados à mão; ajustar com fotos reais.
LIMIAR_CONFIANCA_IA = 0.25       # abaixo disso a foto vai para "Dia a dia" (0,30 deixava retratos reais lá)
LIMIAR_NITIDEZ = 60.0            # variância do Laplaciano numa versão de 512 px
DISTANCIA_VIAGEM_KM = 150.0      # distância da "casa" (lugar com mais fotos)
RAJADA_SEGUNDOS = 30             # fotos com até 30 s de diferença...
RAJADA_DHASH_MAX = 12            # ...e diferença de imagem até 12 bits (de 64)
RAJADA_SIMILARIDADE_IA = 0.92    # ou embeddings do CLIP quase iguais
# Mesma cena num intervalo maior (pedido do usuário, 2026-12-01: selfies na
# rede tiradas ao longo de 5 minutos ficavam em grupos separados ou de fora).
# Medido: +176 fotos em quase iguais; só entre fotos que não são print.
CENA_SEGUNDOS = 180
CENA_SIMILARIDADE_IA = 0.90
RAJADA_CLIP_MINIMO = 0.84        # dHash parecido com CLIP abaixo disto é outra cena (imagem escura engana o dHash)
COPIA_DHASH_REDUZIDA = 2         # a mesma foto em resolução menor (WhatsApp): dHash a até 2 bits
COPIA_DIFERENCA_PIXELS = 1.6     # ...ou miniaturas iguais nos pixels (0 a 255; a mesma foto dá até 1,4, outra foto 9+)
COPIA_SIMILARIDADE_IA = 0.995    # mesma foto recomprimida (cópia do Google): mesma resolução, dHash igual e CLIP acima disto
RAJADA_DHASH_COPIA = 4           # a mesma foto em duas rajadas (cópia reenviada): juntam num grupo
PARECIDA_SIMILARIDADE_IA = 0.95  # mesma cena em qualquer data (cortada, editada, baixada de novo); prints de jogo ficam de fora
EXPOSICAO_TOLERANCIA = 0.15      # pixels perdidos (pretos ou brancos) além da melhor do grupo: mal exposta
