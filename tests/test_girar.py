from PIL import Image, ImageOps

from clio.midia import girar_arquivo


def _orientacao(caminho):
    with Image.open(caminho) as imagem:
        return imagem.getexif().get(274, 1)


def _tamanho_exibido(caminho):
    with Image.open(caminho) as imagem:
        return ImageOps.exif_transpose(imagem).size


def test_jpeg_gira_pela_orientacao_sem_recomprimir(tmp_path):
    foto = tmp_path / "a.jpg"
    Image.new("RGB", (40, 20), "red").save(foto, quality=90)
    with Image.open(foto) as imagem:
        pixels_antes = imagem.tobytes()
    girar_arquivo(foto, horario=True)
    assert _orientacao(foto) == 6 and _tamanho_exibido(foto) == (20, 40)
    with Image.open(foto) as imagem:
        assert imagem.tobytes() == pixels_antes          # os pixels gravados não mudam
    girar_arquivo(foto, horario=True)
    assert _orientacao(foto) == 3
    girar_arquivo(foto, horario=False)
    girar_arquivo(foto, horario=False)
    assert _orientacao(foto) == 1


def test_png_gira_os_pixels(tmp_path):
    foto = tmp_path / "a.png"
    imagem = Image.new("RGB", (40, 20), "white")
    imagem.putpixel((0, 0), (255, 0, 0))
    imagem.save(foto)
    girar_arquivo(foto, horario=True)
    with Image.open(foto) as girada:
        assert girada.size == (20, 40)
        assert girada.getpixel((19, 0)) == (255, 0, 0)   # canto superior esquerdo vai para o direito


def test_formato_sem_giro(tmp_path):
    video = tmp_path / "a.mp4"
    video.write_bytes(b"x")
    try:
        girar_arquivo(video, horario=True)
    except ValueError:
        return
    raise AssertionError("deveria recusar")


def test_analise_girar_atualiza_o_registro(tmp_path, monkeypatch):
    from clio import analise as modulo
    from clio.analise import Analise
    from clio.banco import Banco

    monkeypatch.setattr(modulo, "caminho_miniatura", lambda sha: tmp_path / "mini" / f"{sha}.jpg")
    raiz = tmp_path / "Fotos"
    raiz.mkdir()
    foto = raiz / "a.jpg"
    Image.new("RGB", (40, 20), "red").save(foto)
    banco = Banco(tmp_path / "clio.db")
    banco.salvar_arquivo({"caminho": str(foto), "raiz": str(raiz), "nome": "a.jpg", "tamanho": 1, "mtime": 0.0,
                          "tipo": "foto", "sha256": "antigo", "largura": 40, "altura": 20, "data_foto": 123.0})
    arquivo_id = banco.consultar("SELECT id FROM arquivos")[0]["id"]
    Analise(banco, clip=None).girar(arquivo_id, horario=True)
    linha = banco.consultar("SELECT * FROM arquivos WHERE id = ?", (arquivo_id,))[0]
    assert (linha["largura"], linha["altura"]) == (20, 40)
    assert linha["sha256"] != "antigo" and linha["data_foto"] == 123.0   # a data do Takeout fica
    assert (tmp_path / "mini" / f"{linha['sha256']}.jpg").exists()
