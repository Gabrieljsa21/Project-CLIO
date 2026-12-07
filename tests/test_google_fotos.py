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


class _SessaoFalsa:
    """Faz o papel do Chrome da CLIO: a "b.jpg" tem outro nome no Google."""
    chamadas: list = []

    def __init__(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def conta(self):
        return {"logado": True, "conta": "teste@exemplo.com"}

    def avaliar(self, expressao, espera=0):
        _SessaoFalsa.chamadas.append(expressao.split("(")[0])
        argumento = json.loads(expressao[expressao.index("(") + 1:expressao.rindex(")")])
        if "conferir" in expressao:
            return [{"media_key": i["media_key"], "dedup": "D" + i["media_key"]} if i["titulo"] == "a.jpg"
                    else {"media_key": i["media_key"], "ok": False, "motivo": "nome diferente"} for i in argumento]
        if "lixeira" in expressao and "naLixeira" not in expressao:
            return True
        return [{"media_key": c, "ok": True, "motivo": None} for c in argumento]


def _esperar(tarefa):
    import time
    while tarefa.rodando:
        time.sleep(0.02)


def test_apagar_pelo_chrome_da_clio(tmp_path, monkeypatch):
    raiz, banco = _cenario(tmp_path)
    monkeypatch.setattr(google_fotos.chrome_google, "Sessao", _SessaoFalsa)
    _SessaoFalsa.chamadas = []
    tarefa = google_fotos.Limpeza(banco)
    tarefa.apagar(raiz, ["AF1QipAAAAAAAAAAAAAAAAAAAA", "AF1QipBBBBBBBBBBBBBBBBBBBB", "AF1QipNAOEXISTEAAAAAAAAAAA"])
    _esperar(tarefa)
    assert tarefa.erro is None and tarefa.ultimo == {"acao": "apagar", "feitas": 1, "falhas": 1}
    assert _SessaoFalsa.chamadas == ["window.__clio.conferir", "window.__clio.lixeira", "window.__clio.naLixeira"]
    situacoes = {i["titulo"]: (i["situacao"], i["motivo"]) for i in google_fotos.listar(banco, raiz)["itens"]}
    assert situacoes == {"a.jpg": ("na_lixeira", None), "b.jpg": ("falha", "nome diferente")}


def test_sem_login_nao_apaga(tmp_path, monkeypatch):
    raiz, banco = _cenario(tmp_path)

    class SemLogin(_SessaoFalsa):
        def conta(self):
            return {"logado": False, "conta": None}
    monkeypatch.setattr(google_fotos.chrome_google, "Sessao", SemLogin)
    _SessaoFalsa.chamadas = []
    tarefa = google_fotos.Limpeza(banco)
    tarefa.apagar(raiz, ["AF1QipAAAAAAAAAAAAAAAAAAAA"])
    _esperar(tarefa)
    assert "Entre no Google" in tarefa.erro and _SessaoFalsa.chamadas == []


def test_foto_que_ja_saiu_do_google_conta_como_feita(tmp_path, monkeypatch):
    raiz, banco = _cenario(tmp_path)

    class JaFora(_SessaoFalsa):
        def avaliar(self, expressao, espera=0):
            _SessaoFalsa.chamadas.append(expressao.split("(")[0])
            argumento = json.loads(expressao[expressao.index("(") + 1:expressao.rindex(")")])
            return [{"media_key": i["media_key"], "ok": True, "fora": True, "motivo": None} for i in argumento]
    monkeypatch.setattr(google_fotos.chrome_google, "Sessao", JaFora)
    _SessaoFalsa.chamadas = []
    tarefa = google_fotos.Limpeza(banco)
    tarefa.apagar(raiz, ["AF1QipAAAAAAAAAAAAAAAAAAAA"])
    _esperar(tarefa)
    assert _SessaoFalsa.chamadas == ["window.__clio.conferir"]          # nada vai para a lixeira de novo
    assert tarefa.ultimo["feitas"] == 1
    assert {i["titulo"]: i["situacao"] for i in google_fotos.listar(banco, raiz)["itens"]}["a.jpg"] == "na_lixeira"


def test_segunda_leitura_usa_o_cache_sem_abrir_os_json(tmp_path, monkeypatch):
    raiz, banco = _cenario(tmp_path)
    primeira = google_fotos.listar(banco, raiz)
    google_fotos._cache.update(assinatura=None, itens=None)   # como depois de reiniciar a CLIO
    monkeypatch.setattr(google_fotos, "_do_json", lambda *_: (_ for _ in ()).throw(AssertionError("leu o .json")))
    monkeypatch.setattr(google_fotos, "sha_com_cache", lambda *_: (_ for _ in ()).throw(AssertionError("leu o arquivo")))
    assert google_fotos.listar(banco, raiz) == primeira


def test_planejar_sem_login_avisa_sem_abrir_o_chrome(tmp_path, monkeypatch):
    limpeza = google_fotos.Limpeza(Banco(tmp_path / "clio.db"))
    monkeypatch.setattr(google_fotos.chrome_google, "Sessao", lambda: (_ for _ in ()).throw(AssertionError("abriu o Chrome")))
    limpeza.conta = {"logado": False, "conta": None}   # a última conferência viu sem login
    limpeza.planejar(tmp_path)
    assert not limpeza.rodando
    assert "Entre no Google" in limpeza.estado()["erro"]
