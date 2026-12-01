import numpy as np

from clio import classificacao as c


def _foto(**extra):
    base = {"tipo": "foto", "nome": "IMG_1.jpg", "camera": "Samsung", "largura": 4000, "altura": 3000,
            "categoria_ia": "comida", "confianca": 0.8, "nitidez": 500.0, "lat": None, "lng": None}
    return {**base, **extra}


def _final(arquivo, duplicata=False, rajada=False, casa=None):
    return c.categoria_final(arquivo, duplicata=duplicata, rajada_descartada=rajada, casa=casa)


def test_videos_por_duracao():
    assert c.categoria_video(4) == "video_curto"
    assert c.categoria_video(30) == "video_medio"
    assert c.categoria_video(61) == "video_longo"
    assert c.categoria_video(None) == "video_curto"


def test_print_pelo_nome_e_pelo_formato():
    assert c.parece_print("Screenshot_2024.png", None, 100, 100)
    assert c.parece_print("Captura de tela 2024.jpg", None, None, None)
    assert c.parece_print("IMG_9.png", None, 1080, 2400)          # 20:9 sem câmera
    assert not c.parece_print("IMG_9.png", "Apple", 1080, 2400)   # tem câmera
    assert not c.parece_print("IMG_9.jpg", None, 1080, 2400)      # JPEG


def test_precedencia_das_regras():
    assert _final(_foto(categoria_manual="pets"), duplicata=True) == "pets"
    assert _final(_foto(), duplicata=True) == "duplicatas"
    assert _final(_foto(), rajada=True) == "quase_iguais"
    assert _final(_foto(erro="não abriu")) == "outros"
    assert _final({"tipo": "outro", "nome": "a.txt"}) == "outros"


def test_confianca_baixa_vira_dia_a_dia():
    assert _final(_foto(confianca=0.1)) == "dia_a_dia"
    assert _final(_foto()) == "comida"


def test_borradas():
    assert _final(_foto(nitidez=20.0)) == "borradas"
    # texto e céu podem ter pouca nitidez...
    assert _final(_foto(categoria_ia="documentos", nitidez=20.0)) == "documentos"
    # ...mas muito borrado vale para tudo
    assert _final(_foto(categoria_ia="documentos", nitidez=3.0)) == "borradas"


def test_viagem_pelo_gps():
    casa = (-23.55, -46.63)   # São Paulo
    assert _final(_foto(lat=35.68, lng=139.76), casa=casa) == "viagens"    # Tóquio
    assert _final(_foto(lat=-23.56, lng=-46.65), casa=casa) == "comida"    # perto de casa
    assert _final(_foto(lat=35.68, lng=139.76, categoria_ia="selfies"), casa=casa) == "selfies"


def test_casa_e_a_regiao_com_mais_fotos():
    pontos = [(-23.55, -46.63)] * 5 + [(35.68, 139.76)] * 2
    lat, lng = c.calcular_casa(pontos)
    assert abs(lat + 23.55) < 0.01 and abs(lng + 46.63) < 0.01


def test_rajadas_e_melhor_foto():
    vetor = np.ones(4, dtype=np.float32) / 2
    fotos = [
        {"id": 1, "data_foto": 100, "dhash": "ffff0000ffff0000", "nitidez": 300, "embedding": vetor},
        {"id": 2, "data_foto": 102, "dhash": "ffff0000ffff0001", "nitidez": 900, "embedding": vetor},
        {"id": 3, "data_foto": 104, "dhash": "0000ffff0000ffff", "nitidez": 100, "embedding": vetor},  # parecida pela IA
        {"id": 4, "data_foto": 500, "dhash": "ffff0000ffff0000", "nitidez": 100, "embedding": vetor},  # muito depois
    ]
    grupos = c.agrupar_rajadas(fotos)
    assert grupos == {1: 1, 2: 1, 3: 1}
    assert c.melhores_das_rajadas(fotos, grupos) == {2}


