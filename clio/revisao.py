"""Revisão de duplicatas e quase iguais: um grupo por vez, ficar com o melhor.

- Duplicatas: arquivos idênticos (mesmo SHA-256). A sugestão é a cópia
  "oficial" (`Analise.resolver_copias`); as cópias que o Takeout põe nos
  álbuns nem aparecem aqui (viram etiqueta).
- Quase iguais: rajadas e fotos parecidas (`grupo_rajada`). A sugestão é a
  mais nítida.

Cada decisão fica em `revisoes` (manter / descartar) e vale na hora para a
classificação. "Aplicar" move as descartadas para `Clio/Descartadas`, num lote
que o Desfazer volta; nada é apagado.
"""

import json
import logging
import os
from collections import defaultdict
from pathlib import Path

from clio import biblioteca as estrutura, classificacao
from clio.analise import caminho_miniatura
from clio.banco import Banco, etiquetar_parecidas

log = logging.getLogger("clio.revisao")

TIPOS = ("duplicatas", "quase_iguais")
_CAMPOS = ("id, nome, caminho, tipo, tamanho, largura, altura, data_foto, nitidez, duracao, "
           "categoria, sha256, grupo_rajada")


def _rotulo_origem(caminho: str, raiz: Path) -> str:
    tipo, album = estrutura.origem(Path(caminho), raiz)
    if tipo == "album":
        return f"Álbum {album}"
    if tipo == "ano":
        return "Google Fotos"
    if tipo == "celular":
        return "Celular"
    if tipo == "steam":
        return "Steam"
    try:
        return str(Path(caminho).parent.relative_to(raiz)) or "Biblioteca"
    except ValueError:
        return str(Path(caminho).parent)


def _item(linha, raiz: Path) -> dict:
    item = {k: linha[k] for k in ("id", "nome", "tipo", "tamanho", "largura", "altura", "data_foto", "nitidez", "duracao")}
    item["origem"] = _rotulo_origem(linha["caminho"], raiz)
    item["miniatura"] = bool(linha["sha256"]) and caminho_miniatura(linha["sha256"]).exists()
    return item


def grupos(banco: Banco, raiz: Path, tipo: str) -> list[dict]:
    """Grupos a revisar, em ordem de data, com a sugestão e a decisão salva."""
    if tipo == "duplicatas":
        linhas = banco.consultar(
            f"SELECT {_CAMPOS}, grupo_copia FROM arquivos_copia WHERE raiz = ? AND categoria != 'copia_album' AND grupo_copia IN "
            "(SELECT grupo_copia FROM arquivos_copia WHERE raiz = ? AND categoria = 'duplicatas')", (str(raiz), str(raiz)))
        chave_de = lambda l: l["grupo_copia"]  # noqa: E731
        sugerida = lambda l: l["categoria"] != "duplicatas"  # noqa: E731
    elif tipo == "quase_iguais":
        linhas = banco.consultar(
            f"SELECT {_CAMPOS} FROM arquivos WHERE raiz = ? AND grupo_rajada IN "
            "(SELECT grupo_rajada FROM arquivos WHERE raiz = ? AND categoria = 'quase_iguais')", (str(raiz), str(raiz)))
        chave_de = lambda l: str(l["grupo_rajada"])  # noqa: E731
        sugerida = lambda l: l["categoria"] != "quase_iguais"  # noqa: E731
    else:
        raise ValueError("tipo inválido")
    decisoes = {r["chave"]: json.loads(r["manter"]) for r in banco.consultar(
        "SELECT chave, manter FROM revisoes WHERE tipo = ? AND aplicada = 0", (tipo,))}
    por_chave: dict[str, list] = defaultdict(list)
    for linha in linhas:
        por_chave[chave_de(linha)].append(linha)
    luz = {r["sha256"]: r["perdida"] for r in banco.consultar("SELECT sha256, perdida FROM exposicao")}
    resultado = []
    for chave, membros in por_chave.items():
        if len(membros) < 2:
            continue
        membros.sort(key=lambda l: (l["data_foto"] or 0, l["nome"]))
        sugeridas = [l["id"] for l in membros if sugerida(l)] or [max(membros, key=lambda l: l["nitidez"] or 0)["id"]]
        mal_expostas = classificacao.mal_expostas({l["id"]: luz[l["sha256"]] for l in membros if l["sha256"] in luz})
        itens = [_item(l, raiz) for l in membros]
        for item in itens:
            item["mal_exposta"] = item["id"] in mal_expostas
        resultado.append({
            "chave": chave,
            "itens": itens,
            "sugeridas": sugeridas,
            "manter": decisoes.get(chave),
        })
    resultado.sort(key=lambda g: g["itens"][0]["data_foto"] or 0)
    return resultado


