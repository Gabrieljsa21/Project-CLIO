import io
import time

import httpx
from PIL import Image

from clio import nuvem, steam
from clio.banco import Banco


def _jpg(cor="red") -> bytes:
    saida = io.BytesIO()
    Image.new("RGB", (8, 8), cor).save(saida, "JPEG")
    return saida.getvalue()


def _item(pid, appid, nome, conteudo, jogo="Jogo", visibilidade="privada"):
    return {"id": pid, "appid": appid, "jogo": jogo, "nome_arquivo": nome, "bytes": len(conteudo),
            "url": f"https://ugc/{pid}", "visibilidade": visibilidade}


def _esperar(tarefa):
    while tarefa.rodando:
        time.sleep(0.02)


def _cenario(tmp_path):
    biblioteca = tmp_path / "Fotos"
    banco = Banco(tmp_path / "clio.db")
    salvo, descartado, so_nuvem, ignorado = _jpg("red"), _jpg("blue"), _jpg("green"), _jpg("white")
    (biblioteca / "Steam" / "Cyberpunk 2077").mkdir(parents=True)
    (biblioteca / "Steam" / "Cyberpunk 2077" / "20201211093104_1.jpg").write_bytes(salvo)
    (biblioteca / "Clio" / "Descartadas" / "Steam" / "Cyberpunk 2077").mkdir(parents=True)
    (biblioteca / "Clio" / "Descartadas" / "Steam" / "Cyberpunk 2077" / "20201212000000_1.jpg").write_bytes(descartado)
    banco.executar("INSERT INTO steam_copias (origem) VALUES (?)",
                   (r"C:\Steam\userdata\1\760\remote\1091500\screenshots\20201213000000_1.jpg",))
    itens = [
        _item("1", 1091500, "20201211093104_1.jpg", salvo, "Cyberpunk 2077", "publica"),
        _item("2", 1091500, "20201212000000_1.jpg", descartado, "Cyberpunk 2077"),
        _item("3", 678960, "20200906133038_1.jpg", so_nuvem, "CODE VEIN"),
        _item("4", 1091500, "20201213000000_1.jpg", ignorado, "Cyberpunk 2077"),
    ]
    return biblioteca, banco, itens, so_nuvem


def test_compara_com_o_hd(tmp_path):
    biblioteca, banco, itens, _ = _cenario(tmp_path)
    nuvem.comparar(itens, biblioteca, banco)
    assert [i["situacao"] for i in itens] == ["hd", "descartada", "nuvem", "ignorada"]
    r = nuvem.resumo(itens)
    assert (r["total"], r["hd"], r["descartada"], r["nuvem"], r["ignorada"]) == (4, 1, 1, 1, 1)
    cyber = next(j for j in r["jogos"] if j["appid"] == "1091500")
    assert (cyber["total"], cyber["publicas"]) == (3, 1)


def test_tamanho_diferente_nao_casa(tmp_path):
    biblioteca, banco, itens, _ = _cenario(tmp_path)
    itens[0]["bytes"] += 1
    nuvem.comparar(itens, biblioteca, banco)
    assert itens[0]["situacao"] == "nuvem"


def test_baixa_para_a_pasta_do_jogo_e_registra(tmp_path, monkeypatch):
    biblioteca, banco, itens, so_nuvem = _cenario(tmp_path)
    monkeypatch.setattr(steam, "jogos", lambda appids, steam_=None: {"678960": {"nome": "CODE VEIN", "adulto": False}})
    transporte = httpx.MockTransport(lambda pedido: httpx.Response(200, content=so_nuvem))
    original = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kw: original(transport=transporte))
    tarefa = nuvem.Nuvem(banco, tmp_path / "nuvem.json")
    tarefa.itens = nuvem.comparar(itens, biblioteca, banco)
    chamou = []
    tarefa.baixar(biblioteca, lambda: chamou.append(1))
    _esperar(tarefa)
    assert tarefa.erro is None and tarefa.ultimo == {"acao": "baixar", "feitas": 1, "falhas": []}
    assert (biblioteca / "Steam" / "CODE VEIN" / "20200906133038_1.jpg").read_bytes() == so_nuvem
    assert chamou == [1]
    novos = nuvem.comparar([dict(i) for i in itens], biblioteca, banco)
    assert novos[2]["situacao"] == "hd"


