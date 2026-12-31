"""ZIP do Takeout com caminho para fora da pasta não grava nada."""
import zipfile

import pytest

from clio import takeout
from clio.banco import Banco


def _zip(caminho, *nomes):
    with zipfile.ZipFile(caminho, "w") as z:
        for nome in nomes:
            z.writestr(nome, b"conteudo")
    return caminho


@pytest.mark.parametrize("ruim", ["../../fora.py", "..\\..\\fora.py", "C:/fora.py", "Album/../../../fora.py", "/fora.py",
                                  "Album/foto.jpg:oculto"])
def test_caminho_para_fora_recusa_o_zip_inteiro(tmp_path, ruim):
    biblioteca = tmp_path / "a" / "b" / "biblioteca"
    biblioteca.mkdir(parents=True)
    arquivo = _zip(tmp_path / "takeout-1.zip", "Takeout/Google Fotos/Album/boa.jpg", f"Takeout/Google Fotos/{ruim}")
    with pytest.raises(takeout.ZipSuspeito):
        takeout.importar(arquivo, biblioteca, Banco(tmp_path / "c.db"))
    assert [p for p in tmp_path.rglob("*") if p.is_file() and p.name in ("fora.py", "boa.jpg", "foto.jpg")] == []


def test_zip_normal_continua_entrando(tmp_path):
    biblioteca = tmp_path / "biblioteca"
    biblioteca.mkdir()
    arquivo = _zip(tmp_path / "takeout-1.zip", "Takeout/Google Fotos/Album/boa.jpg")
    assert takeout.importar(arquivo, biblioteca, Banco(tmp_path / "c.db")) == 1
    assert len(list(biblioteca.rglob("boa.jpg"))) == 1
