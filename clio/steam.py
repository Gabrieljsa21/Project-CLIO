"""Prints da Steam (pedido do usuário, 2026-11-13: "seria bom conversar com a
steam tbm, eu gosto de manter meus prints la").

A Steam guarda os prints em `<Steam>/userdata/<conta>/760/remote/<appid>/
screenshots/`, um appid por jogo. A CLIO copia os novos para
`<biblioteca>/Steam/<Jogo>/` (backup local; a pasta da Steam nunca é
alterada). Jogos adultos (descritores 3 ou 4 da loja: conteúdo sexual adulto
ou frequente) vão para `<biblioteca>/.privado/Steam/<Jogo>/`, que a CLIO não
lê nem mostra. Nome e descritores vêm da loja (API pública `appdetails`),
guardados em `data/steam_jogos.json`; sem internet, o nome sai do
`appmanifest` local ou fica o appid.
"""

import json
import logging
import os
import re
import shutil
import ssl
import winreg
from pathlib import Path

import httpx
import truststore

from clio import biblioteca as estrutura
from clio.config import PASTA_DADOS
from clio.midia import data_do_nome
from clio.organizar import nome_livre

log = logging.getLogger("clio.steam")

PASTA_STEAM = estrutura.PASTA_STEAM
ARQUIVO_JOGOS = PASTA_DADOS / "steam_jogos.json"
DESCRITORES_ADULTOS = {3, 4}   # Adult Only Sexual Content, Frequent Nudity or Sexual Content
_INVALIDOS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def pasta_steam() -> Path | None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as chave:
            caminho = Path(winreg.QueryValueEx(chave, "SteamPath")[0])
    except OSError:
        return None
    return caminho if caminho.is_dir() else None


def pastas_de_prints(steam: Path | None = None) -> dict[str, list[Path]]:
    """{appid: [pasta screenshots, ...]} de todas as contas da Steam no PC."""
    steam = steam or pasta_steam()
    resultado: dict[str, list[Path]] = {}
    if not steam:
        return resultado
    for conta in (steam / "userdata").glob("*"):
        remoto = conta / "760" / "remote"
        for app in remoto.glob("*") if remoto.is_dir() else []:
            prints = app / "screenshots"
            if app.name.isdigit() and prints.is_dir():
                resultado.setdefault(app.name, []).append(prints)
    return resultado


def nome_de_pasta(nome: str) -> str:
    return _INVALIDOS.sub("", nome).strip(" .") or "Jogo"


def _da_loja(appid: str) -> dict | None:
    contexto = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    try:
        resposta = httpx.get("https://store.steampowered.com/api/appdetails",
                             params={"appids": appid, "filters": "basic,content_descriptors"},
                             timeout=15, verify=contexto)
        dados = resposta.json().get(appid) or {}
    except (httpx.HTTPError, ValueError):
        return None
    if not dados.get("success"):
        return None
    info = dados["data"]
    descritores = set((info.get("content_descriptors") or {}).get("ids") or [])
    return {"nome": info.get("name") or appid, "adulto": bool(descritores & DESCRITORES_ADULTOS)}


