import json

from clio import google_fotos
from clio.banco import Banco


def _descartada(raiz, pasta, nome, conteudo, chave):
    destino = raiz / "Clio" / "Descartadas" / "Google Fotos" / pasta
    destino.mkdir(parents=True, exist_ok=True)
    (destino / nome).write_bytes(conteudo)
    (destino / f"{nome}.supplemental-metadata.json").write_text(json.dumps(
        {"title": nome, "url": f"https://photos.google.com/photo/{chave}"}), encoding="utf-8")


def _cenario(tmp_path):
    raiz = (tmp_path / "Fotos").resolve()
    banco = Banco(tmp_path / "clio.db")
    _descartada(raiz, "Fotos de 2016", "a.jpg", b"print A", "AF1QipAAAAAAAAAAAAAAAAAAAA")
    _descartada(raiz, "Fotos de 2016", "b.jpg", b"rajada B", "AF1QipBBBBBBBBBBBBBBBBBBBB")
    _descartada(raiz, "B&S", "a.jpg", b"print A", "AF1QipAAAAAAAAAAAAAAAAAAAA")   # cópia de álbum: mesmo item
    # a cópia que fica: o print A na pasta Steam
    import hashlib
    steam = raiz / "Steam" / "Blade & Soul NEO" / "20160204014938_1.jpg"
    steam.parent.mkdir(parents=True)
    steam.write_bytes(b"print A")
    banco.salvar_arquivo({"caminho": str(steam), "raiz": str(raiz), "nome": steam.name, "tamanho": 7, "mtime": 0.0,
                          "tipo": "foto", "sha256": hashlib.sha256(b"print A").hexdigest()})
    return raiz, banco


def test_media_key_do_link():
    assert google_fotos.media_key("https://photos.google.com/photo/AF1QipOKnUu_WLjiIPGE0tJ_HVUn") == "AF1QipOKnUu_WLjiIPGE0tJ_HVUn"
    assert google_fotos.media_key("https://photos.google.com/u/1/photo/AF1QipOKnUu_WLjiIPGE0tJ_HVUn?x=1") == "AF1QipOKnUu_WLjiIPGE0tJ_HVUn"
    assert google_fotos.media_key("https://example.com/") is None


def test_lista_agrupa_pela_copia_que_fica(tmp_path):
    raiz, banco = _cenario(tmp_path)
    lista = google_fotos.listar(banco, raiz)
    fica = {i["titulo"]: i["fica"] for i in lista["itens"]}
    assert fica == {"a.jpg": "Steam", "b.jpg": google_fotos.SEM_COPIA}   # a cópia do álbum não repete
    assert lista["contagem"] == {"pendente": 2}


def test_liberar_fila_e_resultado(tmp_path):
    raiz, banco = _cenario(tmp_path)
    assert google_fotos.liberar(banco, raiz, ["AF1QipAAAAAAAAAAAAAAAAAAAA", "AF1QipNAOEXISTEAAAAAAAAAAA"]) == 1
    assert google_fotos.fila(banco, raiz) == [{"media_key": "AF1QipAAAAAAAAAAAAAAAAAAAA", "titulo": "a.jpg"}]
    google_fotos.registrar(banco, [{"media_key": "AF1QipAAAAAAAAAAAAAAAAAAAA", "ok": True}])
    assert google_fotos.fila(banco, raiz) == []
    situacoes = {i["titulo"]: i["situacao"] for i in google_fotos.listar(banco, raiz)["itens"]}
    assert situacoes == {"a.jpg": "na_lixeira", "b.jpg": "pendente"}
    assert google_fotos.liberar(banco, raiz, ["AF1QipAAAAAAAAAAAAAAAAAAAA"]) == 0   # já está na lixeira


def test_cancelar_tira_da_fila(tmp_path):
    raiz, banco = _cenario(tmp_path)
    google_fotos.liberar(banco, raiz, ["AF1QipBBBBBBBBBBBBBBBBBBBB"])
    assert google_fotos.cancelar(banco) == 1 and google_fotos.fila(banco, raiz) == []
