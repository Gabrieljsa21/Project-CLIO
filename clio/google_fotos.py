"""Apagar no Google Fotos o que foi descartado na CLIO (pedido do usuário,
2026-11-14: "além da lista ela tem que conseguir apagar").

A API oficial do Google Fotos não apaga nada (e desde março de 2025 nem lê a
biblioteca). Quem apaga é a extensão do Chrome em `extensao/`, rodando no
photos.google.com com a sessão do usuário: ela usa a mesma API interna da
página (a do Google Photos Toolkit, MIT) e manda para a lixeira do Google,
onde a foto fica 60 dias. A CLIO decide o quê; a extensão só executa.

De onde vem a lista: cada foto do Takeout tem um `.json` com o link dela no
Google (`"url": "https://photos.google.com/photo/<media key>"`), e esse
`.json` acompanha a foto até `Clio/Descartadas/Google Fotos/...`. Então a
lista são as descartadas que vieram do Google, agrupadas pela cópia que
continua na biblioteca (mesmo SHA-256: "Steam", "Celular"...), ou "Sem outra
cópia" (quase iguais descartadas). Nada é apagado sem o usuário marcar e
confirmar na CLIO; a extensão ainda confere o nome de cada foto antes.

Situações (tabela `google_lixeira`): `liberada` (confirmada, esperando a
extensão), `na_lixeira` (a extensão confirmou) e `falha` (com o motivo).
"""

import hashlib
import json
import os
import re
from datetime import datetime
from pathlib import Path

from clio import biblioteca as estrutura
from clio.banco import Banco
from clio.config import EXTENSOES_FOTO, EXTENSOES_VIDEO, NOME_PASTA_SAIDA

SEM_COPIA = "Sem outra cópia"
_MEDIA_KEY = re.compile(r"photos\.google\.com/(?:u/\d+/)?photo/([A-Za-z0-9_-]{20,})")
FILA_MAXIMA = 2000          # por ida ao Google Fotos


def pasta_descartadas_google(raiz: Path) -> Path:
    return raiz / NOME_PASTA_SAIDA / "Descartadas" / estrutura.PASTA_GOOGLE


def media_key(url: str | None) -> str | None:
    achado = _MEDIA_KEY.search(url or "")
    return achado.group(1) if achado else None


