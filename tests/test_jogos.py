import numpy as np

from clio import jogos, steam
from clio.banco import Banco


def _steam_falsa(tmp_path):
    base = tmp_path / "Steam"
    for appid, arquivos in {"1091500": ["20201211093104_1.jpg", "20201212045018_1.jpg"], "3824080": ["20240101000000_1.jpg"]}.items():
        pasta = base / "userdata" / "123" / "760" / "remote" / appid / "screenshots"
        (pasta / "thumbnails").mkdir(parents=True, exist_ok=True)
        for nome in arquivos:
            (pasta / nome).write_bytes(b"print " + nome.encode())
            (pasta / "thumbnails" / nome).write_bytes(b"miniatura")
    return base


def test_importar_prints_da_steam(tmp_path, monkeypatch):
    monkeypatch.setattr(steam, "ARQUIVO_JOGOS", tmp_path / "steam_jogos.json")
    loja = {"1091500": {"nome": "Cyberpunk 2077", "adulto": False}, "3824080": {"nome": "Jogo: Adulto", "adulto": True}}
    monkeypatch.setattr(steam, "_da_loja", lambda appid: loja[appid])
    biblioteca = tmp_path / "Fotos"
    resultado = steam.importar(biblioteca, _steam_falsa(tmp_path))
    assert resultado == {"copiados": 2, "privados": 1, "jogos": 2}
    assert sorted(p.name for p in (biblioteca / "Steam" / "Cyberpunk 2077").iterdir()) == \
        ["20201211093104_1.jpg", "20201212045018_1.jpg"]                              # sem as miniaturas
    assert (biblioteca / ".privado" / "Steam" / "Jogo Adulto" / "20240101000000_1.jpg").exists()   # ":" sai do nome
    assert steam.importar(biblioteca, _steam_falsa(tmp_path))["copiados"] == 0          # não copia de novo
    movidos = steam.tornar_privado(biblioteca, "Cyberpunk 2077")
    assert movidos == 2 and not (biblioteca / "Steam" / "Cyberpunk 2077").exists()
    assert steam.privado(steam.jogos(["1091500"])["1091500"])                            # vence a loja


def _registrar(banco, raiz, relativo, categoria="prints", embedding=None):
    caminho = f"{raiz}\\{relativo}"
    banco.salvar_arquivo({"caminho": caminho, "raiz": raiz, "nome": relativo.split("\\")[-1], "tamanho": 1,
                          "mtime": 0.0, "tipo": "foto", "categoria": categoria,
                          "embedding": embedding.tobytes() if embedding is not None else None})
    return banco.consultar("SELECT id FROM arquivos WHERE caminho = ?", (caminho,))[0]["id"]


def test_jogos_pela_steam_album_e_parecidos(tmp_path):
    banco = Banco(tmp_path / "clio.db")
    raiz = str(tmp_path / "Fotos")
    eixo = np.eye(8, dtype=np.float32)
    steam_ids = [_registrar(banco, raiz, f"Steam\\Cyberpunk 2077\\s{n}.jpg", embedding=eixo[0]) for n in range(2)]
    parecidos = [_registrar(banco, raiz, f"Google Fotos\\Fotos de 2021\\p{n}.jpg", embedding=eixo[0]) for n in range(3)]
    diferente = _registrar(banco, raiz, "Google Fotos\\Fotos de 2021\\d.jpg", embedding=eixo[3])
    album = [_registrar(banco, raiz, f"Google Fotos\\Fotos de 2016\\b{n}.jpg", embedding=eixo[5]) for n in range(6)]
    for i in album:
        banco.executar("INSERT INTO albuns (arquivo_id, nome) VALUES (?, 'B&S')", (i,))

    assert {i: j for i, j in jogos.calcular(banco, raiz).items()} == {i: "Cyberpunk 2077" for i in steam_ids}
    sugestoes = {s["jogo"]: s for s in jogos.sugestoes(banco, raiz)}
    assert sugestoes["B&S"]["fonte"] == "album" and sorted(sugestoes["B&S"]["ids"]) == sorted(album)
    assert sugestoes["Cyberpunk 2077"]["fonte"] == "parecidos" and sorted(sugestoes["Cyberpunk 2077"]["ids"]) == sorted(parecidos)
    assert diferente not in sugestoes["Cyberpunk 2077"]["ids"]

    jogos.decidir(banco, album, "Blade & Soul")
    jogos.decidir(banco, parecidos[:1], None)          # "não é jogo"
    por_id = jogos.calcular(banco, raiz)
    assert all(por_id[i] == "Blade & Soul" for i in album) and parecidos[0] not in por_id
    assert "B&S" not in {s["jogo"] for s in jogos.sugestoes(banco, raiz)}


