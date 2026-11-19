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
    cliente = TestClient(app)
    assert cliente.post("/api/mostrar/1").status_code == 200
    assert chamadas == [f'explorer /select,"{arquivo}"']
    assert arquivo.is_file()                                  # o arquivo fica onde está
    assert cliente.post("/api/mostrar/2").status_code == 404
    assert chamadas == [chamadas[0]]
