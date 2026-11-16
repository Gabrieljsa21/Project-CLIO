"""Capturas da Steam Cloud (pedido do usuário, 2026-11-14: "baixar e limpar as
capturas da nuvem pela HESTIA, comparando com <biblioteca>/Steam e pedindo
confirmação antes de apagar").

Divisão combinada com o usuário: a HESTIA (porta 8770) é a única que fala
com a conta da Steam; ela só lista, entrega a URL do original e apaga. A
CLIO compara, baixa, mostra e confirma. Contrato em Project-HESTIA,
docs/ARQUITETURA.md, "Capturas da Steam Cloud (0.11.0)".

Cada captura da nuvem casa com o HD por nome original + tamanho (a URL é o
original byte a byte; medido em 2026-11-14: 147 de 147). Situações:
- "hd": cópia em `Steam/` ou `.privado/Steam/` da biblioteca;
- "descartada": cópia só em `Clio/Descartadas` (o usuário descartou);
- "nuvem": só na nuvem, baixa para a pasta do jogo (adulto vai para a privada);
- "ignorada": não está no HD, mas a CLIO já copiou antes (descartada e
  apagada); não baixa de novo nem apaga.
Só apaga da nuvem o que tem cópia no HD que abre como imagem, conferida de
novo na hora de apagar.
"""

import json
import logging
import os
import socket
import ssl
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

import httpx
import truststore
from PIL import Image

from clio import biblioteca as estrutura
from clio import steam
from clio.banco import Banco
from clio.config import NOME_PASTA_SAIDA, PASTA_DADOS, URL_HESTIA
from clio.midia import data_do_nome
from clio.organizar import nome_livre

log = logging.getLogger("clio.nuvem")

APAGAR_POR_CHAMADA = 50          # limite da HESTIA
DOWNLOADS_PARALELOS = 4
PREFIXO_REGISTRO = "nuvem:"      # origem em steam_copias: "nuvem:<appid>/<nome>"
APAGAVEIS = {"hd", "descartada"}
ARQUIVO_LEITURA = PASTA_DADOS / "nuvem_steam.json"   # última leitura (a CLIO reinicia sem perder)
ESPERAS_PAGINA = (3, 10, 25)   # segundos entre tentativas (a HESTIA pode estar reiniciando)


class HestiaFora(RuntimeError):
    """HESTIA desligada ou sem login da Steam."""


class HestiaCaiu(HestiaFora):
    """Conexão recusada ou cortada: pode ser a HESTIA reiniciando."""


def hestia_no_ar() -> bool:
    """Teste barato (só abre a porta), para mostrar ou esconder a nuvem."""
    alvo = urlparse(URL_HESTIA)
    try:
        with socket.create_connection((alvo.hostname, alvo.port or 80), timeout=0.5):
            return True
    except OSError:
        return False


def _hestia(metodo: str, caminho: str, **kwargs) -> dict:
    try:
        resposta = httpx.request(metodo, URL_HESTIA + caminho, timeout=180, **kwargs)
    except httpx.HTTPError as erro:
        raise HestiaCaiu("HESTIA desligada. Ligue em Sentinelas, na bandeja da GAIA.") from erro
    dados = resposta.json() if resposta.content else {}
    if resposta.status_code == 401:
        raise HestiaFora(dados.get("erro") or "Entre com o QR na tela Steam da GAIA.")
    if resposta.status_code != 200:
        raise RuntimeError(dados.get("erro") or f"HESTIA respondeu {resposta.status_code}")
    return dados


def _pagina(numero: int) -> dict:
    """Uma página da nuvem, com novas tentativas se a HESTIA cair ou falhar
    (sem login não adianta repetir)."""
    for espera in (*ESPERAS_PAGINA, None):
        try:
            return _hestia("GET", "/capturas/nuvem", params={"pagina": numero})
        except HestiaFora as erro:
            if not isinstance(erro, HestiaCaiu) or espera is None:
                raise
        except RuntimeError:
            if espera is None:
                raise
        log.warning("Página %d da nuvem falhou; nova tentativa em %d s", numero, espera)
        time.sleep(espera)
    raise AssertionError("inalcançável")


