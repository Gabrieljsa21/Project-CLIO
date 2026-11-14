"""Aniversários: Ano → Aniversariante (pedido do usuário, 2026-11-13: "queria
de aniversarios, q qnd entrasse escolhia o ano, e depois aniversariante").

1. **Detectar**: o CLIP compara cada foto com "bolo com velas / parabéns" contra
   outras cenas parecidas (festa, refeição, sobremesa, grupo). Um dia com 2 ou
   mais fotos de bolo (ou 1 e pelo menos 5 fotos no dia) é um aniversário; dias
   seguidos viram um evento só (festa que passa da meia-noite).
2. **Sugerir o aniversariante** pelas pessoas marcadas: quem aparece nas fotos
   do bolo, com peso grande para quem também aparece em festa na MESMA ÉPOCA em
   outro ano (aniversário se repete). O dono da biblioteca aparece em quase
   todas as festas: só é sugerido quando a data dele se repete.
3. **Aprender**: confirmado "Aniversário de Carla em 7/mai", os dias de outros
   anos perto de 7/mai em que a Carla aparece também viram sugestão, mesmo sem
   foto de bolo.
4. **Agenda** (`agenda.py`, exportada pela GAIA): "Aniversário X" na agenda dá
   a data de X; festa a até 3 dias dessa data sugere X, e dias com X em 2+ fotos
   perto da data viram aniversário "pela agenda", mesmo sem bolo.

As decisões ficam na tabela `aniversarios` (chave = primeiro dia do evento).
"""

import datetime
import json
from collections import Counter, defaultdict

import numpy as np

from clio import agenda as agenda_mod
from clio.banco import Banco

PROMPTS_ANIVERSARIO = ["a birthday cake with lit candles", "people singing happy birthday around a cake",
                       "blowing out birthday candles", "a birthday party with balloons and a cake"]
PROMPTS_CONTRASTE = ["a party", "a meal at a restaurant", "a group photo of friends", "a selfie",
                     "a landscape", "a screenshot", "a dessert on a plate", "a wedding"]
LIMIAR_BOLO = 0.5
JANELA_DIAS = 10            # "mesma época" em outro ano: ± 10 dias da data
MIN_FOTOS_PELA_DATA = 3     # aniversário aprendido: a pessoa em 3+ fotos do dia
JANELA_AGENDA = 3           # festa a até 3 dias da data da agenda é dessa pessoa
MIN_FOTOS_PELA_AGENDA = 3

_vetores: np.ndarray | None = None


def notas(clip, embeddings: np.ndarray) -> np.ndarray:
    """Probabilidade de cada foto ser de aniversário (softmax contra o contraste)."""
    global _vetores
    if _vetores is None:
        _vetores = np.stack([clip.vetor_texto(PROMPTS_ANIVERSARIO)] + [clip.vetor_texto([p]) for p in PROMPTS_CONTRASTE])
    logits = 100.0 * embeddings @ _vetores.T
    logits -= logits.max(axis=1, keepdims=True)
    exp = np.exp(logits)
    return exp[:, 0] / exp.sum(axis=1)


def _data(data_foto: float) -> datetime.date:
    return datetime.date.fromtimestamp(data_foto)


def _perto_da_data(dia: datetime.date, referencia: datetime.date) -> bool:
    """Mesma época do ano (ignora o ano), com a virada de ano tratada."""
    for ano in (dia.year - 1, dia.year, dia.year + 1):
        try:
            alvo = referencia.replace(year=ano)
        except ValueError:   # 29/fev
            alvo = referencia.replace(year=ano, day=28)
        if abs((dia - alvo).days) <= JANELA_DIAS:
            return True
    return False


def _agrupar_dias(dias: list[datetime.date]) -> list[list[datetime.date]]:
    eventos: list[list[datetime.date]] = []
    for dia in sorted(dias):
        if eventos and (dia - eventos[-1][-1]).days <= 1:
            eventos[-1].append(dia)
        else:
            eventos.append([dia])
    return eventos


def dono(banco: Banco, raiz: str) -> str | None:
    """Quem é o dono da biblioteca: o mais marcado no álbum "Eu" (se existir),
    senão o mais marcado de todos."""
    for sql in ("SELECT p.nome, COUNT(*) n FROM pessoas p JOIN albuns a ON a.arquivo_id = p.arquivo_id "
                "JOIN arquivos f ON f.id = p.arquivo_id WHERE f.raiz = ? AND lower(a.nome) IN ('eu', 'me') "
                "GROUP BY p.nome ORDER BY n DESC LIMIT 1",
                "SELECT p.nome, COUNT(*) n FROM pessoas p JOIN arquivos f ON f.id = p.arquivo_id "
                "WHERE f.raiz = ? GROUP BY p.nome ORDER BY n DESC LIMIT 1"):
        linha = banco.consultar(sql, (raiz,))
        if linha:
            return linha[0]["nome"]
    return None


