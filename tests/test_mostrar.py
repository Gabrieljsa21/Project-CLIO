from fastapi.testclient import TestClient

from clio import api


def test_mostrar_na_pasta_abre_o_explorer(tmp_path, monkeypatch):
    chamadas = []
    monkeypatch.setattr(api.subprocess, "Popen", lambda comando: chamadas.append(comando))
    app = api.criar_app(tmp_path / "clio.db")
    arquivo = tmp_path / "Fotos de 2026" / "VID 1.mp4"
    arquivo.parent.mkdir()
    arquivo.write_bytes(b"x")
    app.state.banco.executar("INSERT INTO arquivos (id, caminho, raiz, nome, tamanho, mtime, tipo) VALUES (1, ?, ?, ?, 1, 0, 'video')",
                             (str(arquivo), str(tmp_path), arquivo.name))
    cliente = TestClient(app, base_url="http://127.0.0.1")
    assert cliente.post("/api/mostrar/1").status_code == 200
    assert chamadas == [f'explorer /select,"{arquivo}"']
    assert arquivo.is_file()                                  # o arquivo fica onde está
    assert cliente.post("/api/mostrar/2").status_code == 404
    assert chamadas == [chamadas[0]]


def test_criar_categoria_propria(tmp_path):
    from clio import categorias
    try:
        cliente = TestClient(api.criar_app(tmp_path / "clio.db"), base_url="http://127.0.0.1")
        r = cliente.post("/api/categorias", json={"nome": "  Desenhos ", "grupo": "utilitarios"})
        assert r.status_code == 200 and r.json()["id"] == "u_desenhos"
        nomes = [c["nome"] for c in cliente.get("/api/catalogo").json()["categorias"]]
        assert "Desenhos" in nomes
        assert cliente.post("/api/categorias", json={"nome": "desenhos", "grupo": "momentos"}).status_code == 409
        assert cliente.post("/api/categorias", json={"nome": "Lixo", "grupo": "limpeza"}).status_code == 400
        assert cliente.post("/api/categorias", json={"nome": " ", "grupo": "momentos"}).status_code == 400
        # Reabrir a CLIO carrega a categoria do banco.
        api.criar_app(tmp_path / "clio.db")
        assert "u_desenhos" in categorias.POR_ID
    finally:
        categorias.definir_do_usuario([])
