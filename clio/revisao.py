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
from clio.config import NOME_PASTA_SAIDA
from clio.google_fotos import sha_com_cache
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


def _shas(banco: Banco, ids: set[int]) -> dict[int, str]:
    lista = sorted(ids)
    resultado = {}
    for inicio in range(0, len(lista), 500):
        parte = lista[inicio:inicio + 500]
        for linha in banco.consultar(f"SELECT id, sha256 FROM arquivos WHERE sha256 IS NOT NULL AND id IN "
                                     f"({','.join('?' * len(parte))})", parte):
            resultado[linha["id"]] = linha["sha256"]
    return resultado


def _shas_mantidos(banco: Banco) -> set[str]:
    """SHAs que o usuário manteve em alguma revisão (nunca saem sozinhos)."""
    ids: set[int] = set()
    for linha in banco.consultar("SELECT manter FROM revisoes"):
        ids.update(json.loads(linha["manter"]))
    return set(_shas(banco, ids).values())


def sobras(banco: Banco, raiz: Path) -> list[int]:
    """Cópias de fotos que o usuário já excluiu na revisão e que continuam na
    biblioteca: o Takeout grava a mesma foto em cada álbum, e até a 0.32.0 o
    Excluir movia só a oficial. A cópia de álbum seguinte virava a oficial e
    voltava a Quase iguais a cada Excluir (relato do usuário, 2026-11-27: "os
    14 itens de Quase iguais que acabei de revisar continuam reaparecendo").
    Casadas pelo SHA do arquivo em `Clio/Descartadas` (só os com o mesmo nome
    de algum arquivo da biblioteca, para não ler a pasta inteira)."""
    por_nome: dict[str, list] = defaultdict(list)
    for linha in banco.consultar("SELECT id, nome, sha256 FROM arquivos WHERE raiz = ? AND sha256 IS NOT NULL",
                                 (str(raiz),)):
        por_nome[linha["nome"].lower()].append(linha)
    descartadas = raiz / NOME_PASTA_SAIDA / "Descartadas"
    lixeira = descartadas / "Lixeira do Google"   # separada, não excluída pelo usuário
    excluidos: set[str] = set()
    na_lixeira = os.path.normcase(str(lixeira)) + os.sep
    for linha in banco.consultar("SELECT destino FROM operacoes WHERE desfeita = 0 AND destino LIKE ?",
                                 (str(descartadas) + os.sep + "%",)):
        destino = Path(linha["destino"])
        if destino.name.lower() not in por_nome or os.path.normcase(linha["destino"]).startswith(na_lixeira):
            continue
        try:   # sem exists() antes: o stat do cache já diz se o arquivo sumiu (um acesso ao HD em vez de dois)
            excluidos.add(sha_com_cache(banco, destino))
        except OSError:   # sumiu ou não abre (o exists() antigo também pulava)
            continue
    excluidos -= _shas_mantidos(banco)
    return sorted(l["id"] for lista in por_nome.values() for l in lista if l["sha256"] in excluidos)


def com_copias(banco: Banco, raiz: Path, ids: list[int]) -> list[int]:
    """Os arquivos e as outras cópias da mesma foto (mesmo SHA, nas pastas de
    álbum do Takeout): excluir uma foto é excluir todas as pastas dela."""
    resultado = set(ids)
    for sha in set(_shas(banco, set(ids)).values()):
        resultado.update(l["id"] for l in banco.consultar("SELECT id FROM arquivos WHERE raiz = ? AND sha256 = ?",
                                                          (str(raiz), sha)))
    return sorted(resultado)


def ids_para_descartar(banco: Banco, raiz: Path) -> list[int]:
    """O que o Excluir move: as descartadas das decisões; nas de quase iguais,
    também as outras cópias da mesma foto (mesmo SHA, em outro álbum), porque
    o usuário excluiu a foto, não uma das pastas dela; e as `sobras`."""
    ids: set[int] = set()
    quase: set[int] = set()
    for linha in banco.consultar("SELECT tipo, descartar FROM revisoes WHERE aplicada = 0"):
        descartar = json.loads(linha["descartar"])
        ids.update(descartar)
        if linha["tipo"] == "quase_iguais":
            quase.update(descartar)
    shas = set(_shas(banco, quase).values()) - _shas_mantidos(banco)
    for sha in shas:
        ids.update(l["id"] for l in banco.consultar("SELECT id FROM arquivos WHERE raiz = ? AND sha256 = ?",
                                                    (str(raiz), sha)))
    ids.update(sobras(banco, raiz))
    return sorted(ids)


def resumo(banco: Banco, raiz: Path) -> dict:
    """Andamento da revisão e o que "Aplicar" vai mover."""
    descartar = ids_para_descartar(banco, raiz)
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
    return {"descartar": len(descartar), "bytes": tamanho, "steam": prints, "sobras": len(sobras(banco, raiz)), **por_tipo}