def _perto_da_agenda(dia: datetime.date, mes_dia: tuple[int, int], janela: int = JANELA_AGENDA) -> bool:
    """`dia` a até `janela` dias do aniversário (mês, dia) em algum ano vizinho."""
    mes, dia_mes = mes_dia
    for ano in (dia.year - 1, dia.year, dia.year + 1):
        try:
            data = datetime.date(ano, mes, dia_mes)
        except ValueError:   # 29/fev em ano comum
            data = datetime.date(ano, mes, 28)
        if abs((dia - data).days) <= janela:
            return True
    return False


def _distancia_agenda(dias: list[datetime.date], mes_dia: tuple[int, int] | None) -> int | None:
    """Menor distância (em dias) entre o evento e o aniversário da agenda, se
    estiver dentro da janela; None se longe ou sem data."""
    if not mes_dia:
        return None
    melhor = None
    for dia in dias:
        for ano in (dia.year - 1, dia.year, dia.year + 1):
            try:
                data = datetime.date(ano, *mes_dia)
            except ValueError:
                data = datetime.date(ano, mes_dia[0], 28)
            distancia = abs((dia - data).days)
            if distancia <= JANELA_AGENDA and (melhor is None or distancia < melhor):
                melhor = distancia
    return melhor


def eventos(banco: Banco, raiz: str, clip, eventos_agenda: list[dict] | None = None) -> list[dict]:
    """Aniversários detectados, aprendidos, da agenda e confirmados, do mais
    novo ao mais antigo. `eventos_agenda` (testes) substitui `agenda.json`."""
    linhas = banco.consultar(
        "SELECT id, data_foto, embedding, sha256 FROM arquivos WHERE raiz = ? AND data_foto IS NOT NULL "
        "AND categoria != 'copia_album'", (raiz,))
    pessoas_sha: dict[str, set[str]] = defaultdict(set)
    for p in banco.consultar(
            "SELECT f.sha256, p.nome FROM pessoas p JOIN arquivos f ON f.id = p.arquivo_id WHERE f.raiz = ?", (raiz,)):
        pessoas_sha[p["sha256"]].add(p["nome"])
    com_embedding = [l for l in linhas if l["embedding"] is not None]
    bolo: set[int] = set()
    if com_embedding and clip is not None:
        emb = np.stack([np.frombuffer(l["embedding"], dtype=np.float32) for l in com_embedding])
        bolo = {l["id"] for l, p in zip(com_embedding, notas(clip, emb)) if p >= LIMIAR_BOLO}

    por_dia: dict[datetime.date, dict] = defaultdict(lambda: {"ids": [], "bolo": [], "pessoas": Counter(),
                                                               "pessoas_bolo": Counter()})
    for linha in linhas:
        dia = por_dia[_data(linha["data_foto"])]
        nomes = pessoas_sha.get(linha["sha256"], set())
        dia["ids"].append(linha["id"])
        dia["pessoas"].update(nomes)
        if linha["id"] in bolo:
            dia["bolo"].append(linha["id"])
            dia["pessoas_bolo"].update(nomes)

    decisoes = {l["chave"]: dict(l) for l in banco.consultar("SELECT * FROM aniversarios")}
    confirmados = [(datetime.date.fromisoformat(d["chave"]), d["pessoa"]) for d in decisoes.values()
                   if d["status"] == "confirmado" and d["pessoa"]]

    # Dias com bolo, agrupados antes da regra: a festa que passa da meia-noite
    # tem foto de bolo nos dois dias.
    grupos = {}
    for grupo in _agrupar_dias([d for d, v in por_dia.items() if v["bolo"]]):
        fotos_bolo = sum(len(por_dia[d]["bolo"]) for d in grupo)
        fotos = sum(len(por_dia[d]["ids"]) for d in grupo)
        if fotos_bolo >= 2 or fotos >= 5:
            grupos[grupo[0]] = (grupo, "bolo")
    # Aprendidos: perto da data de um aniversário confirmado, com a pessoa no dia.
    for referencia, pessoa in confirmados:
        dias = [d for d, v in por_dia.items() if v["pessoas"][pessoa] >= MIN_FOTOS_PELA_DATA
                and d.year != referencia.year and _perto_da_data(d, referencia)]
        for grupo in _agrupar_dias(dias):
            if not any(set(grupo) & set(g) for g, _ in grupos.values()):
                grupos[grupo[0]] = (grupo, "data")
    # Confirmados manualmente que não foram detectados continuam aparecendo.
    for chave, decisao in decisoes.items():
        inicio = datetime.date.fromisoformat(chave)
        if inicio not in grupos and decisao["status"] == "confirmado":
            grupos[inicio] = ([datetime.date.fromisoformat(d) for d in json.loads(decisao["dias"])], "manual")

    eu = dono(banco, raiz)
    pessoas_marcadas = sorted({n for nomes in pessoas_sha.values() for n in nomes})
    nascimentos = agenda_mod.aniversarios(
        agenda_mod.carregar() if eventos_agenda is None else eventos_agenda, pessoas_marcadas, eu)
    # Agenda: perto da data de alguém, com a pessoa nas fotos, é o aniversário dela.
    for pessoa, mes_dia in nascimentos.items():
        dias = [d for d, v in por_dia.items()
                if v["pessoas"][pessoa] >= MIN_FOTOS_PELA_AGENDA and _perto_da_agenda(d, mes_dia)]
        for grupo in _agrupar_dias(dias):
            if not any(set(grupo) & set(g) for g, _ in grupos.values()):
                grupos[grupo[0]] = (grupo, "agenda")
    datas_festas: dict[str, list[datetime.date]] = defaultdict(list)   # pessoa -> dias de festa em que aparece
    for inicio, (dias, _motivo) in grupos.items():
        for nome in set().union(*(set(por_dia[d]["pessoas"]) for d in dias)):
            datas_festas[nome].append(inicio)

    resultado = []
    for inicio, (dias, motivo) in grupos.items():
        presentes = sum((por_dia[d]["pessoas"] for d in dias), Counter())
        no_bolo = sum((por_dia[d]["pessoas_bolo"] for d in dias), Counter())
        total_bolo = sum(len(por_dia[d]["bolo"]) for d in dias)

        def pontuacao(nome: str) -> float:
            festas = datas_festas[nome]
            # Especificidade: quanto das festas da pessoa cai nesta época do ano.
            # Quem vai a toda festa (o dono, a namorada) quase sempre tem alguma
            # festa na mesma data; quem faz aniversário aqui tem quase todas.
            perto = sum(1 for outra in festas if outra.year != inicio.year and _perto_da_data(outra, inicio))
            especificidade = (perto + 1) / len(festas) if festas else 0
            confirmado_perto = any(p == nome and r.year != inicio.year and _perto_da_data(inicio, r)
                                   for r, p in confirmados)
            nota = (no_bolo[nome] / total_bolo if total_bolo else 0) + 0.3 * min(presentes[nome], 10) / 10
            nota += 2.0 * perto * especificidade + 5 * confirmado_perto
            distancia = _distancia_agenda(dias, nascimentos.get(nome))
            if distancia is not None:
                # A agenda diz que é o aniversário dela: vale mais quanto mais perto
                # da data e se ela aparece nas fotos (festa conjunta tem vários).
                nota += (10 if presentes[nome] else 3) - 2 * distancia
            elif nome == eu and not confirmado_perto:
                nota -= 0.5   # o dono está em quase toda festa
            return nota

        # Da agenda, mesmo sem estar marcada nas fotos (ex.: alguém que não tem rosto nomeado).
        da_agenda = [n for n, md in nascimentos.items() if _distancia_agenda(dias, md) is not None]
        candidatos = sorted(set(presentes) | set(da_agenda), key=lambda n: -pontuacao(n))
        decisao = decisoes.get(inicio.isoformat(), {})
        ids = [i for d in dias for i in por_dia[d]["ids"]]
        com_bolo = [i for d in dias for i in por_dia[d]["bolo"]]
        resultado.append({
            "chave": inicio.isoformat(),
            "dias": [d.isoformat() for d in dias],
            "ano": inicio.year,
            "fotos": len(ids),
            "bolo": total_bolo,
            "motivo": motivo,
            "pessoas": candidatos,
            "sugestao": candidatos[0] if candidatos else None,
            "agenda": [n for n in candidatos if n in da_agenda],   # aniversariantes da agenda nessa época
            "status": decisao.get("status"),
            "pessoa": decisao.get("pessoa"),
            "amostra": (com_bolo + [i for i in ids if i not in com_bolo])[:8],
        })
    return sorted(resultado, key=lambda e: e["chave"], reverse=True)


def decidir(banco: Banco, chave: str, dias: list[str], pessoa: str | None, status: str) -> None:
    """status: "confirmado" (com pessoa) ou "nao_e"."""
    if status not in ("confirmado", "nao_e"):
        raise ValueError("status inválido")
    if status == "confirmado" and not (pessoa or "").strip():
        raise ValueError("Diga de quem é o aniversário")
    banco.executar(
        "INSERT INTO aniversarios (chave, dias, pessoa, status) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(chave) DO UPDATE SET dias = excluded.dias, pessoa = excluded.pessoa, status = excluded.status",
        (chave, json.dumps(dias), (pessoa or "").strip() or None, status))