def _indice_local(biblioteca: Path) -> dict[tuple[str, int], tuple[Path, bool]]:
    """(nome em minúsculas, bytes) -> (arquivo, está em Descartadas)."""
    pastas = [(biblioteca / steam.PASTA_STEAM, False),
              (biblioteca / estrutura.PASTA_PRIVADA / steam.PASTA_STEAM, False),
              (biblioteca / NOME_PASTA_SAIDA / "Descartadas" / steam.PASTA_STEAM, True)]
    indice: dict[tuple[str, int], tuple[Path, bool]] = {}
    for pasta, descartada in pastas:
        if not pasta.is_dir():
            continue
        for arquivo in pasta.rglob("*"):
            if arquivo.is_file():
                indice.setdefault((arquivo.name.lower(), arquivo.stat().st_size), (arquivo, descartada))
    return indice


def _ja_copiados(banco: Banco) -> set[tuple[str, str]]:
    """(appid, nome em minúsculas) de tudo que a CLIO já copiou: da pasta da
    Steam (`.../<appid>/screenshots/<nome>`) ou baixado da nuvem."""
    vistos = set()
    for linha in banco.consultar("SELECT origem FROM steam_copias"):
        origem = linha["origem"]
        if origem.startswith(PREFIXO_REGISTRO):
            appid, _, nome = origem[len(PREFIXO_REGISTRO):].partition("/")
        else:
            partes = Path(origem).parts
            if len(partes) < 3:
                continue
            appid, nome = partes[-3], partes[-1]
        vistos.add((appid, nome.lower()))
    return vistos


def _abre(arquivo: Path) -> bool:
    try:
        with Image.open(arquivo) as imagem:
            imagem.verify()
        return True
    except Exception:
        return False


def comparar(itens: list[dict], biblioteca: Path, banco: Banco) -> list[dict]:
    """Põe `situacao` e `local` (caminho da cópia no HD) em cada captura."""
    indice = _indice_local(biblioteca)
    copiados = _ja_copiados(banco)
    for item in itens:
        nome = (item.get("nome_arquivo") or "").lower()
        achado = indice.get((nome, item.get("bytes")))
        if achado:
            item["local"], descartada = str(achado[0]), achado[1]
            item["situacao"] = "descartada" if descartada else "hd"
        else:
            item["local"] = None
            item["situacao"] = "ignorada" if (str(item.get("appid")), nome) in copiados else "nuvem"
    return itens


def resumo(itens: list[dict]) -> dict:
    """Totais e uma linha por jogo (mais capturas primeiro)."""
    totais = {"nuvem": 0, "hd": 0, "descartada": 0, "ignorada": 0}
    por_jogo: dict[str, dict] = {}
    for item in itens:
        totais[item["situacao"]] += 1
        jogo = por_jogo.setdefault(str(item.get("appid")), {
            "appid": str(item.get("appid")), "jogo": item.get("jogo") or str(item.get("appid")),
            "total": 0, "hd": 0, "descartada": 0, "nuvem": 0, "ignorada": 0, "publicas": 0})
        jogo["total"] += 1
        jogo[item["situacao"]] += 1
        if item["situacao"] in APAGAVEIS and item.get("visibilidade") != "privada":
            jogo["publicas"] += 1
    jogos = sorted(por_jogo.values(), key=lambda j: (-j["total"], j["jogo"].lower()))
    return {"total": len(itens), **totais, "jogos": jogos}


def destino(biblioteca: Path, item: dict, info: dict) -> Path:
    """Mesma pasta que a importação da Steam usa (adulto vai para a privada)."""
    base = biblioteca / estrutura.PASTA_PRIVADA / steam.PASTA_STEAM if steam.privado(info) else biblioteca / steam.PASTA_STEAM
    return base / steam.nome_de_pasta(info.get("nome") or item.get("jogo") or str(item["appid"])) / item["nome_arquivo"]


def baixar_um(item: dict, alvo: Path, cliente: httpx.Client) -> Path:
    """Baixa para um .parte, confere o tamanho e só então dá o nome final."""
    alvo = nome_livre(alvo)
    alvo.parent.mkdir(parents=True, exist_ok=True)
    parte = alvo.with_name(alvo.name + ".parte")
    with cliente.stream("GET", item["url"]) as resposta:
        resposta.raise_for_status()
        with parte.open("wb") as saida:
            for bloco in resposta.iter_bytes(1 << 16):
                saida.write(bloco)
    if item.get("bytes") and parte.stat().st_size != item["bytes"]:
        parte.unlink(missing_ok=True)
        raise RuntimeError(f"tamanho diferente em {item['nome_arquivo']}")
    parte.replace(alvo)
    steam._acertar_data(alvo, data_do_nome(alvo.name))
    return alvo


