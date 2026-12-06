import time
import zipfile

from clio import biblioteca as estrutura, revisao, takeout
from clio.analise import Analise
from clio.banco import Banco
from clio.organizar import Organizador


def _esperar(org):
    while org.rodando:
        time.sleep(0.02)


def _registrar(banco, raiz, relativo, sha, conteudo=b"x", **extra):
    caminho = raiz / relativo
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_bytes(conteudo)
    dados = {"caminho": str(caminho), "raiz": str(raiz), "nome": caminho.name, "tamanho": len(conteudo),
             "mtime": 0.0, "tipo": "foto", "sha256": sha, "dhash": "0" * 16, "data_foto": 1000.0,
             "nitidez": 500.0, "categoria_ia": "comida", "confianca": 0.9, "camera": "Samsung",
             "largura": 4000, "altura": 3000, "erro": None}
    dados.update(extra)
    banco.salvar_arquivo(dados)
    return banco.consultar("SELECT id FROM arquivos WHERE caminho = ?", (str(caminho),))[0]["id"]


def _categorias(banco):
    return {l["nome"] + "@" + l["caminho"].split("\\")[-2]: l["categoria"]
            for l in banco.consultar("SELECT nome, caminho, categoria FROM arquivos")}


def _biblioteca(tmp_path):
    raiz = (tmp_path / "Fotos").resolve()
    banco = Banco(tmp_path / "clio.db")
    ids = {
        "ano": _registrar(banco, raiz, "Google Fotos/Fotos de 2024/a.jpg", "AAA"),
        "album": _registrar(banco, raiz, "Google Fotos/RDPA 2025/a.jpg", "AAA"),
        "celular": _registrar(banco, raiz, "Celular/a.jpg", "AAA"),
        "r1": _registrar(banco, raiz, "Celular/r1.jpg", "R1", data_foto=5000.0, nitidez=900.0),
        "r2": _registrar(banco, raiz, "Celular/r2.jpg", "R2", data_foto=5002.0, nitidez=100.0),
    }
    return raiz, banco, ids


def test_copia_de_album_vira_etiqueta_e_celular_vira_duplicata(tmp_path):
    raiz, banco, ids = _biblioteca(tmp_path)
    Analise(banco, clip=None).reclassificar(raiz)
    cats = _categorias(banco)
    assert cats["a.jpg@Fotos de 2024"] == "comida"
    assert cats["a.jpg@RDPA 2025"] == "copia_album"
    assert cats["a.jpg@Celular"] == "duplicatas"
    albuns = banco.consultar("SELECT arquivo_id, nome FROM albuns")
    assert [(l["arquivo_id"], l["nome"]) for l in albuns] == [(ids["ano"], "RDPA 2025")]
    assert cats["r2.jpg@Celular"] == "quase_iguais"   # menos nítida da rajada


def test_decisoes_valem_na_classificacao(tmp_path):
    raiz, banco, ids = _biblioteca(tmp_path)
    analise = Analise(banco, clip=None)
    analise.reclassificar(raiz)
    dup = revisao.grupos(banco, raiz, "duplicatas")
    assert len(dup) == 1 and dup[0]["sugeridas"] == [ids["ano"]]
    assert {i["origem"] for i in dup[0]["itens"]} == {"Google Fotos", "Celular"}   # cópia do álbum não aparece

    revisao.decidir(banco, raiz, "duplicatas", dup[0]["chave"], [ids["celular"]])
    qi = revisao.grupos(banco, raiz, "quase_iguais")
    revisao.decidir(banco, raiz, "quase_iguais", qi[0]["chave"], [ids["r1"], ids["r2"]])
    analise.reclassificar(raiz)
    cats = _categorias(banco)
    assert cats["a.jpg@Celular"] == "comida" and cats["a.jpg@Fotos de 2024"] == "duplicatas"
    assert cats["r2.jpg@Celular"] == "comida"   # o usuário manteve as duas
    assert revisao.resumo(banco, raiz)["descartar"] == 1