def test_rajadas_com_a_mesma_foto_viram_um_grupo():
    # A rajada original e a mesma rajada reenviada dias depois (WhatsApp).
    fotos = [
        {"id": 1, "data_foto": 100, "dhash": "ffff0000ffff0000"},
        {"id": 2, "data_foto": 102, "dhash": "ffff0000ffff00ff"},
        {"id": 3, "data_foto": 900_000, "dhash": "ffff0000ffff0001"},   # cópia da 1
        {"id": 4, "data_foto": 900_001, "dhash": "ffff0000ffff00fe"},
        {"id": 5, "data_foto": 950_000, "dhash": "0000ffff0000ffff"},   # outra rajada, sem cópia
        {"id": 6, "data_foto": 950_001, "dhash": "0000ffff0000fffe"},
    ]
    assert c.agrupar_rajadas(fotos) == {1: 1, 2: 1, 3: 1, 4: 1, 5: 5, 6: 5}


def test_mesma_foto_recomprimida_tem_a_mesma_chave_de_copia():
    a = np.array([1, 0, 0, 0], dtype=np.float32)
    b = np.array([0.96, 0.28, 0, 0], dtype=np.float32)   # print parecido, mas outro (0,96)
    base = {"erro": None, "largura": 1364, "altura": 768, "dhash": "ffff0000ffff0000"}
    linhas = [
        {**base, "id": 1, "sha256": "S1", "embedding": a},        # print da Steam
        {**base, "id": 2, "sha256": "S2", "embedding": a},        # cópia do Google
        {**base, "id": 3, "sha256": "S3", "embedding": b},
        {**base, "id": 4, "sha256": "S4", "embedding": a, "largura": 800},
    ]
    assert c.chaves_de_copia(linhas) == {1: "S1", 2: "S1", 3: "S3", 4: "S4"}


def test_mesma_foto_reduzida_tem_a_mesma_chave_de_copia():
    a = np.array([1, 0, 0, 0], dtype=np.float32)
    perto = np.array([0.996, 0.089, 0, 0], dtype=np.float32)   # a mesma foto reduzida (0,996)
    irma = np.array([0.996, -0.089, 0, 0], dtype=np.float32)   # foto da rajada: 0,996 com a original, 0,98 com a reduzida
    linhas = [
        {"id": 1, "sha256": "S1", "erro": None, "largura": 3456, "altura": 4608, "dhash": "ed731e563ea60423", "embedding": a},
        {"id": 2, "sha256": "S2", "erro": None, "largura": 864, "altura": 1152, "dhash": "ed731e563ea60422", "embedding": perto},
        # mesma resolução e dHash a 1 bit: foto da rajada, não cópia
        {"id": 3, "sha256": "S3", "erro": None, "largura": 3456, "altura": 4608, "dhash": "ed731e563ea60421", "embedding": irma},
        # outra proporção
        {"id": 4, "sha256": "S4", "erro": None, "largura": 1152, "altura": 1152, "dhash": "ed731e563ea60423", "embedding": a},
    ]
    chaves = c.chaves_de_copia(linhas)
    assert chaves[1] == chaves[2] == "S1"
    assert chaves[3] == "S3" and chaves[4] == "S4"


