"""Catálogo de categorias: única fonte para backend e interface.

`prompts` são as descrições em inglês que o CLIP compara com cada foto
(classificação zero-shot). Categorias sem prompts são decididas por regra
(duração do vídeo, hash, nitidez, metadados). `variantes`: outros conjuntos de
prompts da mesma categoria, cada um com o seu vetor (a média de prompts muito
diferentes, tela de celular e jogo 3D, não parece com nenhum dos dois).
"""

GRUPOS = [
    # id, nome, lado da tela, cor (paleta de categorias da GAIA)
    {"id": "pessoas", "nome": "Pessoas", "lado": "esquerda", "cor": "#9cc9ea"},
    {"id": "momentos", "nome": "Momentos", "lado": "esquerda", "cor": "#e59fb8"},
    {"id": "lugares", "nome": "Lugares", "lado": "esquerda", "cor": "#8fcf9f"},
    {"id": "utilitarios", "nome": "Utilitários", "lado": "esquerda", "cor": "#b9a7e0"},
    {"id": "videos", "nome": "Vídeos", "lado": "direita", "cor": "#7fc4c0"},
    {"id": "limpeza", "nome": "Limpeza", "lado": "direita", "cor": "#e9a35f"},
]

CATEGORIAS = [
    {"id": "selfies", "nome": "Selfies", "grupo": "pessoas", "info": "Foto tirada pela própria pessoa, rosto de perto.",
     "prompts": ["a selfie", "a close-up selfie of a person's face taken with a phone", "a mirror selfie"]},
    {"id": "grupos", "nome": "Grupos", "grupo": "pessoas", "info": "Três ou mais pessoas na mesma foto.",
     "prompts": ["a group photo of several people", "a group of friends posing together"]},
    {"id": "retratos", "nome": "Retratos", "grupo": "pessoas", "info": "Uma ou duas pessoas, tirada por outra pessoa.",
     "prompts": ["a portrait photo of a person", "a photo of a couple", "a photo of a child"]},

    {"id": "comida", "nome": "Comida", "grupo": "momentos", "info": "Pratos, bebidas, restaurantes.",
     "prompts": ["a photo of food on a plate", "a photo of a meal at a restaurant", "a photo of a drink"]},
    {"id": "pets", "nome": "Pets", "grupo": "momentos", "info": "Cachorros, gatos e outros animais.",
     "prompts": ["a photo of a dog", "a photo of a cat", "a photo of a pet animal"]},
    {"id": "festas", "nome": "Festas", "grupo": "momentos", "info": "Aniversários, shows, casamentos, comemorações.",
     "prompts": ["a photo of a birthday party", "a photo of a concert", "a photo of a wedding", "a photo of a celebration with decorations"]},
    # Fotos de rolê que o THOTH traz dos grupos do WhatsApp (pedido do usuário, 2026-12-05:
    # "So leva p o CLIO, p uma area separada, ai la eu apago as q n quero").
    {"id": "whatsapp", "nome": "WhatsApp", "grupo": "momentos",
     "info": "Fotos e vídeos dos rolês que o THOTH trouxe dos grupos. Exclua o que não quiser.", "prompts": []},
    {"id": "dia_a_dia", "nome": "Dia a dia", "grupo": "momentos", "info": "O que a IA não encaixou com confiança em outra categoria.",
     "prompts": []},

    {"id": "paisagens", "nome": "Paisagens", "grupo": "lugares", "info": "Natureza, praia, céu, montanha.",
     "prompts": ["a landscape photo of nature", "a photo of a beach and the sea", "a photo of the sky at sunset", "a photo of mountains"]},
    {"id": "cidade", "nome": "Cidade", "grupo": "lugares", "info": "Ruas, prédios, monumentos.",
     "prompts": ["a photo of a city street", "a photo of buildings", "a photo of a famous landmark"]},
    {"id": "viagens", "nome": "Viagens", "grupo": "lugares", "info": "Fotos com GPS longe do lugar onde você mais tira fotos.",
     "prompts": []},

    # Jogos virou parte de Prints (pedido do usuário, 2026-12-01: "Pq ainda tem
    # diferença de Print e Jogos? Não é a msm coisa?"); a coleção de cada jogo
    # continua em Coleções.
    {"id": "prints", "nome": "Prints", "grupo": "utilitarios", "info": "Capturas de tela: celular, computador e jogos (as da pasta Steam sempre).",
     "prompts": ["a screenshot of a phone screen", "a screenshot of a computer screen", "a screenshot of a chat conversation"],
     "variantes": [["a screenshot of a video game", "a video game screenshot with a HUD and menus",
                    "a screenshot of a 3D video game"]]},
    {"id": "documentos", "nome": "Documentos", "grupo": "utilitarios", "info": "Papéis, recibos, notas fiscais, quadros.",
     "prompts": ["a photo of a document", "a photo of a receipt", "a photo of handwritten notes", "a photo of a whiteboard"]},
    {"id": "artes", "nome": "Artes", "grupo": "utilitarios", "info": "Ilustrações, desenhos, memes e figurinhas.",
     "prompts": ["a meme with text", "a cartoon illustration", "an anime drawing", "a sticker", "digital art",
                 "an anime illustration of a character", "fan art", "a pencil sketch"]},

    {"id": "video_curto", "nome": "Curtos", "grupo": "videos", "info": "Até 10 segundos.", "prompts": []},
    {"id": "video_medio", "nome": "Médios", "grupo": "videos", "info": "De 10 a 60 segundos.", "prompts": []},
    {"id": "video_longo", "nome": "Longos", "grupo": "videos", "info": "Mais de 60 segundos.", "prompts": []},

    {"id": "duplicatas", "nome": "Duplicatas", "grupo": "limpeza", "info": "Cópia idêntica de outro arquivo (SHA-256). A primeira cópia fica na categoria dela.", "prompts": []},
    {"id": "quase_iguais", "nome": "Quase iguais", "grupo": "limpeza", "info": "Rajadas e fotos parecidas. A mais nítida de cada grupo fica na categoria dela.", "prompts": []},
    {"id": "borradas", "nome": "Borradas", "grupo": "limpeza", "info": "Fotos tremidas ou fora de foco.", "prompts": []},
    {"id": "outros", "nome": "Outros arquivos", "grupo": "limpeza", "info": "Arquivos que não são foto nem vídeo, ou que não abriram.", "prompts": []},
]

