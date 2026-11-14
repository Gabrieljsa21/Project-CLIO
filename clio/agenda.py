"""Agenda pessoal (exportada pela GAIA em `data/agenda.json`): nomes e datas
para o que a CLIO acha nas fotos (pedido do usuário, 2026-11-13: "vc n
consegue ver minha agenda p ter noção dos eventos?").

- "Aniversário X" diz a data de nascimento de X; "Meu Aniversário" e
  "Parabéns!" são do dono. O nome da agenda é casado com as pessoas marcadas no
  Google Fotos sem acento nem maiúsculas ("Leo" = "leo", "Fer" = "Fernanda").
- Os outros eventos ("Casamento Leo", "RDPA 5.0") com fotos naquelas datas
  viram sugestão de coleção; "RDPA 5.0" cai na coleção RDPA que já existe.

A CLIO não tem login no Google: só lê o arquivo que a GAIA escreve (título e
datas, sem descrição nem convidados).
"""

import datetime
import json
import re
import unicodedata

from clio.config import PASTA_DADOS

ARQUIVO = PASTA_DADOS / "agenda.json"
_ANIVERSARIO = re.compile(r"^\s*anivers[aá]rio\s+(?:d[aoe]s?\s+)?(.+?)\s*$", re.IGNORECASE)
_MEU = re.compile(r"^\s*(meu\s+anivers[aá]rio|parab[eé]ns!*)\s*$", re.IGNORECASE)
_VERSAO_ANO = re.compile(r"[\s_\-]*((\d+(\.\d+)?)|((19|20)\d{2}))\s*$")


def normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFD", texto or "")
    sem_acento = "".join(c for c in sem_acento if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9 ]", "", sem_acento.lower()).strip()


def carregar(arquivo=None) -> list[dict]:
    """[{titulo, inicio: date, fim: date}], vazio se a GAIA ainda não exportou."""
    try:
        dados = json.loads((arquivo or ARQUIVO).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    eventos = []
    for e in dados.get("eventos", []):
        try:
            inicio = datetime.date.fromisoformat(e["inicio"])
            fim = datetime.date.fromisoformat(e.get("fim") or e["inicio"])
        except (KeyError, ValueError):
            continue
        eventos.append({"titulo": str(e.get("titulo") or "").strip(), "inicio": inicio, "fim": max(fim, inicio)})
    return eventos


_PARENTESCO = {"tio", "tia", "vo", "avo", "primo", "prima", "madrinha", "padrinho", "dona", "seu", "dr", "dra"}


def casar_nome(nome_agenda: str, pessoas: list[str]) -> str | None:
    """Pessoa marcada que corresponde ao nome da agenda (ou None). Primeiro
    nome igual só vale se não for parentesco: "Tio Zeca" não é "Tio Beto"."""
    alvo = normalizar(nome_agenda)
    if not alvo:
        return None
    normais = {p: normalizar(p) for p in pessoas}
    primeiro = alvo.split(" ")[0]
    for regra in (lambda n: n == alvo,
                  lambda n: primeiro not in _PARENTESCO and n.split(" ")[0] == primeiro,
                  lambda n: (n.startswith(alvo) or alvo.startswith(n)) and len(min(n, alvo, key=len)) >= 3
                  and primeiro not in _PARENTESCO):
        achados = [p for p, n in normais.items() if n and regra(n)]
        if len(achados) == 1:
            return achados[0]
    return None


def aniversarios(eventos: list[dict], pessoas: list[str], dono: str | None) -> dict[str, tuple[int, int]]:
    """{pessoa: (mês, dia)}. Pessoa = a marcada no Google Fotos quando o nome
    casa, senão o nome como está na agenda."""
    datas: dict[str, tuple[int, int]] = {}
    for evento in eventos:
        if _MEU.match(evento["titulo"]):
            if dono:
                datas[dono] = (evento["inicio"].month, evento["inicio"].day)
            continue
        achado = _ANIVERSARIO.match(evento["titulo"])
        if achado:
            nome = achado.group(1).strip()
            datas[casar_nome(nome, pessoas) or nome] = (evento["inicio"].month, evento["inicio"].day)
    return datas


def eh_aniversario(titulo: str) -> bool:
    return bool(_ANIVERSARIO.match(titulo) or _MEU.match(titulo))


def nome_da_colecao(titulo: str) -> str:
    """"RDPA 5.0" -> "RDPA"; "❤Casamento Pedro" -> "Casamento Pedro"."""
    limpo = "".join(c for c in titulo if c.isalnum() or c in " -&'.").strip()
    return _VERSAO_ANO.sub("", limpo).strip(" -.") or limpo


def dias(evento: dict) -> list[datetime.date]:
    total = (evento["fim"] - evento["inicio"]).days
    return [evento["inicio"] + datetime.timedelta(days=n) for n in range(min(total, 30) + 1)]
