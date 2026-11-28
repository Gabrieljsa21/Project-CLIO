"""Coleções: os álbuns do Google viram coleções, e as de um lugar só crescem
sozinhas pelo GPS (pedido do usuário, 2026-11-13: "todo ano vamos p um sitio
com a galera, chama RDPA, no google fotos ate ja tinha umas coleções p cd ano").

- Nome da coleção = nome do álbum sem o ano no fim ("RDPA 2025" e "RDPA 2024"
  viram a coleção "RDPA"); o ano de cada foto vem da data dela.
- Coleção de lugar: se a maioria das fotos com GPS de uma coleção foi tirada
  num raio pequeno (o sítio), qualquer outra foto tirada ali entra também
  (assim aparecem as fotos novas do celular). Não vale perto de casa: álbuns
  de tema ("Virtual Realms", pets) tirados em casa puxariam a casa inteira.
- Sugestões por turma: em coleção de evento que se repete (álbum com ano no
  nome, como "RDPA 2025"), dias de outros anos com 3 ou mais pessoas da turma
  viram eventos sugeridos; o usuário confirma "É RDPA" ou "Não é" e os dias
  confirmados entram na coleção (tabela `colecao_dias`).
- Ajustes do usuário (tabela `colecao_ajustes`): renomear e ocultar. Tudo é
  calculado com o nome original e o ajuste só muda o que é mostrado; dois
  álbuns renomeados para o mesmo nome viram uma coleção só.
"""

import datetime
import re
from collections import Counter, defaultdict

import numpy as np

from clio import cidades, viagens
from clio.banco import Banco
from clio.classificacao import calcular_casa

RAIO_LUGAR_KM = 1.0          # sítio, chácara: tudo num raio de ~1 km
MIN_FOTOS_COM_GPS = 5
FRACAO_NO_LUGAR = 0.8        # 80% das fotos com GPS perto do centro = coleção de lugar
LONGE_DE_CASA_KM = 5.0       # lugar mais perto de casa que isso não cresce pelo GPS
MIN_DA_TURMA = 3             # pessoas da turma juntas num dia para sugerir o dia
MIN_FOTOS_NA_TURMA = 3       # fotos da coleção em que a pessoa aparece para ser "da turma"
_ANO_NO_FIM = re.compile(r"[\s_\-]*(\d{1,2}[\-/.])?((19|20)\d{2})$")


def nome_da_colecao(album: str) -> str:
    """"RDPA 2025" -> "RDPA"; "JS 05-2026" -> "JS"; "Casamento Alice" fica igual."""
    base = _ANO_NO_FIM.sub("", album.strip()).strip(" -_")
    return base or album.strip()