def _do_json(foto: Path, jsons: list[str]) -> dict | None:
    """Título e media key do `.json` do Takeout ao lado da foto. `jsons`: os
    nomes .json da mesma pasta (listada uma vez só; listar de novo a cada
    foto levava ~1 min com 400 fotos no HD externo). Mesmo casamento de
    `organizar.jsons_do_takeout` (nome inteiro ou cortado em 46)."""
    prefixo = foto.name.lower()[:46]
    for nome in jsons:
        if not nome.lower().startswith(prefixo):
            continue
        candidato = foto.parent / nome
        try:
            dados = json.loads(candidato.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        chave = media_key(dados.get("url")) if isinstance(dados, dict) else None
        if chave:
            return {"media_key": chave, "titulo": str(dados.get("title") or foto.name)}
    return None


def _sha(banco: Banco, arquivo: Path) -> str:
    """SHA-256 com cache por caminho + tamanho + data (as descartadas não
    estão na tabela `arquivos`)."""
    info = arquivo.stat()
    linha = banco.consultar("SELECT sha256 FROM google_hash WHERE caminho = ? AND tamanho = ? AND mtime = ?",
                            (str(arquivo), info.st_size, info.st_mtime))
    if linha:
        return linha[0]["sha256"]
    resumo = hashlib.sha256()
    with arquivo.open("rb") as entrada:
        for bloco in iter(lambda: entrada.read(1 << 20), b""):
            resumo.update(bloco)
    sha = resumo.hexdigest()
    banco.executar("INSERT OR REPLACE INTO google_hash (caminho, tamanho, mtime, sha256) VALUES (?, ?, ?, ?)",
                   (str(arquivo), info.st_size, info.st_mtime, sha))
    return sha


def _onde_fica(banco: Banco, raiz: Path, sha: str) -> str:
    """Rótulo da cópia que continua na biblioteca, ou SEM_COPIA."""
    for linha in banco.consultar("SELECT caminho FROM arquivos WHERE sha256 = ? AND raiz = ?", (sha, str(raiz))):
        tipo, album = estrutura.origem(Path(linha["caminho"]), raiz)
        if tipo == "album":
            continue   # cópia de álbum do Google é o mesmo item que vai para a lixeira
        return {"ano": "Google Fotos", "celular": "Celular", "steam": "Steam"}.get(tipo, "Biblioteca")
    return SEM_COPIA


# Lista sem a situação, reaproveitada enquanto as pastas de descartadas não
# mudam (ler ~400 .json e SHAs no HD externo leva segundos a cada abertura).
_cache: dict = {"assinatura": None, "itens": []}


def _base(banco: Banco, raiz: Path) -> list[dict]:
    pasta = pasta_descartadas_google(raiz)
    pastas = sorted(os.walk(pasta))
    assinatura = (str(raiz), tuple((atual, len(nomes), os.stat(atual).st_mtime_ns) for atual, _, nomes in pastas))
    if _cache["assinatura"] == assinatura:
        return _cache["itens"]
    itens, vistos = [], set()
    extensoes = EXTENSOES_FOTO | EXTENSOES_VIDEO
    for atual, _, nomes in pastas:
        jsons = [n for n in nomes if n.lower().endswith(".json")]
        for nome in sorted(nomes):
            arquivo = Path(atual) / nome
            if arquivo.suffix.lower() not in extensoes:
                continue
            dados = _do_json(arquivo, jsons)
            if not dados or dados["media_key"] in vistos:
                continue
            vistos.add(dados["media_key"])
            itens.append({
                "media_key": dados["media_key"],
                "titulo": dados["titulo"],
                "caminho": str(arquivo),
                "pasta": arquivo.parent.name,
                "fica": _onde_fica(banco, raiz, _sha(banco, arquivo)),
            })
    _cache.update(assinatura=assinatura, itens=itens)
    return itens


def listar(banco: Banco, raiz: Path) -> dict:
    """Descartadas que vieram do Google, com a situação de cada uma."""
    situacoes = {l["media_key"]: dict(l) for l in banco.consultar("SELECT * FROM google_lixeira")}
    itens = []
    for base in _base(banco, raiz):
        estado = situacoes.get(base["media_key"], {})
        itens.append({**base, "situacao": estado.get("situacao") or "pendente", "motivo": estado.get("motivo")})
    contagem: dict[str, int] = {}
    for item in itens:
        contagem[item["situacao"]] = contagem.get(item["situacao"], 0) + 1
    return {"itens": itens, "contagem": contagem}


def liberar(banco: Banco, raiz: Path, chaves: list[str]) -> int:
    """Marca as escolhidas na CLIO para a extensão apagar (só as que estão
    mesmo na lista de descartadas do Google)."""
    validas = {i["media_key"] for i in listar(banco, raiz)["itens"] if i["situacao"] != "na_lixeira"}
    escolhidas = [c for c in dict.fromkeys(chaves) if c in validas][:FILA_MAXIMA]
    agora = datetime.now().isoformat(timespec="seconds")
    with banco.lock:
        banco.conexao.executemany(
            "INSERT INTO google_lixeira (media_key, situacao, motivo, atualizado_em) VALUES (?, 'liberada', NULL, ?) "
            "ON CONFLICT(media_key) DO UPDATE SET situacao = 'liberada', motivo = NULL, atualizado_em = excluded.atualizado_em",
            [(c, agora) for c in escolhidas])
        banco.conexao.commit()
    return len(escolhidas)


def cancelar(banco: Banco) -> int:
    """Tira da fila o que ainda não foi apagado."""
    return banco.executar("DELETE FROM google_lixeira WHERE situacao = 'liberada'").rowcount


def fila(banco: Banco, raiz: Path | None) -> list[dict]:
    """O que a extensão deve apagar: media key + nome esperado (a extensão
    confere o nome no Google antes de mandar para a lixeira)."""
    liberadas = {l["media_key"] for l in banco.consultar("SELECT media_key FROM google_lixeira WHERE situacao = 'liberada'")}
    if not liberadas or raiz is None:
        return []
    return [{"media_key": i["media_key"], "titulo": i["titulo"]}
            for i in listar(banco, raiz)["itens"] if i["media_key"] in liberadas]


def registrar(banco: Banco, resultados: list[dict]) -> int:
    """Resultado da extensão: [{"media_key", "ok": bool, "motivo"}]."""
    agora = datetime.now().isoformat(timespec="seconds")
    linhas = [("na_lixeira" if r.get("ok") else "falha", None if r.get("ok") else str(r.get("motivo") or "falhou"),
               agora, str(r["media_key"])) for r in resultados if r.get("media_key")]
    with banco.lock:
        banco.conexao.executemany(
            "UPDATE google_lixeira SET situacao = ?, motivo = ?, atualizado_em = ? WHERE media_key = ?", linhas)
        banco.conexao.commit()
    return len(linhas)
