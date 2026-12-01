import datetime

import numpy as np

from clio import colecoes, divisoes, jogos
from clio.banco import Banco


def _t(dia, hora=12):
    return datetime.datetime.fromisoformat(f"{dia}T{hora:02d}:00:00").timestamp()


def _fotos(*grupos):
    """[(dia, quantas)] -> fotos com ids seguidos, uma por hora a partir do meio-dia."""
    fotos, n = [], 0
    for dia, quantas in grupos:
        for h in range(quantas):
            fotos.append({"id": n, "data_foto": _t(dia) + h * 600, "lat": None, "lng": None})
            n += 1
    return fotos


def test_poucas_saidas_grandes_divide_por_saida_e_o_resto_fica_em_avulsas():
    fotos = _fotos(("2023-05-20", 30), ("2024-08-10", 20), ("2022-01-01", 2), ("2022-03-01", 1))
    assert divisoes.automatica(fotos, recorrente=False) == "saida"
    rotulos = divisoes.dividir(fotos, "saida")
    assert set(rotulos.values()) == {"mai 2023", "ago 2024", "Avulsas"}
    assert list(rotulos.values()).count("Avulsas") == 3


def test_encontro_que_se_repete_divide_por_edicao_mesmo_com_um_dia_sem_foto():
    # RDPA 2025: sexta e domingo (sábado sem foto) é um encontro só.
    fotos = _fotos(("2024-10-04", 30), ("2025-10-03", 10), ("2025-10-05", 15))
    assert divisoes.automatica(fotos, recorrente=True) == "edicao"
    assert set(divisoes.dividir(fotos, "edicao").values()) == {"2024", "2025"}


def test_fotos_espalhadas_por_anos_dividem_por_ano_e_pequena_nao_divide():
    espalhadas = _fotos(*[(f"{ano}-0{m}-01", 2) for ano in (2019, 2020, 2021, 2022) for m in range(1, 8)])
    assert divisoes.automatica(espalhadas, recorrente=False) == "ano"
    assert divisoes.automatica(_fotos(("2020-01-01", 10), ("2021-01-01", 10)), recorrente=False) == "nenhuma"
    assert divisoes.dividir(espalhadas, "nenhuma") == {}


def _foto(banco, raiz, n, *, album=None, emb=None, categoria="festas", dia="2025-10-04"):
    caminho = f"{raiz}/Google Fotos/{album or 'Fotos de 2025'}/f{n}.jpg"
    banco.salvar_arquivo({"caminho": caminho, "raiz": raiz, "nome": f"f{n}.jpg", "tamanho": 1, "mtime": 0.0,
                          "tipo": "foto", "sha256": f"sha{n}", "data_foto": _t(dia), "categoria": categoria})
    arquivo_id = banco.consultar("SELECT id FROM arquivos WHERE caminho = ?", (caminho,))[0]["id"]
    if emb is not None:
        vetor = np.array(emb, dtype=np.float32)
        banco.executar("UPDATE arquivos SET embedding = ? WHERE id = ?", ((vetor / np.linalg.norm(vetor)).tobytes(), arquivo_id))
    if album:
        banco.executar("INSERT INTO albuns (arquivo_id, nome) VALUES (?, ?)", (arquivo_id, album))
    return arquivo_id


def test_sugere_fotos_parecidas_e_as_aceitas_entram_na_colecao(tmp_path):
    banco = Banco(tmp_path / "clio.db")
    raiz = str(tmp_path)
    for n in range(12):
        _foto(banco, raiz, n, album="Praia", emb=[1, 0.05 * n, 0])
    parecida = _foto(banco, raiz, 50, emb=[1, 0.1, 0])
    outra = _foto(banco, raiz, 51, emb=[1, 0.2, 0.02])
    _foto(banco, raiz, 52, emb=[0, 0, 1])                                   # diferente: não sugere
    _foto(banco, raiz, 53, emb=[1, 0.1, 0], categoria="prints")             # tela: não sugere
    assert {f["id"] for f in colecoes.sugestoes_fotos(banco, raiz, "Praia")} == {parecida, outra}

    colecoes.decidir_fotos(banco, raiz, "Praia", incluir=[parecida], recusar=[outra])
    por_id, _ = colecoes.calcular(banco, raiz)
    assert "Praia" in por_id[parecida] and "Praia" not in por_id.get(outra, set())
    assert colecoes.sugestoes_fotos(banco, raiz, "Praia") == []             # decididas não voltam


def test_album_com_jogo_vai_para_os_jogos_e_wallpaper_nao(tmp_path):
    banco = Banco(tmp_path / "clio.db")
    raiz = str(tmp_path)
    bdo = [_foto(banco, raiz, n, album="BDO", categoria="prints") for n in range(6)]
    for n in range(6):
        _foto(banco, raiz, 20 + n, album="Wallpaper", categoria="prints")
    jogos.decidir(banco, bdo, "Black Desert SA")
    _, info = colecoes.calcular(banco, raiz)
    assert info["BDO"]["jogos"] and not info["Wallpaper"]["jogos"]
    assert set(jogos.calcular(banco, raiz).values()) == {"Black Desert"}    # apelido do nome da Steam


def test_divisao_escolhida_pelo_usuario_vence_a_automatica(tmp_path):
    banco = Banco(tmp_path / "clio.db")
    raiz = str(tmp_path)
    for n in range(60):
        _foto(banco, raiz, n, album="Eu", dia=f"{2015 + n % 6}-0{1 + n % 9}-10")
    _, info = colecoes.calcular(banco, raiz)
    assert info["Eu"]["divisao"] == "ano" and info["Eu"]["secoes"]
    colecoes.ajustar(banco, ["Eu"], divisao="nenhuma")
    _, info = colecoes.calcular(banco, raiz)
    assert info["Eu"]["divisao"] == "nenhuma" and info["Eu"]["divisao_auto"] == "ano" and info["Eu"]["secoes"] == {}
    colecoes.ajustar(banco, ["Eu"], divisao="auto")
    assert colecoes.calcular(banco, raiz)[1]["Eu"]["divisao"] == "ano"