def test_data_pelo_nome_e_na_copia_da_steam(tmp_path, monkeypatch):
    import datetime
    import os
    from clio.midia import data_do_nome
    assert datetime.datetime.fromtimestamp(data_do_nome("20201211093104_1.jpg")) == datetime.datetime(2020, 12, 11, 9, 31, 4)
    assert datetime.datetime.fromtimestamp(data_do_nome("Screenshot_20240101-101010_App.jpg")).year == 2024
    assert datetime.datetime.fromtimestamp(data_do_nome("2017-07-20_97596828.JPG")) == datetime.datetime(2017, 7, 20, 12)
    assert data_do_nome("foto123.jpg") is None and data_do_nome("20991301000000_1.jpg") is None
    monkeypatch.setattr(steam, "ARQUIVO_JOGOS", tmp_path / "steam_jogos.json")
    monkeypatch.setattr(steam, "_da_loja", lambda appid: {"nome": "Jogo", "adulto": False})
    biblioteca = tmp_path / "Fotos"
    steam.importar(biblioteca, _steam_falsa(tmp_path))
    copia = next((biblioteca / "Steam" / "Jogo").glob("20201211093104_1.jpg"))
    assert datetime.datetime.fromtimestamp(copia.stat().st_mtime).year == 2020
    os.utime(copia, (0, 0))                                   # cópia antiga com data errada
    steam.importar(biblioteca, _steam_falsa(tmp_path))
    assert datetime.datetime.fromtimestamp(copia.stat().st_mtime).year == 2020   # corrigida


def test_print_descartado_nao_volta(tmp_path, monkeypatch):
    monkeypatch.setattr(steam, "ARQUIVO_JOGOS", tmp_path / "steam_jogos.json")
    loja = {"1091500": {"nome": "Cyberpunk 2077", "adulto": False}, "3824080": {"nome": "Outro", "adulto": False}}
    monkeypatch.setattr(steam, "_da_loja", lambda appid: loja[appid])
    banco = Banco(tmp_path / "clio.db")
    biblioteca = tmp_path / "Fotos"
    origem = _steam_falsa(tmp_path)
    assert steam.importar(biblioteca, origem, banco=banco)["copiados"] == 3
    (biblioteca / "Steam" / "Cyberpunk 2077" / "20201211093104_1.jpg").unlink()   # descartado na CLIO
    assert steam.importar(biblioteca, origem, banco=banco)["copiados"] == 0
    assert not (biblioteca / "Steam" / "Cyberpunk 2077" / "20201211093104_1.jpg").exists()


def test_dados_da_loja_vem_da_hestia(monkeypatch):
    class Resposta:
        def __init__(self, status, corpo):
            self.status_code, self._corpo = status, corpo

        def json(self):
            return self._corpo
    respostas = {"10": Resposta(200, {"nome": "Jogo", "adulto": True}), "11": Resposta(404, {"encontrado": False})}
    monkeypatch.setattr(steam.httpx, "get", lambda url, timeout: respostas[url.rsplit("/", 1)[1]])
    assert steam._da_loja("10") == {"nome": "Jogo", "adulto": True}
    assert steam._da_loja("11") is None                                               # fora da loja

    def _desligada(*a, **k):
        raise steam.httpx.ConnectError("recusada")
    monkeypatch.setattr(steam.httpx, "get", _desligada)
    assert steam._da_loja("10") is None                                               # HESTIA desligada