def test_reduzida_confirmada_pelos_pixels_com_proporcao_arredondada_diferente():
    a = np.array([1, 0, 0, 0], dtype=np.float32)
    b = np.array([0.988, 0.154, 0, 0], dtype=np.float32)   # CLIP 0,988: abaixo de 0,995
    linhas = [
        {"id": 1, "sha256": "S1", "erro": None, "largura": 4128, "altura": 2322, "dhash": "ed731e563ea60423", "embedding": a},
        {"id": 2, "sha256": "S2", "erro": None, "largura": 1032, "altura": 581, "dhash": "ed731e563ea60423", "embedding": b},
        {"id": 3, "sha256": "S3", "erro": None, "largura": 2064, "altura": 1161, "dhash": "ed731e563ea60423",
         "embedding": np.array([0.988, -0.154, 0, 0], dtype=np.float32)},
    ]
    pixels = {"S1": 0.0, "S2": 0.8, "S3": 12.0}   # S3: outra foto
    diferenca = lambda x, y: abs(pixels[x["sha256"]] - pixels[y["sha256"]])  # noqa: E731
    chaves = c.chaves_de_copia(linhas, diferenca)
    assert chaves[1] == chaves[2] == "S1" and chaves[3] == "S3"
    assert c.chaves_de_copia(linhas)[2] == "S2"   # sem os pixels, o CLIP sozinho não basta


def test_duplicata_fica_com_a_maior_resolucao(tmp_path):
    from clio.analise import Analise

    raiz = tmp_path / "Fotos"
    linhas = [
        {"id": 1, "caminho": str(raiz / "Steam/pequena.jpg"), "sha256": "S", "erro": None, "tamanho": 900, "largura": 864, "altura": 1152},
        {"id": 2, "caminho": str(raiz / "Google Fotos/Fotos de 2023/grande.jpg"), "sha256": "S2", "erro": None, "tamanho": 700, "largura": 3456, "altura": 4608},
    ]
    duplicatas, _, _ = Analise.resolver_copias(linhas, raiz, {}, {1: "S", 2: "S"})
    assert duplicatas == {1}   # a maior resolução fica, mesmo vindo de uma origem de menor prioridade


def test_rajada_compara_com_toda_a_janela():
    # A, X (diferente), B: A e B parecidas ficam no mesmo grupo.
    fotos = [
        {"id": 1, "data_foto": 100, "dhash": "ffff0000ffff0000"},
        {"id": 2, "data_foto": 105, "dhash": "0f0f0f0f0f0f0f0f"},
        {"id": 3, "data_foto": 110, "dhash": "ffff0000ffff0001"},
    ]
    assert c.agrupar_rajadas(fotos) == {1: 1, 3: 1}


def test_mesma_cena_em_poucos_minutos_so_entre_as_soltas():
    # Selfies na rede: 0,91 de semelhança, 2 minutos depois (fora da rajada de 30 s).
    a = np.array([1, 0, 0, 0], dtype=np.float32)
    b = np.array([0.91, 0.4146, 0, 0], dtype=np.float32)
    outra_pose = np.array([0.80, -0.60, 0, 0], dtype=np.float32)      # 0,80 com a; 0,48 com b
    fotos = [
        {"id": 1, "data_foto": 100, "dhash": "ffff0000ffff0000", "embedding": a},
        {"id": 2, "data_foto": 220, "dhash": "0f0f0f0f0f0f0f0f", "embedding": b},
        {"id": 3, "data_foto": 330, "dhash": "f0f0f0f0f0f0f0f0", "embedding": outra_pose},
        # 0,92 com a 2, mas 4 min e 40 s depois dela: fora da janela.
        {"id": 4, "data_foto": 500, "dhash": "00ff00ff00ff00ff", "embedding": np.array([0.672, 0.74, 0, 0], dtype=np.float32)},
    ]
    assert c.agrupar_rajadas(fotos, soltas={1, 2, 3, 4}) == {1: 1, 2: 1}
    assert c.agrupar_rajadas(fotos) == {}                                # prints: só a rajada de 30 s vale


def test_mesma_cena_em_outra_data_so_entre_as_soltas():
    a = np.array([1, 0, 0, 0], dtype=np.float32)
    b = np.array([0.97, 0.243, 0, 0], dtype=np.float32)   # 0,97: a mesma cena cortada
    fotos = [
        {"id": 1, "data_foto": 100, "dhash": "ffff0000ffff0000", "embedding": a},
        {"id": 2, "data_foto": 9_000_000, "dhash": "0f0f0f0f0f0f0f0f", "embedding": b},
        {"id": 3, "data_foto": 200_000, "dhash": "f0f0f0f0f0f0f0f0", "embedding": a},   # print: fora da regra
    ]
    assert c.agrupar_rajadas(fotos, soltas={1, 2}) == {1: 1, 2: 1}
    assert c.agrupar_rajadas(fotos) == {}