def test_aceitar_sugestoes_e_aplicar_com_desfazer(tmp_path):
    raiz, banco, ids = _biblioteca(tmp_path)
    Analise(banco, clip=None).reclassificar(raiz)
    assert revisao.aceitar_sugestoes(banco, raiz, "duplicatas") == 1
    assert revisao.aceitar_sugestoes(banco, raiz, "quase_iguais") == 1
    descartar = revisao.ids_para_descartar(banco, raiz)
    assert set(descartar) == {ids["celular"], ids["r2"]}
    org = Organizador(banco)
    org.descartar(raiz, descartar)
    _esperar(org)
    assert (raiz / "Clio/Descartadas/Celular/r2.jpg").exists()
    assert not (raiz / "Celular/r2.jpg").exists()
    assert (raiz / "Celular/r1.jpg").exists()
    assert org.resumo_desfazer()["tipo"] == "excluir"
    org.desfazer()
    _esperar(org)
    assert (raiz / "Celular/r2.jpg").exists() and (raiz / "Celular/a.jpg").exists()


def test_lixeira_sai_e_trancada_vai_para_pasta_oculta(tmp_path):
    raiz = tmp_path / "Fotos"
    banco = Banco(tmp_path / "clio.db")
    (raiz / "Google Fotos/Lixeira").mkdir(parents=True)
    (raiz / "Google Fotos/Lixeira/apagada.jpg").write_bytes(b"1")
    (raiz / "Google Fotos/Pasta trancada").mkdir()
    (raiz / "Google Fotos/Pasta trancada/secreta.jpg").write_bytes(b"2")
    (raiz / "Google Fotos/Fotos de 2024").mkdir()
    assert estrutura.arrumar_pastas_especiais(raiz, banco) == {"lixeira": 1, "privado": 1}
    assert (raiz / "Clio/Descartadas/Lixeira do Google/apagada.jpg").exists()
    assert (raiz / ".privado/secreta.jpg").exists()
    assert Organizador(banco).resumo_desfazer()["tipo"] == "separar"
    assert not (raiz / "Google Fotos/Lixeira").exists() and not (raiz / "Google Fotos/Pasta trancada").exists()
    org = Organizador(banco)
    org.desfazer()
    _esperar(org)
    assert (raiz / "Google Fotos/Pasta trancada/secreta.jpg").exists()


def test_takeout_nao_importa_lixeira_e_manda_trancada_para_oculta(tmp_path):
    zip_caminho = tmp_path / "takeout-1-001.zip"
    with zipfile.ZipFile(zip_caminho, "w") as z:
        z.writestr("Takeout/Google Fotos/Lixeira/apagada.jpg", b"1")
        z.writestr("Takeout/Google Fotos/Pasta trancada/secreta.jpg", b"2")
        z.writestr("Takeout/Google Fotos/Fotos de 2024/boa.jpg", b"3")
    raiz = tmp_path / "Fotos"
    raiz.mkdir()
    banco = Banco(tmp_path / "clio.db")
    assert takeout.importar(zip_caminho, raiz, banco) == 2
    assert not (raiz / "Google Fotos/Lixeira").exists()
    assert (raiz / ".privado/secreta.jpg").exists()
    assert (raiz / "Google Fotos/Fotos de 2024/boa.jpg").exists()


def test_descartar_todas_do_grupo(tmp_path):
    raiz, banco, ids = _biblioteca(tmp_path)
    analise = Analise(banco, clip=None)
    analise.reclassificar(raiz)
    grupo = revisao.grupos(banco, raiz, "quase_iguais")[0]
    revisao.decidir(banco, raiz, "quase_iguais", grupo["chave"], [])
    assert set(revisao.ids_para_descartar(banco, raiz)) == {ids["r1"], ids["r2"]}
    analise.reclassificar(raiz)
    cats = _categorias(banco)
    assert cats["r1.jpg@Celular"] == "quase_iguais" and cats["r2.jpg@Celular"] == "quase_iguais"
    assert revisao.grupos(banco, raiz, "quase_iguais")[0]["manter"] == []   # decidido, sem nenhuma mantida


