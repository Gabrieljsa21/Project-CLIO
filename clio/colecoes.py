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
- Álbum de jogo não aparece sozinho: as fotos dele ficam na coleção dos
  jogos (COLECAO_JOGOS), separadas por jogo (pedido do usuário, 2026-12-01:
  "BDO e B&S deveriam estar dentro do Virtual Realms"). É álbum de jogo o
  próprio COLECAO_JOGOS e o álbum em que a maioria das fotos tem jogo. A regra
  "maioria é print" não serve aqui: pegaria o álbum de wallpapers.
- Divisões dentro da coleção (ano, saída, edição) em `divisoes.py`.
- Fotos sugeridas (`sugestoes_fotos`): fotos da biblioteca parecidas com as
  da coleção, para o usuário pôr ou recusar (tabela `colecao_fotos`).
- Ajustes do usuário (tabela `colecao_ajustes`): renomear, ocultar e a divisão. Tudo é
  calculado com o nome original e o ajuste só muda o que é mostrado; dois
  álbuns renomeados para o mesmo nome viram uma coleção só.
"""

import datetime
import re
from collections import Counter, defaultdict

import numpy as np

from clio import cidades, divisoes, jogos, viagens
from clio.banco import Banco
from clio.classificacao import calcular_casa

RAIO_LUGAR_KM = 1.0          # sítio, chácara: tudo num raio de ~1 km
MIN_FOTOS_COM_GPS = 5
FRACAO_NO_LUGAR = 0.8        # 80% das fotos com GPS perto do centro = coleção de lugar
LONGE_DE_CASA_KM = 5.0       # lugar mais perto de casa que isso não cresce pelo GPS
MIN_DA_TURMA = 3             # pessoas da turma juntas num dia para sugerir o dia
MIN_FOTOS_NA_TURMA = 3       # fotos da coleção em que a pessoa aparece para ser "da turma"
# Melhores fotos (pedido do usuário, 2026-12-06): as N com melhor nota,
# espalhadas pelo evento (duas escolhidas ficam a pelo menos 2 min uma da
# outra; só completa com as mais próximas se faltar foto).
MELHORES_PADRAO = 20
MELHORES_INTERVALO_S = 120
FORA_DAS_MELHORES = {"duplicatas", "quase_iguais", "borradas", "copia_album"}
LUZ_RUIM = 0.5   # metade dos pixels pretos ou brancos (95% das fotos medidas ficam abaixo)
COLECAO_JOGOS = "Virtual Realms"   # o álbum do usuário que reúne os jogos (a web usa o mesmo nome)
FRACAO_COM_JOGO = 0.6
SUGERIDAS_SIMILARIDADE = 0.80  # média das 3 fotos da coleção mais parecidas (CLIP)
SUGERIDAS_MAXIMO = 60
SUGERIDAS_MIN_COLECAO = 10
# Fotos que não entram como sugestão (telas, limpeza, vídeos).
_FORA_DAS_SUGERIDAS = {"prints", "artes", "documentos", "duplicatas", "quase_iguais", "borradas", "outros",
                       "copia_album", "video_curto", "video_medio", "video_longo"}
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
    return {l["original"]: {"nome": l["nome"], "oculta": bool(l["oculta"]), "divisao": l["divisao"]}
            for l in banco.consultar("SELECT original, nome, oculta, divisao FROM colecao_ajustes")}


def ajustar(banco: Banco, originais: list[str], nome: str | None = None, oculta: bool | None = None,
            divisao: str | None = None) -> None:
    """Renomeia (nome vazio volta ao original), oculta e/ou troca a divisão
    ("auto" volta à automática)."""
    if divisao is not None and divisao != "auto" and divisao not in divisoes.TIPOS:
        raise ValueError(f"Divisão desconhecida: {divisao}")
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
            if divisao is not None:
                banco.conexao.execute("UPDATE colecao_ajustes SET divisao = ? WHERE original = ?",
                                      (None if divisao == "auto" else divisao, original))
        banco.conexao.commit()


def calcular(banco: Banco, raiz: str) -> tuple[dict[int, set[str]], dict[str, dict]]:
    """Coleções como o usuário vê: com os nomes trocados e sem as ocultas.
    ({arquivo_id: {coleções}}, {coleção: {"lugar", "pelo_lugar", "recorrente", "viagem", "jogos",
    "originais", "divisao", "divisao_auto", "secoes"}}). `secoes` = {arquivo_id: rótulo da divisão}."""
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
                                                 "jogos": False, "originais": []})
        atual["lugar"] = atual["lugar"] or dados["lugar"]
        atual["pelo_lugar"] += dados["pelo_lugar"]
        atual["recorrente"] = atual["recorrente"] or dados["recorrente"]
        atual["viagem"] = atual["viagem"] or dados.get("viagem", False)
        atual["jogos"] = atual["jogos"] or dados.get("jogos", False)
        atual["originais"].append(original)
    _dividir(banco, raiz, por_arquivo, info, aj)
    return por_arquivo, info


def _dividir(banco: Banco, raiz: str, por_arquivo: dict[int, set[str]], info: dict[str, dict], aj: dict) -> None:
    """Põe em cada coleção a divisão (automática ou a do usuário) e o rótulo de cada foto."""
    fotos = {l["id"]: dict(l) for l in banco.consultar(
        "SELECT id, data_foto, lat, lng FROM arquivos WHERE raiz = ? AND categoria != 'copia_album'", (raiz,))}
    membros: dict[str, list[dict]] = defaultdict(list)
    for arquivo_id, nomes in por_arquivo.items():
        for colecao in nomes:
            if arquivo_id in fotos:
                membros[colecao].append(fotos[arquivo_id])
    base = cidades.carregar()
    for colecao, dados in info.items():
        escolhida = next((aj[o]["divisao"] for o in dados["originais"] if aj.get(o, {}).get("divisao")), None)
        dados["divisao_auto"] = "nenhuma" if dados["jogos"] or dados["viagem"] else divisoes.automatica(
            membros[colecao], dados["recorrente"])
        dados["divisao"] = escolhida or dados["divisao_auto"]
        dados["secoes"] = divisoes.dividir(membros[colecao], dados["divisao"], base)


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
    for linha in banco.consultar("SELECT colecao, arquivo_id FROM colecao_fotos WHERE incluir = 1"):
        membros[linha["colecao"]].add(linha["arquivo_id"])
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

    jogo_de = jogos.calcular(banco, raiz)
    info: dict[str, dict] = {}
    for colecao, ids in membros.items():
        de_jogo = colecao == COLECAO_JOGOS or sum(1 for i in ids if i in jogo_de) >= FRACAO_COM_JOGO * len(ids)
        info[colecao] = {"lugar": None, "pelo_lugar": 0, "recorrente": colecao in recorrentes, "viagem": False,
                         "jogos": de_jogo}
        if info[colecao]["jogos"]:
            continue   # álbum de jogo não cresce pelo lugar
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


def sugestoes_fotos(banco: Banco, raiz: str, colecao: str) -> list[dict]:
    """Fotos fora da coleção parecidas com as dela (média das 3 mais parecidas,
    CLIP), da mais parecida para a menos; sem as já decididas. Não vale para
    álbum de jogo (os jogos têm as sugestões deles) nem para viagem."""
    originais = _originais(banco, raiz, colecao)
    por_arquivo, info = _calcular_original(banco, raiz)
    if any(info.get(o, {}).get("jogos") or info.get(o, {}).get("viagem") for o in originais):
        return []
    membros = {i for i, cols in por_arquivo.items() if cols & set(originais)}
    if len(membros) < SUGERIDAS_MIN_COLECAO:
        return []
    decididos = {l["arquivo_id"] for l in banco.consultar(
        f"SELECT arquivo_id FROM colecao_fotos WHERE colecao IN ({','.join('?' * len(originais))})", originais)}
    linhas = banco.consultar(
        "SELECT id, embedding, categoria FROM arquivos WHERE raiz = ? AND embedding IS NOT NULL "
        "AND categoria != 'copia_album'", (raiz,))
    vetores = {l["id"]: np.frombuffer(l["embedding"], dtype=np.float32) for l in linhas}
    da_colecao = [i for i in membros if i in vetores]
    candidatos = [l["id"] for l in linhas if l["id"] not in membros and l["id"] not in decididos
                  and l["categoria"] not in _FORA_DAS_SUGERIDAS]
    if not da_colecao or not candidatos:
        return []
    sim = np.stack([vetores[i] for i in candidatos]) @ np.stack([vetores[i] for i in da_colecao]).T
    k = min(3, sim.shape[1])
    nota = np.sort(sim, axis=1)[:, -k:].mean(axis=1)
    ordem = [n for n in np.argsort(-nota) if nota[n] >= SUGERIDAS_SIMILARIDADE][:SUGERIDAS_MAXIMO]
    return [{"id": candidatos[n], "nota": round(float(nota[n]), 3)} for n in ordem]


def decidir_fotos(banco: Banco, raiz: str, colecao: str, incluir: list[int], recusar: list[int]) -> None:
    """Põe as fotos na coleção (e recusa as outras sugeridas). Fica no nome
    original do primeiro álbum, então renomear depois não perde nada."""
    original = _originais(banco, raiz, colecao)[0]
    with banco.lock:
        banco.conexao.executemany(
            "INSERT INTO colecao_fotos (colecao, arquivo_id, incluir) VALUES (?, ?, ?) "
            "ON CONFLICT(colecao, arquivo_id) DO UPDATE SET incluir = excluded.incluir",
            [(original, i, 1) for i in incluir] + [(original, i, 0) for i in recusar])
        banco.conexao.commit()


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


def melhores_fotos(banco: Banco, ids: list[int], n: int = MELHORES_PADRAO) -> list[int]:
    """As `n` melhores fotos entre `ids`, em ordem de data. Nota: nitidez
    (percentil dentro do conjunto), mais um pouco para quem tem rosto de olhos
    abertos, menos para olho fechado e luz ruim (só onde já foi medido:
    nada é calculado aqui)."""
    linhas = []
    for inicio in range(0, len(ids), 900):
        parte = ids[inicio:inicio + 900]
        linhas += banco.consultar(
            "SELECT a.id, a.data_foto, a.nitidez, a.tipo, a.categoria, e.perdida, o.rostos, o.fechados "
            "FROM arquivos a LEFT JOIN exposicao e ON e.sha256 = a.sha256 LEFT JOIN olhos o ON o.sha256 = a.sha256 "
            f"WHERE a.id IN ({','.join('?' * len(parte))})", parte)
    fotos = [l for l in linhas if l["tipo"] == "foto" and l["categoria"] not in FORA_DAS_MELHORES]
    por_data = lambda l: (l["data_foto"] or 0, l["id"])  # noqa: E731
    if len(fotos) <= n:
        return [l["id"] for l in sorted(fotos, key=por_data)]
    ordem = sorted(fotos, key=lambda l: l["nitidez"] or 0)
    percentil = {l["id"]: k / (len(ordem) - 1) for k, l in enumerate(ordem)}

    def nota(l) -> float:
        valor = percentil[l["id"]]
        if l["fechados"]:
            valor -= 0.5
        elif l["rostos"]:
            valor += 0.15
        if (l["perdida"] or 0) > LUZ_RUIM:
            valor -= 0.3
        return valor

    candidatas = sorted(fotos, key=nota, reverse=True)
    escolhidas: list = []
    for espacar in (True, False):
        for foto in candidatas:
            if len(escolhidas) >= n:
                break
            if foto in escolhidas:
                continue
            if espacar and foto["data_foto"] and any(
                    e["data_foto"] and abs(e["data_foto"] - foto["data_foto"]) < MELHORES_INTERVALO_S for e in escolhidas):
                continue
            escolhidas.append(foto)
    return [l["id"] for l in sorted(escolhidas, key=por_data)]
