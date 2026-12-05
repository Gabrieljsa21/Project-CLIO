from pathlib import Path

from clio import biblioteca


def test_pasta_do_whatsapp_e_album():
    raiz = Path("E:/Fotos")
    assert biblioteca.origem(raiz / "WhatsApp" / "RDPA 12-2026" / "foto.jpg", raiz) == ("album", "RDPA 12-2026")
    assert biblioteca.origem(raiz / "WhatsApp" / "solta.jpg", raiz) == ("outro", None)
    assert biblioteca.origem(raiz / "Google Fotos" / "RDPA 2025" / "a.jpg", raiz) == ("album", "RDPA 2025")
