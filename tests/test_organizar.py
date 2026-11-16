import time

import pytest

from clio.banco import Banco
from clio.organizar import Organizador, nome_livre


def _esperar(organizador):
    while organizador.rodando:
        time.sleep(0.02)


def _preparar(tmp_path):
    raiz = tmp_path / "fotos"
    raiz.mkdir()
    (raiz / "a.jpg").write_bytes(b"foto a")
    (raiz / "a.jpg.json").write_text('{"title": "a.jpg"}', encoding="utf-8")
    (raiz / "b.mp4").write_bytes(b"video b")
    banco = Banco(tmp_path / "clio.db")
    for nome, categoria in (("a.jpg", "pets"), ("b.mp4", "video_curto")):
        banco.salvar_arquivo({"caminho": str(raiz / nome), "raiz": str(raiz), "nome": nome, "tamanho": 6,
                              "mtime": 0.0, "tipo": "foto", "categoria": categoria})
    return raiz, banco


def test_nome_livre_nunca_sobrescreve(tmp_path):
    (tmp_path / "x.jpg").write_bytes(b"1")
    (tmp_path / "x (2).jpg").write_bytes(b"2")
    assert nome_livre(tmp_path / "x.jpg").name == "x (3).jpg"
    assert nome_livre(tmp_path / "y.jpg").name == "y.jpg"


def test_copiar_e_desfazer(tmp_path):
    raiz, banco = _preparar(tmp_path)
    org = Organizador(banco)
    org.organizar(raiz, "copiar")
    _esperar(org)
    assert (raiz / "Clio/Momentos/Pets/a.jpg").read_bytes() == b"foto a"
    assert (raiz / "Clio/Momentos/Pets/a.jpg.json").exists()       # .json do Takeout acompanha
    assert (raiz / "Clio/Vídeos/Curtos/b.mp4").exists()
    assert (raiz / "a.jpg").exists()                               # original intacto
    org.desfazer()
    _esperar(org)
    assert not (raiz / "Clio").exists()
    assert (raiz / "a.jpg").read_bytes() == b"foto a"


def test_mover_e_desfazer(tmp_path):
    raiz, banco = _preparar(tmp_path)
    org = Organizador(banco)
    org.organizar(raiz, "mover")
    _esperar(org)
    assert not (raiz / "a.jpg").exists()
    assert (raiz / "Clio/Momentos/Pets/a.jpg").exists()
    resumo = org.resumo_desfazer()
    assert (resumo["tipo"], resumo["modo"], resumo["arquivos"]) == ("organizar", "mover", 2)   # sem o .json
    with pytest.raises(RuntimeError):
        org.desfazer(lote_esperado=resumo["lote"] + 1)    # a confirmação mostrou outro lote
    org.desfazer(lote_esperado=resumo["lote"])
    _esperar(org)
    assert (raiz / "a.jpg").read_bytes() == b"foto a"
    assert (raiz / "a.jpg.json").exists()
    assert (raiz / "b.mp4").exists()
    assert not (raiz / "Clio").exists()


def test_destino_existente_ganha_sufixo(tmp_path):
    raiz, banco = _preparar(tmp_path)
    pets = raiz / "Clio/Momentos/Pets"
    pets.mkdir(parents=True)
    (pets / "a.jpg").write_bytes(b"outra foto")
    org = Organizador(banco)
    org.organizar(raiz, "copiar")
    _esperar(org)
    assert (pets / "a.jpg").read_bytes() == b"outra foto"
    assert (pets / "a (2).jpg").read_bytes() == b"foto a"
