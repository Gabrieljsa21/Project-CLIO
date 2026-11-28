"""Viagens: dias seguidos com fotos longe de casa, com o nome do destino
(pedido do usuário, 2026-11-28: "Viagens eu acho bem genérico, vc n consegue
identificar para onde foi a viagem?").

- Casa: o lugar com mais fotos com GPS (`classificacao.calcular_casa`).
- Viagem: fotos com GPS a mais de LONGE_KM de casa; uma viagem termina quando
  passam INTERVALO_HORAS sem foto longe. Precisa de MIN_FOTOS com GPS.
- Entram também as fotos sem GPS dos mesmos dias (do primeiro ao último dia),
  menos as de tela e as artes (não são da viagem), e as com GPS perto de casa.
- Nome: a cidade mais frequente entre as fotos com GPS (`cidades.py`), mais a
  segunda se ela tiver pelo menos FRACAO_SEGUNDA, e o mês: "Ouro Preto e
  Mariana · abr 2023". Fora do Brasil, com o país. Sem a base de cidades,
  "Viagem · abr 2023".
"""

import datetime
from collections import Counter

import numpy as np

LONGE_KM = 50.0          # cidades vizinhas da de casa costumam ficar a menos de 20 km
INTERVALO_HORAS = 36
MIN_FOTOS = 2
FRACAO_SEGUNDA = 0.3
FORA = {"prints", "jogos", "artes", "documentos", "copia_album"}
MESES = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")


def _km(lat, lng, lat0, lng0):
    p1, p2 = np.radians(lat), np.radians(lat0)
    a = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(np.radians(lng0 - lng) / 2) ** 2
    return 2 * 6371.0 * np.arcsin(np.sqrt(a))


def _limites_do_dia(inicio: float, fim: float) -> tuple[float, float]:
    d0 = datetime.datetime.fromtimestamp(inicio).replace(hour=0, minute=0, second=0, microsecond=0)
    d1 = datetime.datetime.fromtimestamp(fim).replace(hour=23, minute=59, second=59, microsecond=0)
    return d0.timestamp(), d1.timestamp()


def _nome(fotos: list[dict], cidades) -> str:
    quando = datetime.date.fromtimestamp(fotos[0]["data_foto"])
    mes = f"{MESES[quando.month - 1]} {quando.year}"
    if cidades is None:
        return f"Viagem · {mes}"
    contagem = Counter(cidades.mais_proxima(f["lat"], f["lng"]) for f in fotos)
    (primeira, pais), n1 = contagem.most_common(1)[0]
    nomes = [primeira]
    if len(contagem) > 1:
        (segunda, _), n2 = contagem.most_common(2)[1]
        if n2 / len(fotos) >= FRACAO_SEGUNDA:
            nomes.append(segunda)
    destino = " e ".join(nomes)
    if pais != "BR":
        destino += f", {cidades.pais(pais)}"
    return f"{destino} · {mes}"


def detectar(linhas: list[dict], casa: tuple[float, float] | None, cidades=None) -> list[dict]:
    """[{nome, ids, inicio, fim}], da mais antiga para a mais nova.
    `linhas`: dicts com id, data_foto, lat, lng, categoria."""
    if casa is None:
        return []
    com_data = [l for l in linhas if l.get("data_foto") and l.get("categoria") not in FORA]
    longe = sorted((l for l in com_data if l.get("lat") is not None
                    and _km(l["lat"], l["lng"], *casa) > LONGE_KM), key=lambda l: l["data_foto"])
    blocos, atual = [], []
    for foto in longe:
        if atual and foto["data_foto"] - atual[-1]["data_foto"] > INTERVALO_HORAS * 3600:
            blocos.append(atual)
            atual = []
        atual.append(foto)
    if atual:
        blocos.append(atual)

    viagens, usados = [], Counter()
    for bloco in blocos:
        if len(bloco) < MIN_FOTOS:
            continue
        inicio, fim = _limites_do_dia(bloco[0]["data_foto"], bloco[-1]["data_foto"])
        ids = {l["id"] for l in com_data if inicio <= l["data_foto"] <= fim
               and (l.get("lat") is None or _km(l["lat"], l["lng"], *casa) > LONGE_KM)}
        nome = _nome(bloco, cidades)
        usados[nome] += 1
        if usados[nome] > 1:   # duas viagens ao mesmo lugar no mesmo mês
            nome = f"{nome} ({usados[nome]})"
        viagens.append({"nome": nome, "ids": ids, "inicio": inicio, "fim": fim})
    return viagens
