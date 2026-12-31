"""Mídias de um evento para a GAIA mandar ao celular (pedido do usuário,
2026-12-31: "seria interessante eu pedir as midias de algum evento e ela me
mandar [...] algo como uma pasta com tudo").

Roda num processo à parte (`python -m clio.consulta '{"evento": "RDPA 2025"}'`)
e responde em JSON na saída padrão, com a janela da CLIO aberta ou fechada. Só
lê: o banco abre em modo leitura, sem IA e sem servidor.

O evento sai, nesta ordem, das coleções (como o usuário as vê: renomeadas e sem
as ocultas) e da agenda que a GAIA exporta. Sem evento, só com o período, valem
as fotos daqueles dias. A resposta é uma destas:

- `{"nome", "origem": "colecao" | "agenda" | "dias", "dias", "itens"}`;
- `{"candidatos": [{"nome", "inicio", "fim"}]}`: mais de um serve, a GAIA pergunta;
- `{"nada": true}` ou `{"erro"}`.
"""

import datetime
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

from clio import agenda, colecoes, preferencias
from clio.analise import caminho_miniatura
from clio.banco import Banco
from clio.config import CAMINHO_BANCO

MAX_CANDIDATOS = 6
MAX_DIAS_PERIODO = 31        # só pelos dias (sem nome de evento) o pedido fica nisso
AGENDA_RECENTE_DIAS = 60     # evento sem foto na CLIO ainda serve: as do WhatsApp podem existir
_VAZIAS = {"a", "as", "o", "os", "de", "da", "das", "do", "dos", "e", "em", "no", "na", "com",
           "foto", "fotos", "video", "videos", "midia", "midias", "evento", "dia"}
# Pelos dias entram só as fotos e os vídeos da vida: nem telas, nem artes, nem o
# que o usuário separou numa categoria própria.
_FORA_DOS_DIAS = {"prints", "artes", "documentos", "outros"}
_DO_USUARIO = "u_"           # começo do id das categorias criadas pelo usuário


def _palavras(texto: str) -> set[str]:
    return {p for p in agenda.normalizar(re.sub(r"[-_/.]", " ", texto or "")).split() if p not in _VAZIAS}


def combinam(pedido: str, nomes: list[str]) -> list[str]:
    """Os nomes que servem para o pedido: o igual, sozinho; senão, os que têm todas as
    palavras do pedido ou cabem inteiros nele ("casamento da Alice com o Beto")."""
    alvo = _palavras(pedido)
    if not alvo:
        return []
    iguais = [n for n in nomes if _palavras(n) == alvo]
    if iguais:
        return iguais
    return [n for n in nomes if (p := _palavras(n)) and (alvo <= p or p <= alvo)]


def periodo(evento: str, inicio: str | None, fim: str | None) -> tuple[str, datetime.date | None, datetime.date | None]:
    """(evento sem o ano, início, fim). O ano no fim do nome ("RDPA 2025") vira o período."""
    de = datetime.date.fromisoformat(inicio) if inicio else None
    ate = datetime.date.fromisoformat(fim) if fim else de
    if de is None and ate is not None:
        de = ate
    ano = re.search(r"\b((?:19|20)\d{2})\s*$", evento)
    if ano:
        evento = evento[:ano.start()].strip(" -/") or evento
        if de is None:
            de, ate = datetime.date(int(ano.group(1)), 1, 1), datetime.date(int(ano.group(1)), 12, 31)
    if de and ate < de:
        de, ate = ate, de
    return evento, de, ate


def _dia(linha) -> datetime.date | None:
    return datetime.date.fromtimestamp(linha["data_foto"]) if linha["data_foto"] else None


def _no_periodo(linhas, de, ate) -> list:
    return [l for l in linhas if de is None or ((d := _dia(l)) and de <= d <= ate)]


def _item(linha, iguais) -> dict:
    miniatura = caminho_miniatura(linha["sha256"]) if linha["sha256"] else None
    return {"caminho": linha["caminho"], "tamanho": linha["tamanho"], "sha256": linha["sha256"], "tipo": linha["tipo"],
            "data": linha["data_foto"], "duracao": linha["duracao"],
            "miniatura": str(miniatura) if miniatura and miniatura.exists() else None,
            "iguais": sorted({(i["tamanho"], i["sha256"]) for i in iguais if i["sha256"]})}


def montar(linhas) -> list[dict]:
    """Um item por foto, em ordem de data: das cópias (mesmos bytes, ou a mesma foto
    recomprimida) fica a de maior resolução. `iguais` leva todas, para a GAIA achar a
    mesma mídia no WhatsApp."""
    grupos = defaultdict(list)
    for linha in linhas:
        if linha["tipo"] in ("foto", "video"):
            grupos[linha["grupo_copia"] or f"id{linha['id']}"].append(linha)
    itens = [_item(max(copias, key=lambda l: ((l["largura"] or 0) * (l["altura"] or 0), l["tamanho"], -l["id"])), copias)
             for copias in grupos.values()]
    return sorted(itens, key=lambda i: (i["data"] is None, i["data"] or 0, i["caminho"]))


