import zipfile

from clio import preferencias, takeout
from clio.analise import Analise
from clio.banco import Banco


def _zip(caminho, arquivos):
    with zipfile.ZipFile(caminho, "w") as z:
        for nome, conteudo in arquivos.items():
            z.writestr(zipfile.ZipInfo(nome, date_time=(2023, 5, 17, 10, 30, 0)), conteudo)


def _cenario(tmp_path):
    downloads = tmp_path / "Downloads"
    downloads.mkdir()
    biblioteca = tmp_path / "Fotos"
    biblioteca.mkdir()
    _zip(downloads / "takeout-20261113T000000Z-001.zip", {
        "Takeout/Google Fotos/Photos from 2023/IMG_1.jpg": b"foto 1",
        "Takeout/Google Fotos/Photos from 2023/IMG_1.jpg.supplemental-metadata.json": b'{"title": "IMG_1.jpg"}',
        "Takeout/Google Fotos/Viagem/IMG_2.jpg": b"foto 2",
        "Takeout/archive_browser.html": b"<html></html>",
    })
    (downloads / "outra-coisa.zip").write_bytes(b"nao e zip")
    return downloads, biblioteca, Banco(tmp_path / "clio.db")


def test_importa_so_as_fotos_e_mantem_a_data(tmp_path):
    downloads, biblioteca, banco = _cenario(tmp_path)
    zips = takeout.zips_pendentes(downloads, banco)
    assert [z.name for z in zips] == ["takeout-20261113T000000Z-001.zip"]
    assert takeout.importar(zips[0], biblioteca, banco) == 2   # o .json vai junto, mas não conta
    foto = biblioteca / "Google Fotos/Photos from 2023/IMG_1.jpg"
    assert foto.read_bytes() == b"foto 1"
    assert (biblioteca / "Google Fotos/Viagem/IMG_2.jpg").exists()
    assert not (biblioteca / "Google Fotos/archive_browser.html").exists()
    assert foto.stat().st_mtime > 1_684_000_000   # data do ZIP (2023), não a de hoje
    assert takeout.zips_pendentes(downloads, banco) == []   # registrado, não reimporta


def test_nova_exportacao_pula_o_que_ja_existe(tmp_path):
    downloads, biblioteca, banco = _cenario(tmp_path)
    takeout.importar(takeout.zips_pendentes(downloads, banco)[0], biblioteca, banco)
    _zip(downloads / "takeout-20270113T000000Z-001.zip", {
        "Takeout/Google Fotos/Photos from 2023/IMG_1.jpg": b"foto 1",          # igual: pula
        "Takeout/Google Fotos/Photos from 2024/IMG_3.jpg": b"foto 3",          # nova
        "Takeout/Google Fotos/Viagem/IMG_2.jpg": b"outra foto com o mesmo nome",  # diferente: ganha (2)
    })
    novo = takeout.zips_pendentes(downloads, banco)
    assert len(novo) == 1
    assert takeout.importar(novo[0], biblioteca, banco) == 2
    assert (biblioteca / "Google Fotos/Viagem/IMG_2 (2).jpg").read_bytes() == b"outra foto com o mesmo nome"
    assert (biblioteca / "Google Fotos/Viagem/IMG_2.jpg").read_bytes() == b"foto 2"


def test_analise_da_biblioteca_importa_antes(tmp_path, monkeypatch):
    downloads, biblioteca, banco = _cenario(tmp_path)
    monkeypatch.setattr(preferencias, "ARQUIVO", tmp_path / "config.json")
    preferencias.salvar(biblioteca=str(biblioteca), pasta_takeout=str(downloads))
    analise = Analise(banco, clip=None)
    assert analise._importar_takeout(biblioteca) == 2
    assert analise._importar_takeout(tmp_path) == 0   # outra pasta: não importa