def _distancias_km(lats, lngs, lat0, lng0) -> np.ndarray:
    p1, p2 = np.radians(lats), np.radians(lat0)
    dp, dl = p2 - p1, np.radians(lng0 - lngs)
    a = np.sin(dp / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 2 * 6371.0 * np.arcsin(np.sqrt(a))


def _dia(data_foto: float) -> str:
    return datetime.date.fromtimestamp(data_foto).isoformat()


def ajustes(banco: Banco) -> dict[str, dict]:
    return {l["original"]: {"nome": l["nome"], "oculta": bool(l["oculta"])}
            for l in banco.consultar("SELECT original, nome, oculta FROM colecao_ajustes")}


def ajustar(banco: Banco, originais: list[str], nome: str | None = None, oculta: bool | None = None) -> None:
    """Renomeia (nome vazio volta ao original) e/ou oculta as coleções."""
    with banco.lock:
        for original in originais:
            banco.conexao.execute("INSERT OR IGNORE INTO colecao_ajustes (original) VALUES (?)", (original,))
            if nome is not None:
                novo = nome.strip()
                banco.conexao.execute("UPDATE colecao_ajustes SET nome = ? WHERE original = ?",
                                      (novo if novo and novo != original else None, original))
            if oculta is not None:
                banco.conexao.execute("UPDATE colecao_ajustes SET oculta = ? WHERE original = ?",
                                      (1 if oculta else 0, original))
        banco.conexao.commit()


def calcular(banco: Banco, raiz: str) -> tuple[dict[int, set[str]], dict[str, dict]]:
    """Coleções como o usuário vê: com os nomes trocados e sem as ocultas.
    ({arquivo_id: {coleções}}, {coleção: {"lugar", "pelo_lugar", "recorrente", "originais"}})."""
    por_arquivo_original, info_original = _calcular_original(banco, raiz)
    aj = ajustes(banco)
    nome = {o: (aj.get(o, {}).get("nome") or o) for o in info_original}
    ocultas = {o for o in info_original if aj.get(o, {}).get("oculta")}
    por_arquivo: dict[int, set[str]] = defaultdict(set)
    for arquivo_id, originais in por_arquivo_original.items():
        visiveis = {nome[o] for o in originais if o not in ocultas}
        if visiveis:
            por_arquivo[arquivo_id] = visiveis
    info: dict[str, dict] = {}
    for original, dados in info_original.items():
        if original in ocultas:
            continue
        atual = info.setdefault(nome[original], {"lugar": None, "pelo_lugar": 0, "recorrente": False, "viagem": False,
                                                 "originais": []})
        atual["lugar"] = atual["lugar"] or dados["lugar"]
        atual["pelo_lugar"] += dados["pelo_lugar"]
        atual["recorrente"] = atual["recorrente"] or dados["recorrente"]
        atual["viagem"] = atual["viagem"] or dados.get("viagem", False)
        atual["originais"].append(original)
    return por_arquivo, info


def ocultas(banco: Banco, raiz: str) -> list[dict]:
    """Coleções ocultas, para a lista de "mostrar de novo"."""
    por_arquivo, info = _calcular_original(banco, raiz)
    aj = ajustes(banco)
    contagem = Counter(o for originais in por_arquivo.values() for o in originais)
    return sorted(({"original": o, "nome": aj[o]["nome"] or o, "fotos": contagem[o]}
                   for o in info if aj.get(o, {}).get("oculta")), key=lambda c: c["nome"].lower())


def _originais(banco: Banco, raiz: str, exibida: str) -> list[str]:
    _, info = calcular(banco, raiz)
    return (info.get(exibida) or {}).get("originais") or [exibida]


def _calcular_original(banco: Banco, raiz: str) -> tuple[dict[int, set[str]], dict[str, dict]]:
    """({arquivo_id: {coleções}}, {coleção: {"lugar", "pelo_lugar", "recorrente"}}), pelos nomes originais."""
    membros: dict[str, set[int]] = defaultdict(set)
    recorrentes: set[str] = set()
    for linha in banco.consultar(
            "SELECT a.arquivo_id, a.nome FROM albuns a JOIN arquivos f ON f.id = a.arquivo_id WHERE f.raiz = ?",
            (raiz,)):
        colecao = nome_da_colecao(linha["nome"])
        membros[colecao].add(linha["arquivo_id"])
        if colecao != linha["nome"].strip():
            recorrentes.add(colecao)

    # Dias confirmados pelo usuário entram inteiros na coleção.
    confirmados: dict[str, set[str]] = defaultdict(set)
    for linha in banco.consultar("SELECT colecao, dia FROM colecao_dias WHERE incluir = 1"):
        confirmados[linha["dia"]].add(linha["colecao"])
    if confirmados:
        for linha in banco.consultar(
                "SELECT id, data_foto FROM arquivos WHERE raiz = ? AND data_foto IS NOT NULL "
                "AND categoria != 'copia_album'", (raiz,)):
            for colecao in confirmados.get(_dia(linha["data_foto"]), ()):
                membros[colecao].add(linha["id"])

    gps = banco.consultar(
        "SELECT id, lat, lng FROM arquivos WHERE raiz = ? AND lat IS NOT NULL AND categoria != 'copia_album'",
        (raiz,))
    ids_gps = np.array([l["id"] for l in gps])
    lats = np.array([l["lat"] for l in gps], dtype=float)
    lngs = np.array([l["lng"] for l in gps], dtype=float)
    posicao = {i: n for n, i in enumerate(ids_gps.tolist())}
    casa = calcular_casa(list(zip(lats.tolist(), lngs.tolist())))

    info: dict[str, dict] = {}
    for colecao, ids in membros.items():
        info[colecao] = {"lugar": None, "pelo_lugar": 0, "recorrente": colecao in recorrentes, "viagem": False}
        indices = [posicao[i] for i in ids if i in posicao]
        if len(indices) < MIN_FOTOS_COM_GPS:
            continue
        lat0, lng0 = float(np.median(lats[indices])), float(np.median(lngs[indices]))
        perto = _distancias_km(lats[indices], lngs[indices], lat0, lng0) <= RAIO_LUGAR_KM
        if perto.mean() < FRACAO_NO_LUGAR:
            continue   # coleção espalhada (viagem, tema): não é de um lugar só
        if casa and _distancias_km(np.array([lat0]), np.array([lng0]), *casa)[0] < LONGE_DE_CASA_KM:
            continue   # perto de casa: o GPS não distingue a coleção do dia a dia
        no_lugar = set(ids_gps[_distancias_km(lats, lngs, lat0, lng0) <= RAIO_LUGAR_KM].tolist())
        info[colecao].update(lugar=(lat0, lng0), pelo_lugar=len(no_lugar - ids))
        ids |= no_lugar

    # Viagens: coleções com o nome do destino (viagens.py).
    linhas = [dict(l) for l in banco.consultar(
        "SELECT id, data_foto, lat, lng, categoria FROM arquivos WHERE raiz = ? AND data_foto IS NOT NULL", (raiz,))]
    for viagem in viagens.detectar(linhas, casa, cidades.carregar()):
        membros[viagem["nome"]] |= viagem["ids"]
        info[viagem["nome"]] = {"lugar": None, "pelo_lugar": 0, "recorrente": False, "viagem": True}

    por_arquivo: dict[int, set[str]] = defaultdict(set)
    for colecao, ids in membros.items():
        for arquivo_id in ids:
            por_arquivo[arquivo_id].add(colecao)
    return por_arquivo, info


def sugestoes(banco: Banco, raiz: str, colecao: str) -> list[dict]:
    """Eventos (dias seguidos) de outros anos em que a turma da coleção aparece
    junta. Só para coleção de evento que se repete; dias já decididos saem.
    `colecao` é o nome mostrado (pode ser renomeado ou juntar vários álbuns)."""
    originais = _originais(banco, raiz, colecao)
    por_arquivo, info = _calcular_original(banco, raiz)
    if not any(info.get(o, {}).get("recorrente") for o in originais):
        return []
    membros = {i for i, cols in por_arquivo.items() if cols & set(originais)}
    pessoas: dict[int, set[str]] = defaultdict(set)
    for linha in banco.consultar(
            "SELECT p.arquivo_id, p.nome FROM pessoas p JOIN arquivos f ON f.id = p.arquivo_id WHERE f.raiz = ?",
            (raiz,)):
        pessoas[linha["arquivo_id"]].add(linha["nome"])
    contagem = Counter(n for i in membros for n in pessoas[i])
    turma = {n for n, v in contagem.items() if v >= MIN_FOTOS_NA_TURMA}
    if len(turma) < MIN_DA_TURMA:
        return []

    datas = {l["id"]: l["data_foto"] for l in banco.consultar(
        "SELECT id, data_foto FROM arquivos WHERE raiz = ? AND data_foto IS NOT NULL AND categoria != 'copia_album'",
        (raiz,))}
    dias_da_colecao = {_dia(datas[i]) for i in membros if i in datas}
    decididos = {l["dia"] for l in banco.consultar(
        f"SELECT dia FROM colecao_dias WHERE colecao IN ({','.join('?' * len(originais))})", originais)}
    por_dia: dict[str, dict] = defaultdict(lambda: {"ids": [], "turma": set()})
    for arquivo_id, data in datas.items():
        dia = _dia(data)
        por_dia[dia]["ids"].append(arquivo_id)
        por_dia[dia]["turma"] |= pessoas[arquivo_id] & turma
    candidatos = sorted(d for d, v in por_dia.items()
                        if len(v["turma"]) >= MIN_DA_TURMA and d not in dias_da_colecao and d not in decididos)

    eventos: list[list[str]] = []
    for dia in candidatos:   # dias seguidos (até 1 dia de intervalo) viram um evento só
        if eventos and (datetime.date.fromisoformat(dia) - datetime.date.fromisoformat(eventos[-1][-1])).days <= 2:
            eventos[-1].append(dia)
        else:
            eventos.append([dia])
    resultado = []
    for dias in eventos:
        ids = [i for d in dias for i in por_dia[d]["ids"]]
        da_turma = set().union(*(por_dia[d]["turma"] for d in dias))
        com_turma = [i for i in ids if pessoas[i] & turma]
        resultado.append({"dias": dias, "fotos": len(ids), "turma": sorted(da_turma),
                          "amostra": (com_turma + [i for i in ids if i not in com_turma])[:8]})
    return sorted(resultado, key=lambda e: e["dias"][0], reverse=True)


def decidir_dias(banco: Banco, colecao: str, dias: list[str], incluir: bool, raiz: str | None = None) -> None:
    """`colecao` é o nome mostrado; os dias ficam no nome original (o do álbum
    que se repete), então renomear depois não perde as confirmações."""
    if raiz is not None:
        _, info = _calcular_original(banco, raiz)
        originais = _originais(banco, raiz, colecao)
        colecao = next((o for o in originais if info.get(o, {}).get("recorrente")), originais[0])
    with banco.lock:
        banco.conexao.executemany(
            "INSERT INTO colecao_dias (colecao, dia, incluir) VALUES (?, ?, ?) "
            "ON CONFLICT(colecao, dia) DO UPDATE SET incluir = excluded.incluir",
            [(colecao, dia, 1 if incluir else 0) for dia in dias])
        banco.conexao.commit()


MIN_FOTOS_EVENTO_AGENDA = 5
JA_EM_COLECAO = 0.8          # 80% das fotos do dia já na coleção de destino: nada a acrescentar


def sugestoes_agenda(banco: Banco, raiz: str, eventos_agenda: list[dict] | None = None) -> list[dict]:
    """Eventos da agenda (menos aniversários) com fotos naquelas datas, como
    sugestão de coleção: "Casamento Leo" vira coleção nova; "RDPA 5.0" cai na
    coleção "RDPA" que já existe. Dias já decididos e eventos cujas fotos já
    estão quase todas na coleção de destino não aparecem (estar em outra,
    como "Eu", não conta)."""
    from clio import agenda

    eventos = [e for e in (agenda.carregar() if eventos_agenda is None else eventos_agenda)
               if not agenda.eh_aniversario(e["titulo"])]
    if not eventos:
        return []
    por_arquivo, info = calcular(banco, raiz)
    por_dia: dict[str, list[int]] = defaultdict(list)
    for linha in banco.consultar(
            "SELECT id, data_foto FROM arquivos WHERE raiz = ? AND data_foto IS NOT NULL AND categoria != 'copia_album'",
            (raiz,)):
        por_dia[_dia(linha["data_foto"])].append(linha["id"])
    decididos = {(l["colecao"], l["dia"]) for l in banco.consultar("SELECT colecao, dia FROM colecao_dias")}
    existentes = {agenda.normalizar(nome): nome for nome in info}

    resultado = []
    vistos: set[tuple] = set()
    for evento in sorted(eventos, key=lambda e: e["inicio"], reverse=True):
        dias = [d.isoformat() for d in agenda.dias(evento)]
        ids = [i for d in dias for i in por_dia.get(d, [])]
        if len(ids) < MIN_FOTOS_EVENTO_AGENDA:
            continue
        nome = agenda.nome_da_colecao(evento["titulo"])
        destino = existentes.get(agenda.normalizar(nome), nome)
        if sum(1 for i in ids if destino in por_arquivo.get(i, ())) / len(ids) >= JA_EM_COLECAO:
            continue
        originais = (info.get(destino) or {}).get("originais") or [destino]
        if any((o, d) in decididos for o in originais for d in dias) or (destino, tuple(dias)) in vistos:
            continue
        vistos.add((destino, tuple(dias)))
        resultado.append({"titulo": evento["titulo"], "colecao": destino, "existente": destino in info,
                          "dias": dias, "fotos": len(ids), "amostra": ids[:8]})
    return resultado
