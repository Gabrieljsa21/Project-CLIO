"""Mídias de um evento para a GAIA: achar pela coleção, pela agenda ou pelos dias, só lendo."""
import datetime
import json
import sqlite3
import subprocess
import sys

import pytest

from clio import consulta
from clio.banco import Banco

HOJE = datetime.date(2026, 12, 31)


def _foto(banco, raiz, n, *, album=None, dia="2025-10-04", sha=None, categoria="festas", tipo="foto", largura=100):
    data = datetime.datetime.fromisoformat(f"{dia}T12:00:00").timestamp() + n
    caminho = f"{raiz}/f{n}.jpg"
    banco.salvar_arquivo({"caminho": caminho, "raiz": raiz, "nome": f"f{n}.jpg", "tamanho": 10 + n, "mtime": 0.0,
                          "tipo": tipo, "sha256": sha or f"sha{n}", "data_foto": data, "categoria": categoria,
                          "largura": largura, "altura": 100})
    arquivo_id = banco.consultar("SELECT id FROM arquivos WHERE caminho = ?", (caminho,))[0]["id"]
    if album:
        banco.executar("INSERT INTO albuns (arquivo_id, nome) VALUES (?, ?)", (arquivo_id, album))
    return caminho


def _evento(titulo, inicio, fim=None):
    de = datetime.date.fromisoformat(inicio)
    return {"titulo": titulo, "inicio": de, "fim": datetime.date.fromisoformat(fim) if fim else de}


@pytest.fixture
def banco(tmp_path):
    b = Banco(tmp_path / "clio.db")
    for n in range(3):
        _foto(b, "R", n, album="Sítio 2025")
    for n in range(3, 5):
        _foto(b, "R", n, album="Sítio 2024", dia="2024-10-19")
    _foto(b, "R", 5, album="Casamento Alice", dia="2026-02-07")
    _foto(b, "R", 6, album="Casamento Bia", dia="2026-05-09")
    return b


def _buscar(banco, evento, **k):
    k.setdefault("eventos_agenda", [])
    return consulta.buscar(banco, "R", evento, hoje=HOJE, **k)


def test_colecao_inteira_e_so_de_um_ano(banco):
    tudo = _buscar(banco, "as fotos do sitio")
    assert (tudo["nome"], tudo["origem"], len(tudo["itens"])) == ("Sítio", "colecao", 5)
    assert tudo["dias"] == ["2024-10-19", "2025-10-04"]
    um = _buscar(banco, "Sítio 2024")
    assert um["dias"] == ["2024-10-19"] and len(um["itens"]) == 2
    assert len(_buscar(banco, "sítio", inicio="2025-10-01", fim="2025-10-31")["itens"]) == 3


def test_duvida_entre_dois_devolve_candidatos(banco):
    r = _buscar(banco, "casamento")
    assert [c["nome"] for c in r["candidatos"]] == ["Casamento Bia", "Casamento Alice"]
    assert r["candidatos"][0]["inicio"] == "2026-05-09"
    assert _buscar(banco, "casamento da Alice com o Beto")["nome"] == "Casamento Alice"
    assert _buscar(banco, "formatura") == {"nada": True}


def test_colecao_oculta_nao_aparece(banco):
    banco.executar("INSERT INTO colecao_ajustes (original, oculta) VALUES ('Casamento Alice', 1)")
    assert _buscar(banco, "casamento")["nome"] == "Casamento Bia"


def test_agenda_depois_da_colecao(banco):
    _foto(banco, "R", 20, dia="2026-08-01")
    _foto(banco, "R", 21, dia="2026-08-01", categoria="prints")
    _foto(banco, "R", 22, dia="2026-08-01", categoria="u_secreta")
    agenda = [_evento("Churrasco", "2026-08-01"), _evento("Churrasco", "2020-01-01"),
              _evento("Churrasco", "2027-01-10")]
    r = _buscar(banco, "churrasco", eventos_agenda=agenda)      # o antigo não tem foto; o futuro não aconteceu
    assert (r["nome"], r["origem"], r["dias"]) == ("Churrasco", "agenda", ["2026-08-01"])
    assert [i["caminho"] for i in r["itens"]] == ["R/f20.jpg"]  # sem print nem categoria do usuário
    agenda.append(_evento("Churrasco", "2026-12-20"))           # recente e sem foto: pode estar no WhatsApp
    assert len(_buscar(banco, "churrasco", eventos_agenda=agenda)["candidatos"]) == 2
    assert _buscar(banco, "churrasco", inicio="2026-12-20", eventos_agenda=agenda)["itens"] == []


def test_so_pelos_dias(banco):
    r = _buscar(banco, "", inicio="2025-10-03", fim="2025-10-05")
    assert r["origem"] == "dias" and len(r["itens"]) == 3 and len(r["dias"]) == 3
    assert _buscar(banco, "fotos") == {"nada": True}


def test_copia_aparece_uma_vez(tmp_path):
    b = Banco(tmp_path / "c.db")
    _foto(b, "R", 1, album="Festa", sha="x")
    _foto(b, "R", 2, album="Festa", sha="x")                    # mesmos bytes
    _foto(b, "R", 3, album="Festa", sha="y", largura=900)       # a mesma foto, recomprimida
    b.conexao.executemany("INSERT INTO copias (sha256, grupo) VALUES (?, 'x')", [("x",), ("y",)])
    b.conexao.commit()
    itens = _buscar(b, "festa")["itens"]
    assert [i["caminho"] for i in itens] == ["R/f3.jpg"]
    assert {s for _t, s in itens[0]["iguais"]} == {"x", "y"}


def test_so_leitura_nao_grava(tmp_path):
    Banco(tmp_path / "c.db").conexao.close()
    lido = Banco.so_leitura(tmp_path / "c.db")
    assert lido.consultar("SELECT COUNT(*) FROM arquivos")[0][0] == 0
    with pytest.raises(sqlite3.OperationalError):
        lido.executar("DELETE FROM arquivos")


def test_processo_responde_json(tmp_path):
    import os
    r = subprocess.run([sys.executable, "-m", "clio.consulta", '{"evento": "x"}'], capture_output=True,
                       env={**os.environ, "CLIO_DADOS": str(tmp_path)}, timeout=60)
    assert json.loads(r.stdout) == {"erro": "sem_biblioteca"}
