import base64
import datetime
import hashlib

from clio import google_albuns
from clio.banco import Banco


def _foto(banco, raiz, n, *, album=None, dia="2025-10-04", pasta=None, categoria="festas"):
    caminho = f"{raiz}/{pasta or 'Google Fotos/' + (album or 'Fotos de 2025')}/f{n}.jpg"
    data = datetime.datetime.fromisoformat(f"{dia}T12:00:00").timestamp()
    banco.salvar_arquivo({"caminho": caminho, "raiz": raiz, "nome": f"f{n}.jpg", "tamanho": 1, "mtime": 0.0,
                          "tipo": "foto", "sha256": f"sha{n}", "data_foto": data, "categoria": categoria})
    arquivo_id = banco.consultar("SELECT id FROM arquivos WHERE caminho = ?", (caminho,))[0]["id"]
    if album:
        banco.executar("INSERT INTO albuns (arquivo_id, nome) VALUES (?, ?)", (arquivo_id, album))
    return arquivo_id


def test_normal_casa_o_nome_da_pasta_com_o_titulo_do_google():
    assert google_albuns.normal("JS 05-2026") == google_albuns.normal("JS 05/2026")
    assert google_albuns.normal("Shots on Shots_ Headshot Collection") == google_albuns.normal("Shots on Shots: Headshot Collection")
    assert google_albuns.normal("Chácara") == google_albuns.normal("chacara")


def test_sha1_no_formato_do_google(tmp_path):
    arquivo = tmp_path / "a.jpg"
    arquivo.write_bytes(b"clio")
    assert google_albuns.sha1_b64(str(arquivo)) == base64.b64encode(hashlib.sha1(b"clio").digest()).decode()


def test_cada_foto_vai_para_o_album_da_edicao_do_ano(tmp_path):
    banco = Banco(tmp_path / "clio.db")
    raiz = str(tmp_path)
    for n in range(3):
        _foto(banco, raiz, n, album="RDPA 2024", dia="2024-05-01")
        _foto(banco, raiz, 10 + n, album="RDPA 2025", dia="2025-05-01")
    _foto(banco, raiz, 20, album="Casamento Ana")
    banco.executar("INSERT INTO colecao_fotos (colecao, arquivo_id, incluir) VALUES (?, ?, 1)",
                   ("RDPA", _foto(banco, raiz, 30, dia="2023-05-01")))   # aceita na coleção, sem edição de 2023
    alvos, _ = google_albuns.candidatos(banco, raiz)
    assert set(alvos["RDPA 2024"]) == {"sha0", "sha1", "sha2"}
    assert set(alvos["RDPA 2025"]) == {"sha10", "sha11", "sha12"}
    assert set(alvos["RDPA"]) == {"sha30"}          # álbum novo com o nome da coleção
    assert set(alvos["Casamento Ana"]) == {"sha20"}


def test_celular_e_whatsapp_so_pessoas_momentos_e_lugares(tmp_path):
    banco = Banco(tmp_path / "clio.db")
    raiz = str(tmp_path)
    _foto(banco, raiz, 1, pasta="Celular")
    _foto(banco, raiz, 2, pasta="Celular", categoria="prints")
    _foto(banco, raiz, 3, pasta="WhatsApp/RDPA 12-2026")
    _, extra = google_albuns.candidatos(banco, raiz)
    assert {l["sha256"] for l in extra} == {"sha1", "sha3"}