class Nuvem:
    """Uma tarefa por vez (ler, baixar ou apagar), com andamento para a tela."""

    def __init__(self, banco: Banco, arquivo: Path | None = None):
        self.banco = banco
        self.arquivo = arquivo or ARQUIVO_LEITURA
        self.lock = threading.Lock()
        self.fase = "parada"          # parada | lendo | baixando | apagando
        self.feito = self.total = 0
        self.erro: str | None = None
        self.itens: list[dict] = []
        self.lido_em: str | None = None
        self.ultimo: dict | None = None   # resultado do último baixar/apagar
        self._thread: threading.Thread | None = None
        try:
            salvo = json.loads(self.arquivo.read_text(encoding="utf-8"))
            self.itens, self.lido_em = salvo["itens"], salvo["lido_em"]
        except (OSError, ValueError, KeyError):
            pass

    def _salvar(self) -> None:
        try:
            self.arquivo.write_text(json.dumps({"lido_em": self.lido_em, "itens": self.itens}, ensure_ascii=False),
                                    encoding="utf-8")
        except OSError:
            log.warning("Não deu para guardar a leitura da nuvem em %s", self.arquivo)

    @property
    def rodando(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def estado(self) -> dict:
        return {"fase": self.fase if self.rodando else "parada", "feito": self.feito, "total": self.total,
                "erro": self.erro, "lido_em": self.lido_em, "ultimo": self.ultimo,
                "resumo": resumo(self.itens) if self.itens else None}

    def _iniciar(self, fase: str, alvo, *args) -> None:
        with self.lock:
            if self.rodando:
                raise RuntimeError("A nuvem já está ocupada")
            self.fase, self.feito, self.total, self.erro = fase, 0, 0, None
            self._thread = threading.Thread(target=self._proteger, args=(alvo, *args), daemon=True)
            self._thread.start()

    def _proteger(self, alvo, *args) -> None:
        try:
            alvo(*args)
        except Exception as erro:
            log.exception("Nuvem da Steam")
            self.erro = str(erro)

    # --- ler ---------------------------------------------------------------
    def ler(self, biblioteca: Path) -> None:
        self._iniciar("lendo", self._ler, biblioteca)

    def _ler(self, biblioteca: Path) -> None:
        primeira = _pagina(1)
        self.total, itens = primeira["paginas"], list(primeira["itens"])
        self.feito = 1
        for pagina in range(2, primeira["paginas"] + 1):
            itens += _pagina(pagina)["itens"]
            self.feito = pagina
        vistos, unicos = set(), []
        for item in itens:   # a página pode repetir uma captura se outra foi enviada no meio da leitura
            if item["id"] not in vistos:
                vistos.add(item["id"])
                unicos.append(item)
        self.itens = comparar(unicos, biblioteca, self.banco)
        self.lido_em = datetime.now().isoformat(timespec="seconds")
        self._salvar()

    # --- baixar ------------------------------------------------------------
    def baixar(self, biblioteca: Path, ao_terminar=None) -> None:
        self._iniciar("baixando", self._baixar, biblioteca, ao_terminar)

    def _baixar(self, biblioteca: Path, ao_terminar) -> None:
        pendentes = [i for i in self.itens if i["situacao"] == "nuvem" and i.get("url") and i.get("nome_arquivo")]
        self.total = len(pendentes)
        info = steam.jogos(sorted({str(i["appid"]) for i in pendentes}))
        contexto = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        baixadas, falhas, alguma_privada = 0, [], False

        def um(item):
            dados = info.get(str(item["appid"]), {"nome": item.get("jogo")})
            return item, baixar_um(item, destino(biblioteca, item, dados), cliente), steam.privado(dados)

        with httpx.Client(verify=contexto, timeout=120, follow_redirects=True) as cliente, \
                ThreadPoolExecutor(DOWNLOADS_PARALELOS) as fila:
            futuros = [fila.submit(um, item) for item in pendentes]
            for futuro, item in zip(futuros, pendentes):
                try:
                    _, caminho, privada = futuro.result()
                except Exception as erro:
                    falhas.append({"id": item["id"], "motivo": str(erro)})
                    log.warning("Baixar %s: %s", item.get("nome_arquivo"), erro)
                else:
                    item["situacao"], item["local"] = "hd", str(caminho)
                    self.banco.executar("INSERT OR IGNORE INTO steam_copias (origem) VALUES (?)",
                                        (f"{PREFIXO_REGISTRO}{item['appid']}/{item['nome_arquivo']}",))
                    baixadas += 1
                    alguma_privada = alguma_privada or privada
                self.feito += 1
        if alguma_privada:
            estrutura.ocultar(biblioteca / estrutura.PASTA_PRIVADA)
        self.ultimo = {"acao": "baixar", "feitas": baixadas, "falhas": falhas}
        self._salvar()
        if baixadas and ao_terminar:
            ao_terminar()

    # --- apagar ------------------------------------------------------------
    def apagaveis(self, ids: list[str]) -> list[dict]:
        """Só as pedidas que têm cópia no HD que abre como imagem."""
        pedidos = {str(i) for i in ids}
        prontas = []
        for item in self.itens:
            if item["id"] in pedidos and item["situacao"] in APAGAVEIS and item.get("local"):
                local = Path(item["local"])
                if local.is_file() and local.stat().st_size == item.get("bytes") and _abre(local):
                    prontas.append(item)
        return prontas

    def ids_dos_jogos(self, appids: list[str], so_descartadas: bool = False) -> list[str]:
        """Capturas apagáveis dos jogos escolhidos na confirmação: com cópia no
        HD ou, com `so_descartadas`, só as que o usuário descartou na CLIO
        (a melhor de cada cena fica na Steam)."""
        jogos = {str(a) for a in appids}
        situacoes = {"descartada"} if so_descartadas else APAGAVEIS
        return [i["id"] for i in self.itens if str(i.get("appid")) in jogos and i["situacao"] in situacoes]

    def recomparar(self, biblioteca: Path) -> None:
        """Refaz a comparação com o HD sem ler a nuvem de novo (depois de
        descartar na revisão, por exemplo). Rápido: só lista as pastas."""
        if not self.rodando and self.itens:
            self.itens = comparar(self.itens, biblioteca, self.banco)
            self._salvar()

    def apagar(self, appids: list[str], so_descartadas: bool = False) -> None:
        self._iniciar("apagando", self._apagar, self.ids_dos_jogos(appids, so_descartadas))

    def apagar_excluidas(self, biblioteca: Path, locais: list[str]) -> None:
        """Depois do Excluir da revisão (pedido do usuário, 2026-11-16: "as q eu
        excluir, tem de excluir dentro da steam tbm"): lê a nuvem de novo e
        apaga as capturas cuja cópia acabou de ir para `Clio/Descartadas`."""
        self._iniciar("lendo", self._apagar_excluidas, biblioteca, locais)

    def _apagar_excluidas(self, biblioteca: Path, locais: list[str]) -> None:
        self._ler(biblioteca)
        alvo = {os.path.normcase(os.path.abspath(l)) for l in locais}
        ids = [i["id"] for i in self.itens if i["situacao"] == "descartada" and i.get("local")
               and os.path.normcase(os.path.abspath(i["local"])) in alvo]
        self.fase, self.feito = "apagando", 0
        log.info("Excluídas na revisão: %d de %d estão na Steam Cloud", len(ids), len(locais))
        self._apagar(ids)

    def _apagar(self, ids: list[str]) -> None:
        prontas = self.apagaveis(ids)
        recusadas = [{"id": i, "motivo": "sem cópia no HD conferida"} for i in
                     sorted({str(x) for x in ids} - {p["id"] for p in prontas})]
        self.total = len(prontas)
        apagadas: list[str] = []
        falhas = list(recusadas)
        for inicio in range(0, len(prontas), APAGAR_POR_CHAMADA):
            lote = [p["id"] for p in prontas[inicio:inicio + APAGAR_POR_CHAMADA]]
            try:
                resposta = _hestia("POST", "/capturas/nuvem/apagar", json={"ids": lote})
            except Exception as erro:
                falhas += [{"id": i, "motivo": str(erro)} for i in lote]
                break
            apagadas += [str(i) for i in resposta.get("apagadas", [])]
            falhas += resposta.get("falhas", [])
            self.feito += len(lote)
        sumidas = set(apagadas)
        self.itens = [i for i in self.itens if i["id"] not in sumidas]
        self.ultimo = {"acao": "apagar", "feitas": len(apagadas), "falhas": falhas}
        self._salvar()
        log.info("Nuvem da Steam: %d apagadas, %d falhas", len(apagadas), len(falhas))
