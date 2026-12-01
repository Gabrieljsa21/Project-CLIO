"""Divisões dentro de uma coleção, escolhidas pelo jeito das fotos (pedido do
usuário, 2026-12-01: "tem de ter bom senso p separar cd um").

- **Edição**: coleção de evento que se repete (álbum com ano no nome, como
  "RDPA 2025") vira uma divisão por encontro: "2025".
- **Saída**: quase tudo em poucas saídas grandes (praia, noites no bar): uma
  divisão por saída, "mar 2023 · Vitória"; as fotos soltas ficam em "Avulsas".
- **Ano**: fotos espalhadas por vários anos.
- **Nenhuma**: coleção pequena ou de um dia só.

O usuário pode trocar a escolha automática (`colecao_ajustes.divisao`).
Saída = fotos sem um intervalo maior que INTERVALO_SAIDA_H entre elas
(INTERVALO_EDICAO_H na edição).
"""

import datetime
from collections import Counter

INTERVALO_SAIDA_H = 24
INTERVALO_EDICAO_H = 7 * 24   # um encontro de vários dias, com um dia sem foto no meio, é uma edição só
MIN_FOTOS = 50           # menos que isso: a coleção cabe numa tela, sem divisão
MIN_FOTOS_SAIDA = 5      # saída menor que isso vai para "Avulsas"
FRACAO_EM_SAIDAS = 0.6   # fotos dentro de saídas grandes para dividir por saída
MAX_SAIDAS = 20          # mais que isso vira uma lista comprida: melhor por ano
MAX_EDICOES = 10
MIN_ANOS = 3
AVULSAS = "Avulsas"
SEM_DATA = "Sem data"
TIPOS = ("ano", "saida", "edicao", "nenhuma")
MESES = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")


def _saidas(fotos: list[dict], horas: float = INTERVALO_SAIDA_H) -> list[list[dict]]:
    """Fotos com data, em ordem, cortadas onde passa mais de `horas`."""
    blocos: list[list[dict]] = []
    for foto in sorted((f for f in fotos if f.get("data_foto")), key=lambda f: f["data_foto"]):
        if blocos and foto["data_foto"] - blocos[-1][-1]["data_foto"] <= horas * 3600:
            blocos[-1].append(foto)
        else:
            blocos.append([foto])
    return blocos


def _mes(data: float) -> str:
    d = datetime.date.fromtimestamp(data)
    return f"{MESES[d.month - 1]} {d.year}"


def _ano(data: float | None) -> str:
    return str(datetime.date.fromtimestamp(data).year) if data else SEM_DATA


def _rotulo_saida(bloco: list[dict], cidades) -> str:
    rotulo = _mes(bloco[0]["data_foto"])
    com_gps = [f for f in bloco if f.get("lat") is not None]
    if cidades is not None and com_gps:
        cidade = Counter(cidades.mais_proxima(f["lat"], f["lng"])[0] for f in com_gps).most_common(1)[0][0]
        rotulo += f" · {cidade}"
    return rotulo


def automatica(fotos: list[dict], recorrente: bool) -> str:
    """O tipo que a coleção pede, pelos números dela."""
    if len(fotos) < MIN_FOTOS:
        return "nenhuma"
    saidas = _saidas(fotos)
    grandes = [b for b in saidas if len(b) >= MIN_FOTOS_SAIDA]
    if len(saidas) <= 1:
        return "nenhuma"
    if recorrente and len(_saidas(fotos, INTERVALO_EDICAO_H)) <= MAX_EDICOES:
        return "edicao"
    if len(grandes) <= MAX_SAIDAS and sum(len(b) for b in grandes) / len(fotos) >= FRACAO_EM_SAIDAS:
        return "saida"
    if len({_ano(f.get("data_foto")) for f in fotos} - {SEM_DATA}) >= MIN_ANOS:
        return "ano"
    return "nenhuma"


def dividir(fotos: list[dict], tipo: str, cidades=None) -> dict[int, str]:
    """{id: rótulo da divisão}; vazio quando o tipo é "nenhuma".
    `fotos`: dicts com id, data_foto, lat, lng."""
    if tipo == "ano":
        return {f["id"]: _ano(f.get("data_foto")) for f in fotos}
    if tipo not in ("saida", "edicao"):
        return {}
    rotulos = {f["id"]: (AVULSAS if tipo == "saida" else SEM_DATA) for f in fotos}
    if tipo == "edicao":
        grandes = _saidas(fotos, INTERVALO_EDICAO_H)
    else:
        grandes = [b for b in _saidas(fotos) if len(b) >= MIN_FOTOS_SAIDA]
    if tipo == "edicao":
        por_ano = Counter(_ano(b[0]["data_foto"]) for b in grandes)
        # Um encontro por ano: "2025"; dois no mesmo ano: "mar 2025" e "out 2025".
        nomes = [_ano(b[0]["data_foto"]) if por_ano[_ano(b[0]["data_foto"])] == 1 else _mes(b[0]["data_foto"])
                 for b in grandes]
    else:
        nomes = [_rotulo_saida(b, cidades) for b in grandes]
    vistos = Counter()
    for bloco, nome in zip(grandes, nomes):
        vistos[nome] += 1
        rotulo = nome if vistos[nome] == 1 else f"{nome} ({vistos[nome]})"
        for foto in bloco:
            rotulos[foto["id"]] = rotulo
    return rotulos
