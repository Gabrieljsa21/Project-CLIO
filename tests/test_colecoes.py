import datetime
import json

from clio import colecoes
from clio.analise import Analise
from clio.banco import Banco
from clio.midia import ler_json_takeout

CASA = (-23.55, -46.63)
SITIO = (-23.40, -46.80)     # ~25 km de casa


def _foto(banco, raiz, n, *, album=None, lugar=None, dia="2025-10-04", pessoas=()):
    caminho = f"{raiz}/Google Fotos/{album or 'Fotos de 2025'}/f{n}.jpg"
    data = datetime.datetime.fromisoformat(f"{dia}T12:00:00").timestamp()
    banco.salvar_arquivo({"caminho": caminho, "raiz": raiz, "nome": f"f{n}.jpg", "tamanho": 1, "mtime": 0.0,
                          "tipo": "foto", "sha256": f"sha{n}", "data_foto": data, "categoria": "festas",
                          "lat": lugar[0] if lugar else None, "lng": lugar[1] if lugar else None})
    arquivo_id = banco.consultar("SELECT id FROM arquivos WHERE caminho = ?", (caminho,))[0]["id"]
    if album:
        banco.executar("INSERT INTO albuns (arquivo_id, nome) VALUES (?, ?)", (arquivo_id, album))
    for nome in pessoas:
        banco.executar("INSERT INTO pessoas (arquivo_id, nome) VALUES (?, ?)", (arquivo_id, nome))
    return arquivo_id


def test_nome_da_colecao_tira_o_ano():
    assert colecoes.nome_da_colecao("RDPA 2025") == "RDPA"
    assert colecoes.nome_da_colecao("JS 05-2026") == "JS"
    assert colecoes.nome_da_colecao("Casamento Alice") == "Casamento Alice"


def test_colecao_de_lugar_cresce_pelo_gps_mas_nao_perto_de_casa(tmp_path):
    banco = Banco(tmp_path / "clio.db")
    raiz = str(tmp_path)
    for n in range(20):
        _foto(banco, raiz, 100 + n, lugar=CASA, dia="2024-01-01")           # a casa: maioria das fotos
    for n in range(6):
        _foto(banco, raiz, n, album="RDPA 2025", lugar=SITIO)
        _foto(banco, raiz, 10 + n, album="Pets", lugar=CASA)
    no_sitio = _foto(banco, raiz, 50, lugar=SITIO, dia="2023-05-28")        # outro ano, mesmo lugar
    por_id, info = colecoes.calcular(banco, raiz)
    assert info["RDPA"]["recorrente"] and info["RDPA"]["pelo_lugar"] == 1
    assert "RDPA" in por_id[no_sitio]
    assert info["Pets"]["pelo_lugar"] == 0   # perto de casa: não puxa as fotos de casa


def test_sugestoes_pela_turma_e_confirmacao(tmp_path):
    banco = Banco(tmp_path / "clio.db")
    raiz = str(tmp_path)
    turma = ["Alice", "Bia", "Caio"]
    for n in range(4):
        _foto(banco, raiz, n, album="RDPA 2025", pessoas=turma)
    a = _foto(banco, raiz, 20, dia="2023-05-27", pessoas=turma)
    b = _foto(banco, raiz, 21, dia="2023-05-28", pessoas=turma)
    _foto(banco, raiz, 22, dia="2023-05-28")                               # sem marcação: entra no dia
    _foto(banco, raiz, 30, dia="2022-01-01", pessoas=["Alice"])               # só 1 da turma: não sugere
    eventos = colecoes.sugestoes(banco, raiz, "RDPA")
    assert [e["dias"] for e in eventos] == [["2023-05-27", "2023-05-28"]]
    assert eventos[0]["fotos"] == 3 and eventos[0]["turma"] == turma

    colecoes.decidir_dias(banco, "RDPA", eventos[0]["dias"], True)
    por_id, _ = colecoes.calcular(banco, raiz)
    assert "RDPA" in por_id[a] and "RDPA" in por_id[b]
    assert colecoes.sugestoes(banco, raiz, "RDPA") == []   # decidido: some das sugestões


def test_pessoas_do_json_do_takeout(tmp_path):
    arquivo = tmp_path / "f.jpg.json"
    arquivo.write_text(json.dumps({"title": "f.jpg", "people": [{"name": "Alice"}, {"name": "Bia"}, {}]}), encoding="utf-8")
    _titulo, info = ler_json_takeout(arquivo)
    assert info["pessoas"] == ["Alice", "Bia"]


def test_gravar_pessoas_a_partir_do_mapa_do_takeout(tmp_path):
    banco = Banco(tmp_path / "clio.db")
    raiz = tmp_path / "Fotos"
    caminho = raiz / "Google Fotos" / "Fotos de 2025" / "f.jpg"
    banco.salvar_arquivo({"caminho": str(caminho), "raiz": str(raiz), "nome": "f.jpg", "tamanho": 1,
                          "mtime": 0.0, "tipo": "foto"})
    takeout = {str(caminho).lower(): {"pessoas": ["Alice"]}}
    Analise(banco, clip=None)._gravar_pessoas(raiz, takeout)
    assert [l["nome"] for l in banco.consultar("SELECT nome FROM pessoas")] == ["Alice"]