def _do_manifesto(steam: Path | None, appid: str) -> str | None:
    if not steam:
        return None
    manifesto = steam / "steamapps" / f"appmanifest_{appid}.acf"
    try:
        achado = re.search(r'"name"\s+"([^"]+)"', manifesto.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return None
    return achado.group(1) if achado else None


def jogos(appids: list[str], steam: Path | None = None) -> dict[str, dict]:
    """{appid: {nome, adulto, privado_manual}} com cache em `steam_jogos.json`.
    `privado_manual` (marcado pelo usuário) vence a classificação da loja."""
    try:
        cache = json.loads(ARQUIVO_JOGOS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    mudou = False
    for appid in appids:
        if appid in cache and cache[appid].get("da_loja"):
            continue
        info = _da_loja(appid)
        if info:
            cache[appid] = {**cache.get(appid, {}), **info, "da_loja": True}
        else:
            cache.setdefault(appid, {"nome": _do_manifesto(steam, appid) or appid, "adulto": False, "da_loja": False})
        mudou = True
    if mudou:
        ARQUIVO_JOGOS.parent.mkdir(parents=True, exist_ok=True)
        ARQUIVO_JOGOS.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")
    return {a: cache[a] for a in appids if a in cache}


def privado(info: dict) -> bool:
    return bool(info.get("privado_manual", info.get("adulto")))


def marcar_privado(appid: str, privado_sim: bool) -> None:
    try:
        cache = json.loads(ARQUIVO_JOGOS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    cache.setdefault(appid, {"nome": appid, "adulto": False, "da_loja": False})["privado_manual"] = privado_sim
    ARQUIVO_JOGOS.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")


def _acertar_data(arquivo: Path, data: float | None) -> None:
    """A data de modificação vira a do nome do print ("20201211093104_1.jpg"):
    a da pasta da Steam costuma ser a do download da nuvem."""
    if data and abs(arquivo.stat().st_mtime - data) > 2:
        os.utime(arquivo, (data, data))


def importar(biblioteca: Path, steam: Path | None = None, ao_avancar=None, banco=None) -> dict:
    """Copia os prints novos da Steam para a biblioteca. Devolve
    {"copiados": n, "privados": n, "jogos": n}. Nunca altera a pasta da Steam
    nem sobrescreve (arquivo igual é pulado). Com `banco`, cada print é
    copiado uma vez só: o que o usuário descartou na CLIO não volta."""
    ja_copiados = {l["origem"] for l in banco.consultar("SELECT origem FROM steam_copias")} if banco else set()
    novos: list[tuple[str]] = []
    pastas = pastas_de_prints(steam)
    resultado = {"copiados": 0, "privados": 0, "jogos": len(pastas)}
    if not pastas:
        return resultado
    info = jogos(sorted(pastas), steam or pasta_steam())
    for appid, origens in pastas.items():
        dados = info.get(appid, {"nome": appid})
        eh_privado = privado(dados)
        base = (biblioteca / estrutura.PASTA_PRIVADA / PASTA_STEAM) if eh_privado else (biblioteca / PASTA_STEAM)
        destino_jogo = base / nome_de_pasta(dados["nome"])
        for origem in origens:
            for arquivo in sorted(p for p in origem.iterdir() if p.is_file()):
                destino = destino_jogo / arquivo.name
                data = data_do_nome(arquivo.name)
                if destino.exists() and destino.stat().st_size == arquivo.stat().st_size:
                    _acertar_data(destino, data)   # cópias antigas ficaram com a data do download
                    if str(arquivo) not in ja_copiados:
                        novos.append((str(arquivo),))
                    continue
                if str(arquivo) in ja_copiados:
                    continue   # já copiado antes e descartado (ou movido) pelo usuário
                destino = nome_livre(destino)
                destino.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(arquivo, destino)
                _acertar_data(destino, data)
                novos.append((str(arquivo),))
                resultado["privados" if eh_privado else "copiados"] += 1
                if ao_avancar:
                    ao_avancar()
        if eh_privado:
            estrutura.ocultar(biblioteca / estrutura.PASTA_PRIVADA)
    if banco and novos:
        with banco.lock:
            banco.conexao.executemany("INSERT OR IGNORE INTO steam_copias (origem) VALUES (?)", novos)
            banco.conexao.commit()
    if any(resultado[k] for k in ("copiados", "privados")):
        log.info("Steam: %s", resultado)
    return resultado


def jogo_da_pasta(caminho: Path, biblioteca: Path) -> str | None:
    """Nome do jogo de um arquivo em `<biblioteca>/Steam/<Jogo>/`."""
    partes = estrutura.partes_na_biblioteca(caminho, biblioteca)
    if partes is None:
        return None
    return partes[1] if len(partes) >= 3 and partes[0] == PASTA_STEAM else None



def tornar_privado(biblioteca: Path, nome_jogo: str) -> int:
    """Marca o jogo como privado (vence a loja) e move os prints já copiados
    de `Steam/<Jogo>` para `.privado/Steam/<Jogo>`. Devolve quantos moveu."""
    try:
        cache = json.loads(ARQUIVO_JOGOS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    for appid, dados in cache.items():
        if nome_de_pasta(dados.get("nome", "")) == nome_jogo:
            marcar_privado(appid, True)
    origem = biblioteca / PASTA_STEAM / nome_jogo
    destino_base = biblioteca / estrutura.PASTA_PRIVADA / PASTA_STEAM / nome_jogo
    movidos = 0
    for arquivo in sorted(origem.glob("*")) if origem.is_dir() else []:
        if arquivo.is_file():
            destino = nome_livre(destino_base / arquivo.name)
            destino.parent.mkdir(parents=True, exist_ok=True)
            arquivo.rename(destino)
            movidos += 1
    if origem.is_dir() and not any(origem.iterdir()):
        origem.rmdir()
    if movidos:
        estrutura.ocultar(biblioteca / estrutura.PASTA_PRIVADA)
    return movidos