def _ids_do_grupo(banco: Banco, raiz: Path, tipo: str, chave: str) -> list[int]:
    """Membros de um grupo só (consulta direta: decidir precisa ser instantâneo)."""
    if tipo == "duplicatas":
        sql = "SELECT id FROM arquivos_copia WHERE raiz = ? AND grupo_copia = ? AND categoria != 'copia_album'"
    elif tipo == "quase_iguais":
        sql = "SELECT id FROM arquivos WHERE raiz = ? AND grupo_rajada = ?"
        chave = int(chave) if str(chave).isdigit() else -1
    else:
        raise ValueError("tipo inválido")
    return [l["id"] for l in banco.consultar(sql, (str(raiz), chave))]


def decidir(banco: Banco, raiz: Path, tipo: str, chave: str, manter: list[int]) -> None:
    ids = _ids_do_grupo(banco, raiz, tipo, chave)
    if len(ids) < 2:
        raise ValueError("Grupo não encontrado")
    # Manter nenhuma é permitido: "Descartar todas" (pedido do usuário,
    # 2026-11-13: "no quase iguais, quero poder excluir todas").
    manter_set = set(manter) & set(ids)
    _gravar(banco, [_linha_decisao(tipo, chave, ids, manter_set)])
    if tipo == "quase_iguais":
        log.info("quase_iguais: grupo %s, mantidas %s, descartadas %s", chave, sorted(manter_set),
                 sorted(set(ids) - manter_set))


def _gravar(banco: Banco, linhas: list[tuple]) -> None:
    """Grava as decisões e, nas de quase iguais, a etiqueta "parecidas
    mantidas" na mesma hora (pedido do usuário, 2026-11-23: as mantidas não
    voltam a menos que chegue foto nova parecida). Gravar só na reclassificação
    falhava: o Excluir aplica antes e a decisão deixa de valer."""
    with banco.lock:
        banco.conexao.executemany(_SQL_DECISAO, linhas)
        for tipo, _, manter, descartar in linhas:
            if tipo == "quase_iguais":
                etiquetar_parecidas(banco.conexao, json.loads(manter), json.loads(descartar))
        banco.conexao.commit()


_SQL_DECISAO = (
    "INSERT INTO revisoes (tipo, chave, manter, descartar, aplicada) VALUES (?, ?, ?, ?, 0) "
    "ON CONFLICT(tipo, chave) DO UPDATE SET manter = excluded.manter, descartar = excluded.descartar, "
    "aplicada = 0, atualizado_em = datetime('now', 'localtime')")


def _linha_decisao(tipo: str, chave: str, ids: list[int], manter: set[int]) -> tuple:
    return (tipo, chave, json.dumps(sorted(manter)), json.dumps([i for i in ids if i not in manter]))


def manter_da_origem(grupo: dict, origem: str | None) -> set[int]:
    """Quem fica num grupo quando o usuário escolhe a origem a manter
    ("Steam", "Google Fotos", "Celular"...): a cópia dessa origem; grupo
    sem cópia dela (ou sem origem escolhida) fica com a sugestão."""
    if origem:
        da_origem = sorted(i["id"] for i in grupo["itens"] if i["origem"] == origem)
        if da_origem:
            return {da_origem[0]}
    return set(grupo["sugeridas"])


def aceitar_sugestoes(banco: Banco, raiz: Path, tipo: str, origem: str | None = None) -> int:
    """Decide todos os grupos ainda sem decisão pela sugestão (ou mantendo a
    cópia de `origem`), numa transação só (uma gravação por grupo levava
    mais de 10 s com ~200 grupos)."""
    pendentes = [g for g in grupos(banco, raiz, tipo) if g["manter"] is None]
    linhas = [_linha_decisao(tipo, g["chave"], [i["id"] for i in g["itens"]], manter_da_origem(g, origem))
              for g in pendentes]
    _gravar(banco, linhas)
    return len(pendentes)


def ids_para_descartar(banco: Banco) -> list[int]:
    ids: set[int] = set()
    for linha in banco.consultar("SELECT descartar FROM revisoes WHERE aplicada = 0"):
        ids.update(json.loads(linha["descartar"]))
    return sorted(ids)


def resumo(banco: Banco, raiz: Path) -> dict:
    """Andamento da revisão e o que "Aplicar" vai mover."""
    descartar = ids_para_descartar(banco)
    tamanho = prints = 0
    pasta_steam = str(raiz / estrutura.PASTA_STEAM) + os.sep
    for inicio in range(0, len(descartar), 500):
        parte = descartar[inicio:inicio + 500]
        for linha in banco.consultar(
                f"SELECT tamanho, caminho FROM arquivos WHERE id IN ({','.join('?' * len(parte))})", parte):
            tamanho += linha["tamanho"] or 0
            prints += linha["caminho"].startswith(pasta_steam)
    por_tipo = {}
    for tipo in TIPOS:
        lista = grupos(banco, raiz, tipo)
        por_tipo[tipo] = {"grupos": len(lista), "decididos": sum(1 for g in lista if g["manter"] is not None)}
    return {"descartar": len(descartar), "bytes": tamanho, "steam": prints, **por_tipo}
