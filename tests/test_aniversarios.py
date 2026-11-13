import datetime

import numpy as np

from clio import aniversarios
from clio.banco import Banco


class ClipFalso:
    """Vetores fixos: o "bolo" é o eixo 0; cada cena de contraste, outro eixo."""

    def vetor_texto(self, prompts):
        if prompts == aniversarios.PROMPTS_ANIVERSARIO:
            eixo = 0
        else:
            eixo = 1 + aniversarios.PROMPTS_CONTRASTE.index(prompts[0])
        vetor = np.zeros(16, dtype=np.float32)
        vetor[eixo] = 1
        return vetor


BOLO = np.eye(16, dtype=np.float32)[0]
FESTA = np.eye(16, dtype=np.float32)[1]
_contador = [0]


def _foto(banco, raiz, dia, pessoas, embedding):
    _contador[0] += 1
    n = _contador[0]
    data = datetime.datetime.fromisoformat(f"{dia}T15:00:00").timestamp()
    caminho = f"{raiz}/f{n}.jpg"
    banco.salvar_arquivo({"caminho": caminho, "raiz": raiz, "nome": f"f{n}.jpg", "tamanho": 1, "mtime": 0.0,
                          "tipo": "foto", "sha256": f"s{n}", "data_foto": data, "categoria": "festas",
                          "embedding": embedding.tobytes()})
    arquivo_id = banco.consultar("SELECT id FROM arquivos WHERE caminho = ?", (caminho,))[0]["id"]
    for nome in pessoas:
        banco.executar("INSERT INTO pessoas (arquivo_id, nome) VALUES (?, ?)", (arquivo_id, nome))
    return arquivo_id


def _biblioteca(tmp_path):
    aniversarios._vetores = None
    banco = Banco(tmp_path / "clio.db")
    raiz = str(tmp_path)
    for n in range(30):   # o dono aparece em tudo
        _foto(banco, raiz, f"2021-0{1 + n % 9}-1{n % 9}", ["Eu"], FESTA)
    for ano in (2020, 2022):   # aniversário da Carla em 7/mai, com bolo
        for _ in range(3):
            _foto(banco, raiz, f"{ano}-05-07", ["Eu", "Carla"], BOLO)
    for _ in range(3):         # 2023: Carla perto de 7/mai, sem bolo
        _foto(banco, raiz, "2023-05-09", ["Carla"], FESTA)
    _foto(banco, raiz, "2022-09-19", ["Eu"], BOLO)    # festa que passa da meia-noite
    _foto(banco, raiz, "2022-09-20", ["Eu"], BOLO)
    return banco, raiz


def test_detecta_e_sugere_pela_data_que_se_repete(tmp_path):
    banco, raiz = _biblioteca(tmp_path)
    eventos = {e["chave"]: e for e in aniversarios.eventos(banco, raiz, ClipFalso())}
    assert set(eventos) == {"2020-05-07", "2022-05-07", "2022-09-19"}
    assert eventos["2022-09-19"]["dias"] == ["2022-09-19", "2022-09-20"]   # um evento só
    assert eventos["2022-05-07"]["sugestao"] == "Carla"                   # não o dono, que está em tudo
    assert aniversarios.dono(banco, raiz) == "Eu"


def test_confirmar_ensina_a_data_e_acha_outros_anos(tmp_path):
    banco, raiz = _biblioteca(tmp_path)
    aniversarios.decidir(banco, "2022-05-07", ["2022-05-07"], "Carla", "confirmado")
    eventos = {e["chave"]: e for e in aniversarios.eventos(banco, raiz, ClipFalso())}
    assert eventos["2022-05-07"]["status"] == "confirmado" and eventos["2022-05-07"]["pessoa"] == "Carla"
    assert eventos["2023-05-09"]["motivo"] == "data"            # sem bolo, mas perto da data da Carla
    assert eventos["2023-05-09"]["sugestao"] == "Carla"
    assert eventos["2020-05-07"]["sugestao"] == "Carla"


def test_nao_e_aniversario_e_confirmacao_exige_nome(tmp_path):
    banco, raiz = _biblioteca(tmp_path)
    aniversarios.decidir(banco, "2022-09-19", ["2022-09-19", "2022-09-20"], None, "nao_e")
    eventos = {e["chave"]: e for e in aniversarios.eventos(banco, raiz, ClipFalso())}
    assert eventos["2022-09-19"]["status"] == "nao_e"
    try:
        aniversarios.decidir(banco, "2020-05-07", ["2020-05-07"], "  ", "confirmado")
        raise AssertionError("deveria exigir o nome")
    except ValueError:
        pass