def test_olhos_por_sha_com_cache(tmp_path, monkeypatch):
    from clio import olhos
    raiz, banco, ids = _biblioteca(tmp_path)
    chamadas = []
    monkeypatch.setattr(olhos, "analisar", lambda caminho: chamadas.append(caminho) or {"rostos": 2, "fechados": 1, "piscada": 0.8})
    primeira = olhos.para_arquivos(banco, [ids["r1"], ids["r2"], ids["ano"], ids["album"]])
    assert primeira[ids["r1"]] == {"rostos": 2, "fechados": 1, "piscada": 0.8}
    assert len(chamadas) == 3                      # "ano" e "album" têm o mesmo SHA: uma análise só
    olhos.para_arquivos(banco, [ids["r1"], ids["celular"]])
    assert len(chamadas) == 3                      # tudo veio do cache (o celular também tem o SHA "AAA")


def test_print_da_steam_vence_a_copia_do_google(tmp_path):
    raiz = (tmp_path / "Fotos").resolve()
    banco = Banco(tmp_path / "clio.db")
    google = _registrar(banco, raiz, "Google Fotos/Fotos de 2016/p.jpg", "BNS")
    album = _registrar(banco, raiz, "Google Fotos/B&S/p.jpg", "BNS")
    steam = _registrar(banco, raiz, "Steam/Blade & Soul NEO/p.jpg", "BNS")
    Analise(banco, clip=None).reclassificar(raiz)
    cats = {l["id"]: l["categoria"] for l in banco.consultar("SELECT id, categoria FROM arquivos")}
    assert cats[google] == "duplicatas" and cats[album] == "copia_album" and cats[steam] != "duplicatas"
    grupo = revisao.grupos(banco, raiz, "duplicatas")[0]
    assert grupo["sugeridas"] == [steam] and {i["origem"] for i in grupo["itens"]} == {"Steam", "Google Fotos"}


def test_aceitar_mantendo_a_origem_escolhida(tmp_path):
    raiz, banco, ids = _biblioteca(tmp_path)
    Analise(banco, clip=None).reclassificar(raiz)
    assert revisao.grupos(banco, raiz, "duplicatas")[0]["sugeridas"] == [ids["ano"]]   # Google Fotos
    assert revisao.aceitar_sugestoes(banco, raiz, "duplicatas", origem="Celular") == 1
    assert ids["ano"] in revisao.ids_para_descartar(banco, raiz) and ids["celular"] not in revisao.ids_para_descartar(banco, raiz)


def test_origem_ausente_fica_com_a_sugestao():
    grupo = {"itens": [{"id": 1, "origem": "Google Fotos"}, {"id": 2, "origem": "Steam"}], "sugeridas": [2]}
    assert revisao.manter_da_origem(grupo, "Celular") == {2}
    assert revisao.manter_da_origem(grupo, "Google Fotos") == {1}
    assert revisao.manter_da_origem(grupo, None) == {2}