def _resposta(nome: str, origem: str, linhas, dias=None) -> dict:
    dias = dias or sorted({d.isoformat() for l in linhas if (d := _dia(l))})
    return {"nome": nome, "origem": origem, "dias": dias, "itens": montar(linhas)}


def _candidatos(lista: list[tuple[str, datetime.date | None, datetime.date | None]]) -> dict:
    lista = sorted(lista, key=lambda c: c[1] or datetime.date.min, reverse=True)
    return {"candidatos": [{"nome": n, "inicio": i and i.isoformat(), "fim": f and f.isoformat()}
                           for n, i, f in lista[:MAX_CANDIDATOS]]}


def buscar(banco: Banco, raiz: str, evento: str, inicio: str | None = None, fim: str | None = None,
           eventos_agenda: list[dict] | None = None, hoje: datetime.date | None = None) -> dict:
    hoje = hoje or datetime.date.today()
    evento, de, ate = periodo((evento or "").strip(), inicio, fim)
    linhas = {l["id"]: l for l in banco.consultar(
        "SELECT id, caminho, tamanho, tipo, sha256, grupo_copia, largura, altura, data_foto, duracao, categoria "
        "FROM arquivos_copia WHERE raiz = ? AND categoria != 'copia_album'", (raiz,))}

    def dos_dias(primeiro, ultimo):
        return [l for l in _no_periodo(linhas.values(), primeiro, ultimo)
                if l["categoria"] not in _FORA_DOS_DIAS and not (l["categoria"] or "").startswith(_DO_USUARIO)]

    if not _palavras(evento):
        if de is None:
            return {"nada": True}
        ate = min(ate, de + datetime.timedelta(days=MAX_DIAS_PERIODO - 1))
        dias = [(de + datetime.timedelta(days=n)).isoformat() for n in range((ate - de).days + 1)]
        return _resposta("", "dias", dos_dias(de, ate), dias)

    por_arquivo, info = colecoes.calcular(banco, raiz)
    achadas = []
    for nome in combinam(evento, list(info)):
        membros = _no_periodo([linhas[i] for i, nomes in por_arquivo.items() if nome in nomes and i in linhas], de, ate)
        if membros:
            achadas.append((nome, membros))
    if len(achadas) == 1:
        return _resposta(achadas[0][0], "colecao", achadas[0][1])
    if achadas:
        limites = [(nome, [d for l in membros if (d := _dia(l))]) for nome, membros in achadas]
        return _candidatos([(nome, min(d, default=None), max(d, default=None)) for nome, d in limites])

    compromissos = {}
    for e in agenda.carregar() if eventos_agenda is None else eventos_agenda:
        if e["inicio"] <= hoje and (de is None or (e["inicio"] <= ate and e["fim"] >= de)):
            compromissos.setdefault((e["titulo"], e["inicio"], e["fim"]), e)
    servem = set(combinam(evento, [e["titulo"] for e in compromissos.values()]))
    opcoes = []
    for e in compromissos.values():
        if e["titulo"] in servem:
            fotos = dos_dias(e["inicio"], e["fim"])
            if fotos or de or (hoje - e["fim"]).days <= AGENDA_RECENTE_DIAS:
                opcoes.append((e, fotos))
    if len(opcoes) == 1:
        e, fotos = opcoes[0]
        return _resposta(e["titulo"], "agenda", fotos, [d.isoformat() for d in agenda.dias(e)])
    if opcoes:
        return _candidatos([(e["titulo"], e["inicio"], e["fim"]) for e, _ in opcoes])
    return {"nada": True}


def main() -> None:
    try:
        pedido = json.loads(sys.argv[1]) if len(sys.argv) > 1 else {}
        biblioteca = preferencias.carregar()["biblioteca"]
        if not biblioteca or not CAMINHO_BANCO.is_file():
            resposta = {"erro": "sem_biblioteca"}
        else:
            resposta = buscar(Banco.so_leitura(CAMINHO_BANCO), str(Path(biblioteca).resolve()),
                              str(pedido.get("evento") or ""), pedido.get("inicio"), pedido.get("fim"))
    except Exception as erro:   # quem chama lê o JSON; o texto do erro pode ter nome ou caminho
        resposta = {"erro": type(erro).__name__}
    sys.stdout.buffer.write(json.dumps(resposta, ensure_ascii=False).encode("utf-8"))


if __name__ == "__main__":
    main()
