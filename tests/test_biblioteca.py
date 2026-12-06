from pathlib import Path

from clio import biblioteca



def test_partes_na_biblioteca_igual_ao_relative_to():
    from pathlib import Path
    from clio.biblioteca import partes_na_biblioteca
    base = Path(r"E:\Fotos")
    for caminho in [r"E:\Fotos\Steam\Jogo\a.png", r"e:\fotos\Celular\b.jpg", r"E:\Fotos", r"E:\Fotos2\c.jpg",
                    r"D:\Outra\d.jpg", r"E:\Fotos\Google Fotos\Fotos de 2020\e.jpg"]:
        try:
            esperado = Path(caminho).relative_to(base).parts
        except ValueError:
            esperado = None
        if caminho.startswith("e:"):   # o Windows não diferencia maiúsculas; o relative_to do pathlib também não
            esperado = ("Celular", "b.jpg")
        assert partes_na_biblioteca(Path(caminho), base) == esperado, caminho
    assert partes_na_biblioteca(Path("E:/Fotos/Steam/x.png"), Path("E:\\")) == ("Fotos", "Steam", "x.png")


def test_pasta_do_whatsapp_e_album():
    raiz = Path("E:/Fotos")
    assert biblioteca.origem(raiz / "WhatsApp" / "RDPA 12-2026" / "foto.jpg", raiz) == ("album", "RDPA 12-2026")
    assert biblioteca.origem(raiz / "WhatsApp" / "solta.jpg", raiz) == ("outro", None)
    assert biblioteca.origem(raiz / "Google Fotos" / "RDPA 2025" / "a.jpg", raiz) == ("album", "RDPA 2025")


def test_foto_do_whatsapp_cai_na_area_separada():
    from clio import classificacao
    raiz = Path("E:/Fotos")
    assert biblioteca.do_whatsapp(raiz / "WhatsApp" / "RDPA 12-2026" / "v.mp4", raiz)
    assert not biblioteca.do_whatsapp(raiz / "Celular" / "a.jpg", raiz)
    foto = {"tipo": "video", "duracao": 5, "nome": "v.mp4"}
    assert classificacao.categoria_final(foto, duplicata=False, rajada_descartada=False, casa=None, whatsapp=True) == "whatsapp"
    assert classificacao.categoria_final({**foto, "categoria_manual": "festas"}, duplicata=False,
                                         rajada_descartada=False, casa=None, whatsapp=True) == "festas"
