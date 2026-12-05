from pathlib import Path

from clio import biblioteca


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