def test_rajadas_juntadas_somam_as_decisoes(tmp_path):
    raiz, banco, ids = _biblioteca(tmp_path)
    analise = Analise(banco, clip=None)
    # Antes: duas rajadas separadas, cada uma já decidida.
    banco.executar("UPDATE arquivos SET dhash = 'ffffffffffffffff' WHERE id IN (?, ?)", (ids["r1"], ids["r2"]))
    w1 = _registrar(banco, raiz, "Celular/w1.jpg", "W1", data_foto=900_000.0, dhash="00ffffffffffffff")
    w2 = _registrar(banco, raiz, "Celular/w2.jpg", "W2", data_foto=900_001.0, dhash="00fffffffffffff0")
    analise.reclassificar(raiz)
    assert len(revisao.grupos(banco, raiz, "quase_iguais")) == 2
    a, b = revisao.grupos(banco, raiz, "quase_iguais")
    revisao.decidir(banco, raiz, "quase_iguais", a["chave"], [ids["r1"]])
    revisao.decidir(banco, raiz, "quase_iguais", b["chave"], [w2])
    # Depois: a w1 é a mesma foto que a r1 (cópia), os grupos viram um só.
    banco.executar("UPDATE arquivos SET dhash = 'fffffffffffffffe' WHERE id = ?", (w1,))
    analise.reclassificar(raiz)
    grupos = revisao.grupos(banco, raiz, "quase_iguais")
    assert len(grupos) == 1
    assert set(grupos[0]["manter"]) == {ids["r1"], w2}
    assert set(revisao.ids_para_descartar(banco, raiz)) == {ids["r2"], w1}


def test_copia_recomprimida_do_google_vira_duplicata_do_print_da_steam(tmp_path):
    import numpy as np
    from clio import google_fotos
    raiz = (tmp_path / "Fotos").resolve()
    banco = Banco(tmp_path / "clio.db")
    vetor = (np.ones(4, dtype=np.float32) / 2).tobytes()
    comum = {"dhash": "ffff0000ffff0000", "largura": 1364, "altura": 768, "embedding": vetor}
    steam = _registrar(banco, raiz, "Steam/Blade & Soul/p.jpg", "STEAM", conteudo=b"x" * 850, **comum)
    google = _registrar(banco, raiz, "Google Fotos/Fotos de 2018/p.jpg", "GOOGLE", conteudo=b"x" * 400,
                        data_foto=1000.0 + 4 * 3600, **comum)
    outro = _registrar(banco, raiz, "Steam/Blade & Soul/q.jpg", "OUTRO", dhash="ffff0000ffff0003",
                       largura=1364, altura=768, embedding=vetor)
    analise = Analise(banco, clip=None)
    analise.reclassificar(raiz)
    cats = {l["id"]: l["categoria"] for l in banco.consultar("SELECT id, categoria FROM arquivos")}
    assert cats[google] == "duplicatas" and cats[steam] != "duplicatas" and cats[outro] != "duplicatas"
    grupo = revisao.grupos(banco, raiz, "duplicatas")[0]
    assert {i["id"] for i in grupo["itens"]} == {steam, google} and grupo["sugeridas"] == [steam]
    revisao.decidir(banco, raiz, "duplicatas", grupo["chave"], [steam])
    assert revisao.ids_para_descartar(banco, raiz) == [google]
    # Descartada a cópia do Google, o Limpar Google ainda sabe que ela fica na Steam.
    banco.executar("DELETE FROM arquivos WHERE id = ?", (google,))
    assert google_fotos._onde_fica(google_fotos._mapa_copias(banco, raiz), raiz, "GOOGLE") == "Steam"


def test_decisao_antiga_de_duplicata_leva_a_copia_recomprimida(tmp_path):
    import numpy as np
    raiz = (tmp_path / "Fotos").resolve()
    banco = Banco(tmp_path / "clio.db")
    steam = _registrar(banco, raiz, "Steam/Jogo/p.jpg", "AAA")
    igual = _registrar(banco, raiz, "Google Fotos/Fotos de 2018/p.jpg", "AAA")
    analise = Analise(banco, clip=None)
    analise.reclassificar(raiz)
    revisao.decidir(banco, raiz, "duplicatas", "AAA", [steam])
    # Depois chega a cópia recomprimida (e a IA da biblioteca toda).
    vetor = (np.ones(4, dtype=np.float32) / 2).tobytes()
    banco.executar("UPDATE arquivos SET embedding = ?", (vetor,))
    recomprimida = _registrar(banco, raiz, "Google Fotos/Fotos de 2018/p2.jpg", "ZZZ", embedding=vetor)
    analise.reclassificar(raiz)
    grupo = revisao.grupos(banco, raiz, "duplicatas")[0]
    assert {i["id"] for i in grupo["itens"]} == {steam, igual, recomprimida}
    assert grupo["manter"] == [steam]
    assert set(revisao.ids_para_descartar(banco, raiz)) == {igual, recomprimida}