POR_ID = {c["id"]: c for c in CATEGORIAS}
# Capturas de tela: foto com câmera não entra nelas (é foto de uma tela).
CATEGORIAS_TELA = {"prints"}
GRUPO_POR_ID = {g["id"]: g for g in GRUPOS}


# Grupos onde o usuário pode criar categoria (vídeos e limpeza são por regra).
GRUPOS_DO_USUARIO = ("pessoas", "momentos", "lugares", "utilitarios")
USUARIO: list[dict] = []   # categorias criadas pelo usuário (tabela categorias_usuario)


def definir_do_usuario(linhas) -> None:
    """Categorias criadas pelo usuário (pedido, 2026-11-28: "quero poder criar
    categorias, as vezes eu tiro foto de desenhos q desenhei"). Sem prompts:
    a IA não põe nada nelas; entram só pelo Mudar/Confirmar (categoria manual)."""
    for antiga in USUARIO:
        POR_ID.pop(antiga["id"], None)
    USUARIO[:] = [{"id": l["id"], "nome": l["nome"], "grupo": l["grupo"], "info": "Categoria sua: a IA não põe fotos aqui.",
                   "prompts": [], "propria": True} for l in linhas]
    POR_ID.update({c["id"]: c for c in USUARIO})


def id_novo(nome: str, existentes) -> str:
    """`u_<nome sem acento>`, com sufixo se já existir."""
    import re
    import unicodedata
    base = "u_" + re.sub(r"[^a-z0-9]+", "_", unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().lower()).strip("_")
    candidato, n = base, 2
    while candidato in existentes:
        candidato, n = f"{base}_{n}", n + 1
    return candidato


def pasta_destino(categoria_id: str) -> str:
    """Caminho relativo dentro de `Clio/`: `<Grupo>/<Categoria>`."""
    categoria = POR_ID[categoria_id]
    return f"{GRUPO_POR_ID[categoria['grupo']]['nome']}/{categoria['nome']}"


def catalogo_publico() -> dict:
    """O que a interface precisa para desenhar os cards."""
    return {
        "grupos": GRUPOS,
        "categorias": [{k: v for k, v in c.items() if k not in ("prompts", "variantes")} for c in CATEGORIAS + USUARIO],
    }
