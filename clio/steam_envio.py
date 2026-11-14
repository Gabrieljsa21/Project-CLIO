"""Enviar prints para a Steam (pedido do usuário, 2026-11-13: "os do B&S,
pretendo por na steam, no jogo Blade & Soul NEO").

Não existe API para isso. O caminho que a própria Steam aceita (é como os
prints de fora já entraram na Steam do usuário) é:
1. com a Steam FECHADA (ela regrava o registro ao sair e apagaria a mudança);
2. copiar cada imagem como JPG para `userdata/<conta>/760/remote/<appid>/
   screenshots/AAAAMMDDhhmmss_N.jpg`, com miniatura de 200 px de largura em
   `thumbnails/`;
3. registrar cada uma em `760/screenshots.vdf` (formato KeyValues), sem
   `publishedfileid` e com `hscreenshot` inválido, para a Steam atribuir;
4. o usuário abre a Steam e envia pela tela de prints (envio é sempre dele).

Antes de mexer, o `screenshots.vdf` é copiado para `data/backups/`. Nada é
apagado; arquivo já enviado (mesmo SHA para o mesmo appid) é pulado.
"""

import datetime
import re
import shutil
import subprocess
import time
from pathlib import Path

from PIL import Image, ImageOps

from clio import steam
from clio.banco import Banco
from clio.config import PASTA_DADOS

HANDLE_INVALIDO = "18446744073709551615"
LARGURA_MINIATURA = 200
_TOKEN = re.compile(r'"((?:[^"\\]|\\.)*)"|([{}])')


# --- KeyValues (VDF de texto) ------------------------------------------------
def ler_vdf(texto: str) -> dict:
    tokens = [(m.group(1), m.group(2)) for m in _TOKEN.finditer(texto)]
    posicao = 0

    def objeto() -> dict:
        nonlocal posicao
        resultado: dict = {}
        while posicao < len(tokens):
            chave, chave_bloco = tokens[posicao]
            if chave_bloco == "}":
                posicao += 1
                return resultado
            posicao += 1
            valor, valor_bloco = tokens[posicao]
            posicao += 1
            resultado[chave] = objeto() if valor_bloco == "{" else valor
        return resultado

    return objeto()


def escrever_vdf(dados: dict, nivel: int = 0) -> str:
    linhas = []
    recuo = "\t" * nivel
    for chave, valor in dados.items():
        if isinstance(valor, dict):
            linhas.append(f'{recuo}"{chave}"\n{recuo}{{\n{escrever_vdf(valor, nivel + 1)}{recuo}}}\n')
        else:
            linhas.append(f'{recuo}"{chave}"\t\t"{valor}"\n')
    return "".join(linhas)