def test_apaga_so_o_que_tem_copia_que_abre(tmp_path, monkeypatch):
    biblioteca, banco, itens, _ = _cenario(tmp_path)
    pedidos = []
    monkeypatch.setattr(nuvem, "_hestia", lambda metodo, caminho, json=None, **kw:
                        pedidos.append(json["ids"]) or {"apagadas": json["ids"], "falhas": []})
    tarefa = nuvem.Nuvem(banco, tmp_path / "nuvem.json")
    tarefa.itens = nuvem.comparar(itens, biblioteca, banco)
    assert tarefa.ids_dos_jogos(["1091500"]) == ["1", "2"]          # nem a ignorada nem outro jogo
    (biblioteca / "Clio" / "Descartadas" / "Steam" / "Cyberpunk 2077" / "20201212000000_1.jpg").write_bytes(b"x" * itens[1]["bytes"])
    tarefa.apagar(["1091500"])
    _esperar(tarefa)
    assert pedidos == [["1"]]                                        # a "2" não abre mais como imagem
    assert tarefa.ultimo["feitas"] == 1 and tarefa.ultimo["falhas"][0]["id"] == "2"
    assert [i["id"] for i in tarefa.itens] == ["2", "3", "4"]


def test_hestia_desligada(monkeypatch):
    monkeypatch.setattr(nuvem, "URL_HESTIA", "http://127.0.0.1:9")
    assert nuvem.hestia_no_ar() is False


def test_pagina_tenta_de_novo_se_a_hestia_cair(monkeypatch):
    respostas = [nuvem.HestiaCaiu("caiu"), RuntimeError("HESTIA respondeu 500"), {"itens": [], "paginas": 1}]

    def falsa(*a, **kw):
        r = respostas.pop(0)
        if isinstance(r, Exception):
            raise r
        return r
    monkeypatch.setattr(nuvem, "_hestia", falsa)
    monkeypatch.setattr(nuvem, "ESPERAS_PAGINA", (0, 0, 0))
    assert nuvem._pagina(1) == {"itens": [], "paginas": 1}


def test_sem_login_nao_repete(monkeypatch):
    chamadas = []
    monkeypatch.setattr(nuvem, "_hestia", lambda *a, **kw: chamadas.append(1) or (_ for _ in ()).throw(nuvem.HestiaFora("QR")))
    monkeypatch.setattr(nuvem, "ESPERAS_PAGINA", (0, 0, 0))
    try:
        nuvem._pagina(1)
    except nuvem.HestiaFora:
        pass
    assert chamadas == [1]


def test_so_as_descartadas_e_recomparar(tmp_path):
    biblioteca, banco, itens, _ = _cenario(tmp_path)
    tarefa = nuvem.Nuvem(banco, tmp_path / "nuvem.json")
    tarefa.itens = nuvem.comparar(itens, biblioteca, banco)
    assert tarefa.ids_dos_jogos(["1091500"], so_descartadas=True) == ["2"]
    # o usuário descarta a "1" na revisão: ela vai para Clio/Descartadas/Steam/<Jogo>
    origem = biblioteca / "Steam" / "Cyberpunk 2077" / "20201211093104_1.jpg"
    origem.replace(biblioteca / "Clio" / "Descartadas" / "Steam" / "Cyberpunk 2077" / origem.name)
    tarefa.recomparar(biblioteca)
    assert tarefa.ids_dos_jogos(["1091500"], so_descartadas=True) == ["1", "2"]


def test_leitura_sobrevive_ao_reinicio(tmp_path):
    biblioteca, banco, itens, _ = _cenario(tmp_path)
    tarefa = nuvem.Nuvem(banco, tmp_path / "nuvem.json")
    tarefa.itens, tarefa.lido_em = nuvem.comparar(itens, biblioteca, banco), "2026-11-14T16:00:00"
    tarefa.recomparar(biblioteca)
    nova = nuvem.Nuvem(banco, tmp_path / "nuvem.json")
    assert nova.lido_em == "2026-11-14T16:00:00" and [i["id"] for i in nova.itens] == ["1", "2", "3", "4"]


def test_excluir_na_revisao_apaga_so_as_do_lote(tmp_path, monkeypatch):
    biblioteca, banco, itens, _ = _cenario(tmp_path)
    pedidos = []

    def falsa(metodo, caminho, json=None, **kw):
        if caminho == "/capturas/nuvem":
            return {"paginas": 1, "itens": [dict(i) for i in itens]}
        pedidos.append(json["ids"])
        return {"apagadas": json["ids"], "falhas": []}

    monkeypatch.setattr(nuvem, "_hestia", falsa)
    # a "1" acaba de ser excluída; a "2" já estava em Descartadas antes (não é deste lote)
    origem = biblioteca / "Steam" / "Cyberpunk 2077" / "20201211093104_1.jpg"
    destino = biblioteca / "Clio" / "Descartadas" / "Steam" / "Cyberpunk 2077" / origem.name
    origem.replace(destino)
    tarefa = nuvem.Nuvem(banco, tmp_path / "nuvem.json")
    tarefa.apagar_excluidas(biblioteca, [str(destino).upper()])
    _esperar(tarefa)
    assert tarefa.erro is None and pedidos == [["1"]]
    assert tarefa.ultimo == {"acao": "apagar", "feitas": 1, "falhas": []}
    assert [i["id"] for i in tarefa.itens] == ["2", "3", "4"]