def test_mal_exposta_e_relativa_ao_grupo():
    assert c.mal_expostas({1: 0.70, 2: 0.75}) == set()   # noite: as duas escuras de propósito
    assert c.mal_expostas({1: 0.05, 2: 0.40}) == {2}
    fotos = [{"id": 1, "nitidez": 900}, {"id": 2, "nitidez": 300}]
    assert c.melhores_das_rajadas(fotos, {1: 1, 2: 1}, {1: 0.6, 2: 0.1}) == {2}


def test_pasta_steam_vai_para_prints_e_tela_com_camera_nao():
    assert c.categoria_final(_foto(categoria_ia="paisagens"), duplicata=False, rajada_descartada=False,
                             casa=None, steam=True) == "prints"
    assert _final(_foto(categoria_ia="prints", confianca=0.9, camera="Samsung")) == "dia_a_dia"   # foto de um monitor
    assert _final(_foto(categoria_ia="prints", confianca=0.9, camera=None)) == "prints"


def test_foto_com_camera_confundida_com_tela_volta_para_pessoas():
    from clio.ia import Clip
    clip = Clip.__new__(Clip)
    clip._categorias = ["selfies", "prints", "comida"]
    clip._textos = np.eye(3, dtype=np.float32)
    selfie_escura = np.array([[0.30, 0.31, 0.0]], dtype=np.float32)   # tela por pouco; sem tela, selfie
    monitor = np.array([[0.0, 0.31, 0.30]], dtype=np.float32)         # sem tela, comida: segue como tela
    assert clip.classificar(selfie_escura, [True])[0][0] == "selfies"
    assert clip.classificar(selfie_escura, [False])[0][0] == "prints"
    assert clip.classificar(monitor, [True])[0][0] == "prints"


def test_variantes_da_mesma_categoria_somam_a_probabilidade():
    from clio.ia import _melhores
    # Sem somar, comida (0.40) ganharia das duas variantes de prints (0.30 cada).
    probabilidades = np.log(np.array([[0.30, 0.30, 0.40]]))
    categoria, confianca = _melhores(probabilidades, ["prints", "prints", "comida"])[0]
    assert categoria == "prints" and abs(confianca - 0.60) < 1e-6


def test_captura_com_nome_de_print_vai_para_prints():
    tela = {"nome": "Screenshot_160306_000.jpg", "camera": None}
    assert _final(_foto(**tela, categoria_ia="prints")) == "prints"
    assert _final(_foto(**tela, categoria_ia="festas")) == "prints"   # print de conversa com foto de festa


def test_categoria_propria_entra_no_catalogo_e_na_pasta():
    from clio import categorias as k
    try:
        k.definir_do_usuario([{"id": k.id_novo("Desenhos à mão", k.POR_ID), "nome": "Desenhos à mão", "grupo": "utilitarios"}])
        assert k.USUARIO[0]["id"] == "u_desenhos_a_mao"
        assert k.pasta_destino("u_desenhos_a_mao") == "Utilitários/Desenhos à mão"
        assert any(c["id"] == "u_desenhos_a_mao" for c in k.catalogo_publico()["categorias"])
        assert k.id_novo("Desenhos à mão", k.POR_ID) == "u_desenhos_a_mao_2"
        # Categoria manual vence a IA: é assim que a foto entra numa categoria própria.
        assert _final(_foto(categoria_manual="u_desenhos_a_mao")) == "u_desenhos_a_mao"
    finally:
        k.definir_do_usuario([])
    assert "u_desenhos_a_mao" not in k.POR_ID
