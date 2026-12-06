"""Jogos: prints separados por jogo (pedido do usuário, 2026-11-13: "nos
prints de jogos, quero q seja possivel separar por jogo").

O jogo de cada arquivo vem de, em ordem:
1. a decisão do usuário (tabela `jogo_arquivos`; jogo NULL = "não é jogo");
2. a pasta da Steam importada (`<biblioteca>/Steam/<Jogo>/`).

Sugestões para confirmar (o usuário edita o nome e confirma):
- **Álbum de jogo**: álbum do Google em que a maioria das fotos é print
  ("BDO", "B&S") vira um jogo com o nome do álbum.
- **Parecidos**: print sem jogo cujo vizinho mais parecido (CLIP) já tem jogo
  sugere o mesmo jogo (a interface de um jogo é sempre igual).
"""

from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from clio import steam
from clio.banco import Banco
from clio.categorias import CATEGORIAS_TELA

FRACAO_PRINTS_ALBUM = 0.6
# Mesmo jogo com nomes diferentes (pedido do usuário, 2026-12-01): a pasta da
# Steam chama de "Black Desert SA" o mesmo jogo do álbum "BDO" (e 2026-12-05:
# "Blade & Soul NEO" é o Blade & Soul do álbum "B&S").
APELIDOS = {"Black Desert SA": "Black Desert", "Blade & Soul NEO": "Blade & Soul"}


def pastas_do_jogo(nome: str) -> list[str]:
    """Pastas da Steam que aparecem com este nome (ele e os apelidos dele)."""
    return [nome] + [pasta for pasta, apelido in APELIDOS.items() if apelido == nome]
SIMILARIDADE_MINIMA = 0.86
MIN_PARECIDOS = 3


def album_de_jogo(categorias: list[str]) -> bool:
    """Álbum em que a maioria das fotos é print ("BDO", "Virtual Realms")."""
    return len(categorias) >= 5 and sum(1 for c in categorias if c in CATEGORIAS_TELA) / len(categorias) >= FRACAO_PRINTS_ALBUM


def calcular(banco: Banco, raiz: str) -> dict[int, str]:
    """{arquivo_id: jogo} (sem os marcados como "não é jogo")."""
    biblioteca = Path(raiz)
    resultado: dict[int, str] = {}
    for linha in banco.consultar(
            "SELECT id, caminho FROM arquivos WHERE raiz = ? AND caminho LIKE ? AND categoria != 'copia_album'",
            (raiz, f"%\\{steam.PASTA_STEAM}\\%")):
        jogo = steam.jogo_da_pasta(Path(linha["caminho"]), biblioteca)
        if jogo:
            resultado[linha["id"]] = APELIDOS.get(jogo, jogo)
    for linha in banco.consultar("SELECT arquivo_id, jogo FROM jogo_arquivos"):
        if linha["jogo"]:
            resultado[linha["arquivo_id"]] = APELIDOS.get(linha["jogo"], linha["jogo"])
        else:
            resultado.pop(linha["arquivo_id"], None)
    return resultado


def sugestoes(banco: Banco, raiz: str) -> list[dict]:
    """[{jogo, fonte, ids, fotos, amostra}] do mais numeroso ao menor."""
    por_id = calcular(banco, raiz)
    decididos = {l["arquivo_id"] for l in banco.consultar("SELECT arquivo_id FROM jogo_arquivos")}
    livres = lambda ids: [i for i in ids if i not in por_id and i not in decididos]  # noqa: E731

    resultado = []
    # 1. Álbuns de jogo.
    categorias = {l["id"]: l["categoria"] for l in banco.consultar(
        "SELECT id, categoria FROM arquivos WHERE raiz = ? AND categoria != 'copia_album'", (raiz,))}
    por_album: dict[str, list[int]] = defaultdict(list)
    for linha in banco.consultar("SELECT arquivo_id, nome FROM albuns"):
        if linha["arquivo_id"] in categorias:
            por_album[linha["nome"]].append(linha["arquivo_id"])
    usados: set[int] = set()
    from clio.colecoes import COLECAO_JOGOS   # aqui: colecoes importa jogos
    for album, ids in por_album.items():
        if album == COLECAO_JOGOS:   # é a coleção de todos os jogos, não um jogo
            continue
        candidatos = livres(ids)
        if album_de_jogo([categorias[i] for i in ids]) and candidatos:
            resultado.append({"jogo": album, "fonte": "album", "ids": candidatos})
            usados.update(candidatos)

    # 2. Parecidos com prints que já têm jogo.
    linhas = banco.consultar(
        "SELECT id, embedding, categoria FROM arquivos WHERE raiz = ? AND embedding IS NOT NULL "
        "AND categoria != 'copia_album'", (raiz,))
    rotulados = [(l["id"], por_id[l["id"]]) for l in linhas if l["id"] in por_id]
    alvos = [l for l in linhas if l["categoria"] in CATEGORIAS_TELA and l["id"] not in por_id
             and l["id"] not in decididos and l["id"] not in usados]
    if rotulados and alvos:
        vetores = {l["id"]: np.frombuffer(l["embedding"], dtype=np.float32) for l in linhas}
        matriz = np.stack([vetores[i] for i, _ in rotulados])
        nomes = [j for _, j in rotulados]
        alvo_ids = [l["id"] for l in alvos]
        sim = np.stack([vetores[i] for i in alvo_ids]) @ matriz.T
        melhor = sim.argmax(axis=1)
        por_jogo: dict[str, list[int]] = defaultdict(list)
        for arquivo_id, k, valor in zip(alvo_ids, melhor, sim[np.arange(len(alvo_ids)), melhor]):
            if valor >= SIMILARIDADE_MINIMA:
                por_jogo[nomes[k]].append(arquivo_id)
        for jogo, ids in por_jogo.items():
            if len(ids) >= MIN_PARECIDOS:
                resultado.append({"jogo": jogo, "fonte": "parecidos", "ids": ids})

    for sugestao in resultado:
        sugestao["fotos"] = len(sugestao["ids"])
        sugestao["amostra"] = sugestao["ids"][:8]
    return sorted(resultado, key=lambda s: -s["fotos"])


def decidir(banco: Banco, ids: list[int], jogo: str | None) -> None:
    """Põe os arquivos no jogo (ou marca "não é jogo" com None)."""
    nome = (jogo or "").strip() or None
    with banco.lock:
        banco.conexao.executemany(
            "INSERT INTO jogo_arquivos (arquivo_id, jogo) VALUES (?, ?) "
            "ON CONFLICT(arquivo_id) DO UPDATE SET jogo = excluded.jogo",
            [(i, nome) for i in ids])
        banco.conexao.commit()


def contagem(banco: Banco, raiz: str) -> dict[str, int]:
    return dict(Counter(calcular(banco, raiz).values()))