# --- Steam aberta ----------------------------------------------------------
def steam_aberta() -> bool:
    saida = subprocess.run(["tasklist", "/FI", "IMAGENAME eq steam.exe", "/NH"], capture_output=True, text=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    return "steam.exe" in saida.lower()


def fechar_steam(espera_s: int = 40) -> bool:
    """Pede para a Steam fechar (como "Sair" no menu dela) e espera."""
    pasta = steam.pasta_steam()
    if not pasta or not steam_aberta():
        return not steam_aberta()
    subprocess.Popen([str(pasta / "steam.exe"), "-shutdown"],
                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    limite = time.time() + espera_s
    while time.time() < limite:
        time.sleep(1)
        if not steam_aberta():
            return True
    return False


def conta_principal(pasta: Path | None = None) -> Path | None:
    """Pasta `userdata/<conta>/760` usada por último (registro mais recente)."""
    pasta = pasta or steam.pasta_steam()
    if not pasta:
        return None
    candidatos = [c / "760" for c in (pasta / "userdata").glob("*") if (c / "760").is_dir()]
    if not candidatos:
        return None
    return max(candidatos, key=lambda p: (p / "screenshots.vdf").stat().st_mtime if (p / "screenshots.vdf").exists() else 0)


def appid_de(texto: str) -> str | None:
    """Aceita o appid, o link da loja ou da comunidade ("…/app/3669060/…")."""
    achado = re.search(r"/app/(\d+)", texto or "") or re.fullmatch(r"\s*(\d{2,9})\s*", texto or "")
    return achado.group(1) if achado else None


# --- envio -------------------------------------------------------------------
def enviar(banco: Banco, ids: list[int], appid: str, pasta_760: Path | None = None) -> dict:
    """Copia e registra os prints na Steam. Devolve {"enviados", "pulados", "backup"}.
    Levanta RuntimeError com a Steam aberta."""
    if pasta_760 is None:
        if steam_aberta():
            raise RuntimeError("Feche a Steam antes")
        pasta_760 = conta_principal()
    if not pasta_760:
        raise RuntimeError("Steam não encontrada neste PC")
    registro = pasta_760 / "screenshots.vdf"
    texto = registro.read_text(encoding="utf-8") if registro.exists() else '"screenshots"\n{\n}\n'
    dados = ler_vdf(texto)
    prints = dados.setdefault("screenshots", {})

    backups = PASTA_DADOS / "backups"
    backups.mkdir(parents=True, exist_ok=True)
    backup = backups / f"screenshots.vdf.{datetime.datetime.now():%Y%m%d-%H%M%S}"
    if registro.exists():
        shutil.copy2(registro, backup)

    permissoes = "2"
    todos = [e for jogo in prints.values() if isinstance(jogo, dict) for e in jogo.values() if isinstance(e, dict)]
    if todos:
        contagem: dict[str, int] = {}
        for entrada in todos:
            contagem[entrada.get("Permissions", "2")] = contagem.get(entrada.get("Permissions", "2"), 0) + 1
        permissoes = max(contagem, key=contagem.get)   # o padrão que o usuário já usa

    enviados_antes = {l["sha256"] for l in banco.consultar("SELECT sha256 FROM steam_envios WHERE appid = ?", (appid,))}
    destino = pasta_760 / "remote" / appid / "screenshots"
    (destino / "thumbnails").mkdir(parents=True, exist_ok=True)
    do_jogo = prints.setdefault(appid, {})
    proximo = max((int(k) for k in do_jogo if k.isdigit()), default=-1) + 1
    resultado = {"enviados": 0, "pulados": 0, "backup": str(backup)}

    linhas = []
    for inicio in range(0, len(ids), 500):
        parte = ids[inicio:inicio + 500]
        linhas += banco.consultar(
            f"SELECT id, caminho, sha256, data_foto FROM arquivos WHERE id IN ({','.join('?' * len(parte))}) "
            "AND tipo = 'foto'", parte)
    for linha in sorted(linhas, key=lambda l: l["data_foto"] or 0):
        if linha["sha256"] in enviados_antes:
            resultado["pulados"] += 1
            continue
        try:
            with Image.open(linha["caminho"]) as bruta:
                imagem = ImageOps.exif_transpose(bruta).convert("RGB")
        except Exception:
            resultado["pulados"] += 1
            continue
        quando = datetime.datetime.fromtimestamp(linha["data_foto"] or time.time())
        n = 1
        while (destino / f"{quando:%Y%m%d%H%M%S}_{n}.jpg").exists():
            n += 1
        nome = f"{quando:%Y%m%d%H%M%S}_{n}.jpg"
        if Path(linha["caminho"]).suffix.lower() in (".jpg", ".jpeg"):
            shutil.copy2(linha["caminho"], destino / nome)    # JPG: sem reprocessar
        else:
            imagem.save(destino / nome, "JPEG", quality=95)
        miniatura = imagem.copy()
        miniatura.thumbnail((LARGURA_MINIATURA, LARGURA_MINIATURA * 10))
        miniatura.save(destino / "thumbnails" / nome, "JPEG", quality=90)
        do_jogo[str(proximo)] = {
            "type": "1",
            "filename": f"{appid}/screenshots/{nome}",
            "thumbnail": f"{appid}/screenshots/thumbnails/{nome}",
            "imported": "1",
            "width": str(imagem.width),
            "height": str(imagem.height),
            "gameid": appid,
            "creation": str(int(quando.timestamp())),
            "Permissions": permissoes,
            "hscreenshot": HANDLE_INVALIDO,
        }
        proximo += 1
        banco.conexao.execute("INSERT OR IGNORE INTO steam_envios (sha256, appid, arquivo) VALUES (?, ?, ?)",
                              (linha["sha256"], appid, nome))
        resultado["enviados"] += 1
    banco.conexao.commit()

    temporario = registro.with_suffix(".vdf.clio")
    temporario.write_text(escrever_vdf(dados), encoding="utf-8")
    temporario.replace(registro)
    return resultado


def buscar_jogos(termo: str) -> list[dict]:
    """[{appid, nome}]: link ou appid colado vem primeiro (com o nome da loja);
    senão, a busca da loja pelo nome."""
    import ssl

    import httpx
    import truststore

    contexto = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    appid = appid_de(termo)
    if appid:
        info = steam.jogos([appid]).get(appid, {})
        return [{"appid": appid, "nome": info.get("nome", appid)}]
    try:
        resposta = httpx.get("https://store.steampowered.com/api/storesearch/",
                             params={"term": termo, "cc": "br", "l": "portuguese"}, timeout=15, verify=contexto)
        itens = resposta.json().get("items", [])
    except (httpx.HTTPError, ValueError):
        return []
    return [{"appid": str(i["id"]), "nome": i["name"]} for i in itens[:8]]