def test_resumo_conta_os_prints_da_steam(tmp_path):
    raiz, banco, ids = _biblioteca(tmp_path)
    analise = Analise(banco, clip=None)
    analise.reclassificar(raiz)
    dup = revisao.grupos(banco, raiz, "duplicatas")
    revisao.decidir(banco, raiz, "duplicatas", dup[0]["chave"], [ids["celular"]])
    assert revisao.resumo(banco, raiz)["steam"] == 0
    banco.executar("UPDATE arquivos SET caminho = ? WHERE id = ?", (str(raiz / "Steam" / "Jogo" / "a.jpg"), ids["ano"]))
    assert revisao.resumo(banco, raiz)["steam"] == 1


def test_parecidas_mantidas_nao_voltam_sem_foto_nova(tmp_path):
    raiz, banco, ids = _biblioteca(tmp_path)
    analise = Analise(banco, clip=None)
    analise.reclassificar(raiz)
    grupo = revisao.grupos(banco, raiz, "quase_iguais")[0]
    revisao.decidir(banco, raiz, "quase_iguais", grupo["chave"], [ids["r1"], ids["r2"]])
    banco.executar("UPDATE revisoes SET aplicada = 1")   # Excluir direto, sem reclassificar antes
    analise.reclassificar(raiz)
    assert revisao.grupos(banco, raiz, "quase_iguais") == []   # só as duas: não voltam

    r3 = _registrar(banco, raiz, "Celular/r3.jpg", "R3", data_foto=5004.0, nitidez=950.0)
    analise.reclassificar(raiz)
    grupos = revisao.grupos(banco, raiz, "quase_iguais")
    assert len(grupos) == 1 and r3 in [i["id"] for i in grupos[0]["itens"]]   # foto nova parecida: volta
    assert sorted(grupos[0]["sugeridas"]) == sorted([ids["r1"], ids["r2"]])

    revisao.decidir(banco, raiz, "quase_iguais", grupos[0]["chave"], [r3])   # agora fica só uma
    analise.reclassificar(raiz)
    assert {l["sha256"] for l in banco.consultar("SELECT sha256 FROM parecidas_mantidas")} == {"R3"}


def test_mantidas_em_grupos_separados_nao_voltam_juntas(tmp_path):
    """Grupos que se juntam (o descarte tirou a foto do meio) não voltam se
    todas as fotos já foram mantidas em alguma revisão."""
    raiz, banco, ids = _biblioteca(tmp_path)
    analise = Analise(banco, clip=None)
    analise.reclassificar(raiz)
    grupo = revisao.grupos(banco, raiz, "quase_iguais")[0]
    revisao.decidir(banco, raiz, "quase_iguais", grupo["chave"], [ids["r1"]])
    _registrar(banco, raiz, "Celular/r3.jpg", "R3", data_foto=5004.0, nitidez=950.0)
    banco.executar("INSERT INTO parecidas_mantidas (sha256) VALUES ('R3')")   # mantida noutro grupo
    banco.executar("UPDATE revisoes SET aplicada = 1")
    banco.executar("DELETE FROM arquivos WHERE id = ?", (ids["r2"],))   # a descartada saiu da biblioteca
    analise.reclassificar(raiz)
    assert revisao.grupos(banco, raiz, "quase_iguais") == []


def _foto_real(banco, raiz, relativo, conteudo, **extra):
    import hashlib
    return _registrar(banco, raiz, relativo, hashlib.sha256(conteudo).hexdigest(), conteudo, **extra)


