"""Abrir a CLIO sem reler o que não mudou: .json do Takeout em cache e a
última distribuição valendo até a conferência."""

import json
import os
from pathlib import Path

from clio.analise import Analise, varrer
from clio.banco import Banco


def _json_takeout(caminho: Path, titulo: str, pessoa: str) -> None:
    caminho.write_text(json.dumps({"title": titulo, "photoTakenTime": {"timestamp": "1700000000"},
                                   "people": [{"name": pessoa}]}), encoding="utf-8")


def test_json_do_takeout_so_e_relido_se_mudar(tmp_path):
    pasta = tmp_path / "fotos"
    pasta.mkdir()
    (pasta / "a.jpg").write_bytes(b"x")
    _json_takeout(pasta / "a.jpg.json", "a.jpg", "Ana")
    (pasta / "outro.json").write_text("[]", encoding="utf-8")   # não é do Takeout
    banco = Banco(tmp_path / "clio.db")

    arquivos, takeout, relidos = varrer(pasta, banco)
    assert relidos == 2
    assert sorted(p.name for p in arquivos) == ["a.jpg", "outro.json"]   # .json comum é arquivo como os outros
    assert takeout[str(pasta / "a.jpg").lower()]["pessoas"] == ["Ana"]

    _, takeout, relidos = varrer(pasta, banco)
    assert relidos == 0                                  # nada mudou: nada lido
    assert takeout[str(pasta / "a.jpg").lower()]["pessoas"] == ["Ana"]

    _json_takeout(pasta / "a.jpg.json", "a.jpg", "Beatriz Souza")
    os.utime(pasta / "a.jpg.json", (1, 1))
    _, takeout, relidos = varrer(pasta, banco)
    assert relidos == 1
    assert takeout[str(pasta / "a.jpg").lower()]["pessoas"] == ["Beatriz Souza"]

    (pasta / "outro.json").unlink()
    varrer(pasta, banco)
    assert len(banco.consultar("SELECT * FROM takeout_json")) == 1


def test_retomar_vale_so_para_pasta_ja_analisada(tmp_path):
    banco = Banco(tmp_path / "clio.db")
    analise = Analise(banco, clip=None)
    analise.retomar(tmp_path / "nova")
    assert analise.raiz is None and analise.fase == "parada"

    raiz = tmp_path / "fotos"
    banco.executar("INSERT INTO arquivos (caminho, raiz, nome, tipo, tamanho, mtime) VALUES (?, ?, ?, ?, ?, ?)",
                   (str(raiz / "a.jpg"), str(raiz), "a.jpg", "foto", 1, 1.0))
    analise.retomar(raiz)
    assert analise.raiz == raiz and analise.fase == "pronta"


def test_leituras_seguem_durante_a_conferencia(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from clio import api

    app = api.criar_app(tmp_path / "clio.db")
    analise = app.state.analise
    monkeypatch.setattr(type(analise), "rodando", property(lambda _: True))
    analise.raiz = tmp_path
    cliente = TestClient(app, base_url="http://127.0.0.1")

    analise.fase = "lendo"                     # o banco ainda tem a última distribuição
    assert cliente.get("/api/revisao-resumo").status_code == 200
    assert cliente.post("/api/revisao-concluir", json={}).status_code == 409   # gravar espera

    analise.fase = "classificando"             # categorias sendo refeitas: leitura espera
    assert cliente.get("/api/revisao-resumo").status_code == 409