def test_renomear_ocultar_e_juntar(tmp_path):
    banco = Banco(tmp_path / "clio.db")
    raiz = str(tmp_path)
    a = _foto(banco, raiz, 1, album="Virtual Realms")
    b = _foto(banco, raiz, 2, album="Exploring the Unknown")
    c = _foto(banco, raiz, 3, album="Chácara")
    colecoes.ajustar(banco, ["Virtual Realms"], oculta=True)
    colecoes.ajustar(banco, ["Exploring the Unknown"], nome="Jogos")
    colecoes.ajustar(banco, ["Chácara"], nome="Jogos")            # mesmo nome: viram uma coleção só
    por_id, info = colecoes.calcular(banco, raiz)
    assert a not in por_id and "Virtual Realms" not in info
    assert por_id[b] == {"Jogos"} and por_id[c] == {"Jogos"}
    assert sorted(info["Jogos"]["originais"]) == ["Chácara", "Exploring the Unknown"]
    assert [o["original"] for o in colecoes.ocultas(banco, raiz)] == ["Virtual Realms"]
    colecoes.ajustar(banco, ["Virtual Realms"], oculta=False)
    colecoes.ajustar(banco, ["Chácara"], nome="")                  # vazio volta ao nome do álbum
    por_id, info = colecoes.calcular(banco, raiz)
    assert por_id[a] == {"Virtual Realms"} and por_id[c] == {"Chácara"}


def test_renomear_nao_perde_dias_confirmados(tmp_path):
    banco = Banco(tmp_path / "clio.db")
    raiz = str(tmp_path)
    turma = ["Alice", "Bia", "Caio"]
    for n in range(4):
        _foto(banco, raiz, n, album="RDPA 2025", pessoas=turma)
    outro_ano = _foto(banco, raiz, 20, dia="2023-05-27", pessoas=turma)
    colecoes.ajustar(banco, ["RDPA"], nome="Sítio da galera")
    eventos = colecoes.sugestoes(banco, raiz, "Sítio da galera")
    assert [e["dias"] for e in eventos] == [["2023-05-27"]]
    colecoes.decidir_dias(banco, "Sítio da galera", ["2023-05-27"], True, raiz)
    colecoes.ajustar(banco, ["RDPA"], nome="")                     # volta a se chamar RDPA
    por_id, _ = colecoes.calcular(banco, raiz)
    assert "RDPA" in por_id[outro_ano]


def test_sugestoes_da_agenda(tmp_path):
    banco = Banco(tmp_path / "clio.db")
    raiz = str(tmp_path)
    for n in range(4):
        _foto(banco, raiz, n, album="RDPA 2025")
    for n in range(6):
        _foto(banco, raiz, 10 + n, album="Eu", dia="2022-07-30")          # em "Eu": não impede a sugestão
        _foto(banco, raiz, 20 + n, dia="2026-11-21")
    _foto(banco, raiz, 30, dia="2022-10-29")                               # só 1 foto: não sugere
    agenda = [
        {"titulo": "Casamento Lucas", "inicio": datetime.date(2022, 7, 30), "fim": datetime.date(2022, 7, 30)},
        {"titulo": "RDPA 5.0", "inicio": datetime.date(2026, 11, 20), "fim": datetime.date(2026, 11, 22)},
        {"titulo": "Casamento Leo", "inicio": datetime.date(2022, 10, 29), "fim": datetime.date(2022, 10, 29)},
        {"titulo": "Aniversário Alice", "inicio": datetime.date(2022, 7, 30), "fim": datetime.date(2022, 7, 30)},
    ]
    sugestoes = {s["titulo"]: s for s in colecoes.sugestoes_agenda(banco, raiz, agenda)}
    assert set(sugestoes) == {"Casamento Lucas", "RDPA 5.0"}
    assert sugestoes["RDPA 5.0"]["colecao"] == "RDPA" and sugestoes["RDPA 5.0"]["existente"]
    assert not sugestoes["Casamento Lucas"]["existente"]
    colecoes.decidir_dias(banco, "Casamento Lucas", sugestoes["Casamento Lucas"]["dias"], True, raiz)
    por_id, info = colecoes.calcular(banco, raiz)
    assert "Casamento Lucas" in info and len([i for i, c in por_id.items() if "Casamento Lucas" in c]) == 6
    assert "Casamento Lucas" not in {s["titulo"] for s in colecoes.sugestoes_agenda(banco, raiz, agenda)}


def test_melhores_fotos_espalhadas_pelo_evento(tmp_path):
    banco = Banco(tmp_path / "clio.db")
    raiz = str(tmp_path)
    ids = []
    for n in range(30):   # 30 fotos, uma a cada 30 s: as nítidas estão todas no começo
        arquivo_id = _foto(banco, raiz, n)
        banco.executar("UPDATE arquivos SET data_foto = ?, nitidez = ? WHERE id = ?", (1000 + 30 * n, 1000 - n, arquivo_id))
        ids.append(arquivo_id)
    banco.executar("UPDATE arquivos SET categoria = 'borradas' WHERE id = ?", (ids[1],))
    escolhidas = colecoes.melhores_fotos(banco, ids, 5)
    assert len(escolhidas) == 5 and ids[1] not in escolhidas and escolhidas[0] == ids[0]
    datas = [1000 + 30 * ids.index(i) for i in escolhidas]
    assert all(b - a >= colecoes.MELHORES_INTERVALO_S for a, b in zip(datas, datas[1:]))
    assert colecoes.melhores_fotos(banco, ids[:3], 5) == [ids[0], ids[2]]   # poucas: todas menos a borrada