def test_excluir_leva_as_copias_de_album_e_nao_volta(tmp_path):
    """A mesma foto em três pastas do Takeout: excluída na revisão, saem as
    três (antes a cópia de álbum seguinte virava a oficial e voltava)."""
    raiz = (tmp_path / "Fotos").resolve()
    banco = Banco(tmp_path / "clio.db")
    analise = Analise(banco, clip=None)
    fica = _foto_real(banco, raiz, "Google Fotos/Fotos de 2021/fica.jpg", b"fica", data_foto=5000.0, nitidez=900.0)
    sai = [_foto_real(banco, raiz, f"Google Fotos/{pasta}/sai.jpg", b"sai", data_foto=5002.0, nitidez=100.0)
           for pasta in ("Fotos de 2021", "Casamento", "Eu")]
    analise.reclassificar(raiz)
    grupo = revisao.grupos(banco, raiz, "quase_iguais")[0]
    revisao.decidir(banco, raiz, "quase_iguais", grupo["chave"], [fica])
    assert set(revisao.ids_para_descartar(banco, raiz)) == set(sai)
    org = Organizador(banco)
    org.descartar(raiz, revisao.ids_para_descartar(banco, raiz))
    _esperar(org)
    banco.executar("UPDATE revisoes SET aplicada = 1")
    analise.reclassificar(raiz)
    assert revisao.grupos(banco, raiz, "quase_iguais") == []
    assert revisao.ids_para_descartar(banco, raiz) == []


def test_sobra_de_exclusao_antiga_vai_no_proximo_excluir(tmp_path):
    """Biblioteca já com a sobra (a 0.32.0 movia só a oficial): ela não volta
    para a revisão e entra no próximo Excluir; foto mantida nunca é sobra."""
    raiz = (tmp_path / "Fotos").resolve()
    banco = Banco(tmp_path / "clio.db")
    analise = Analise(banco, clip=None)
    fica = _foto_real(banco, raiz, "Google Fotos/Fotos de 2021/fica.jpg", b"fica", data_foto=5000.0, nitidez=900.0)
    oficial = _foto_real(banco, raiz, "Google Fotos/Fotos de 2021/sai.jpg", b"sai", data_foto=5002.0, nitidez=100.0)
    sobra = _foto_real(banco, raiz, "Google Fotos/Eu/sai.jpg", b"sai", data_foto=5002.0, nitidez=100.0)
    analise.reclassificar(raiz)
    revisao.decidir(banco, raiz, "quase_iguais", revisao.grupos(banco, raiz, "quase_iguais")[0]["chave"], [fica])
    org = Organizador(banco)
    org.descartar(raiz, [oficial])   # como fazia a 0.32.0: só a oficial
    _esperar(org)
    banco.executar("UPDATE revisoes SET aplicada = 1")
    analise.reclassificar(raiz)
    assert revisao.grupos(banco, raiz, "quase_iguais") == []
    assert revisao.ids_para_descartar(banco, raiz) == [sobra]
    assert revisao.resumo(banco, raiz)["descartar"] == 1

    # Se o usuário tivesse mantido essa foto em alguma revisão, não seria sobra.
    banco.executar("INSERT INTO revisoes (tipo, chave, manter, descartar, aplicada) VALUES ('duplicatas', 'x', ?, '[]', 1)",
                   (f"[{sobra}]",))
    assert revisao.sobras(banco, raiz) == []


def test_excluir_da_categoria_leva_as_copias_de_album(tmp_path):
    raiz = (tmp_path / "Fotos").resolve()
    banco = Banco(tmp_path / "clio.db")
    a = _foto_real(banco, raiz, "Google Fotos/Fotos de 2021/a.jpg", b"a")
    copia = _foto_real(banco, raiz, "Google Fotos/Eu/a.jpg", b"a")
    outra = _foto_real(banco, raiz, "Google Fotos/Fotos de 2021/b.jpg", b"b")
    assert revisao.com_copias(banco, raiz, [a]) == sorted([a, copia])
    assert outra not in revisao.com_copias(banco, raiz, [a])
