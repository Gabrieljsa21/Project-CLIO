"""Apagar no Google Fotos o que foi descartado na CLIO (pedido do usuário,
2026-11-14: "além da lista ela tem que conseguir apagar").

A API oficial do Google Fotos não apaga nada (e desde março de 2025 nem lê a
biblioteca). A CLIO apaga pela própria página do Google, num Chrome com
perfil só dela (`chrome_google.py`), usando a API interna da página (a do
Google Photos Toolkit, MIT): manda para a lixeira do Google, onde a foto
fica 60 dias. Sem extensão: o usuário só entra na conta uma vez (0.17.0;
a 0.16.0 usava uma extensão do Chrome).

De onde vem a lista: cada foto do Takeout tem um `.json` com o link dela no
Google (`"url": "https://photos.google.com/photo/<media key>"`), e esse
`.json` acompanha a foto até `Clio/Descartadas/Google Fotos/...`. Então a
lista são as descartadas que vieram do Google, agrupadas pela cópia que
continua na biblioteca (mesmo SHA-256: "Steam", "Celular"...), ou "Sem outra
cópia" (quase iguais descartadas). Nada é apagado sem o usuário marcar e
confirmar na CLIO; antes de apagar, a CLIO confere no Google se o nome de
cada foto bate com o do `.json`, e depois confere se entrou na lixeira.

Situações (tabela `google_lixeira`): `na_lixeira` (conferida) e `falha`
(com o motivo); sem linha = pendente.
"""

import hashlib
import json
import os
import logging
import re
import threading
import time
from datetime import datetime
from pathlib import Path

from clio import biblioteca as estrutura
from clio import chrome_google, google_albuns
from clio.banco import Banco
from clio.config import EXTENSOES_FOTO, EXTENSOES_VIDEO, NOME_PASTA_SAIDA

SEM_COPIA = "Sem outra cópia"
_MEDIA_KEY = re.compile(r"photos\.google\.com/(?:u/\d+/)?photo/([A-Za-z0-9_-]{20,})")
CONFERIR_POR_VEZ = 50
LIXEIRA_POR_VEZ = 100

log = logging.getLogger("clio.google_fotos")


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


def sha_com_cache(banco: Banco, arquivo: Path) -> str:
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


def _mapa_copias(banco: Banco, raiz: Path) -> tuple[dict[str, str], dict[str, list[str]]]:
    """({sha: grupo da cópia recomprimida}, {grupo: caminhos na biblioteca}).
    Uma consulta por listagem: a da view `arquivos_copia` por foto levava ~1 s
    cada (não usa índice), e a tela levava minutos (medido em 2026-12-06)."""
    grupo_de = {l["sha256"]: l["grupo"] for l in banco.consultar("SELECT sha256, grupo FROM copias")}
    caminhos: dict[str, list[str]] = {}
    for linha in banco.consultar("SELECT caminho, sha256 FROM arquivos WHERE raiz = ? AND sha256 IS NOT NULL "
                                 "ORDER BY rowid", (str(raiz),)):
        caminhos.setdefault(grupo_de.get(linha["sha256"], linha["sha256"]), []).append(linha["caminho"])
    return grupo_de, caminhos


def _onde_fica(mapa: tuple[dict[str, str], dict[str, list[str]]], raiz: Path, sha: str) -> str:
    """Rótulo da cópia que continua na biblioteca, ou SEM_COPIA."""
    # Também a mesma foto recomprimida (o print da Steam que o Google comprimiu).
    grupo_de, caminhos = mapa
    for caminho in caminhos.get(grupo_de.get(sha, sha), []):
        tipo, album = estrutura.origem(Path(caminho), raiz)
        if tipo == "album":
            continue   # cópia de álbum do Google é o mesmo item que vai para a lixeira
        return {"ano": "Google Fotos", "celular": "Celular", "steam": "Steam"}.get(tipo, "Biblioteca")
    return SEM_COPIA


# Lista sem a situação, reaproveitada enquanto as pastas de descartadas não
# mudam (ler ~400 .json e SHAs no HD externo leva segundos a cada abertura).
_cache: dict = {"assinatura": None, "itens": []}


def _varrer(pasta: Path) -> list[tuple[str, int, list[tuple[str, int, float]]]]:
    """[(pasta, data da pasta, [(nome, tamanho, data)])], pelo `os.scandir`:
    no Windows o tamanho e a data vêm da própria listagem, sem um acesso ao
    HD por arquivo."""
    resultado, pendentes = [], [str(pasta)]
    while pendentes:
        atual = pendentes.pop()
        try:
            entradas = list(os.scandir(atual))
            data = os.stat(atual).st_mtime_ns
        except OSError:
            continue
        arquivos = []
        for entrada in entradas:
            if entrada.is_dir(follow_symlinks=False):
                pendentes.append(entrada.path)
            elif entrada.is_file(follow_symlinks=False):
                info = entrada.stat(follow_symlinks=False)
                arquivos.append((entrada.name, info.st_size, info.st_mtime))
        resultado.append((atual, data, arquivos))
    return sorted(resultado)


def _base(banco: Banco, raiz: Path) -> list[dict]:
    pastas = _varrer(pasta_descartadas_google(raiz))
    assinatura = (str(raiz), banco.consultar("SELECT COUNT(*) AS n FROM copias")[0]["n"],
                  tuple((atual, len(arquivos), data) for atual, data, arquivos in pastas))
    if _cache["assinatura"] == assinatura:
        return _cache["itens"]
    itens, vistos = [], set()
    mapa = _mapa_copias(banco, raiz)
    extensoes = EXTENSOES_FOTO | EXTENSOES_VIDEO
    # Caches lidos de uma vez: na primeira abertura depois de ligar o PC, ler
    # 2.400 .json e SHAs no HD externo levava ~1 min (medido em 2026-12-06).
    hashes = {l["caminho"]: (l["tamanho"], l["mtime"], l["sha256"]) for l in banco.consultar("SELECT * FROM google_hash")}
    infos = {l["caminho"]: (l["tamanho"], l["mtime"], l["media_key"], l["titulo"])
             for l in banco.consultar("SELECT * FROM google_info")}
    novas = []
    for atual, _, arquivos in pastas:
        jsons = [nome for nome, _, _ in arquivos if nome.lower().endswith(".json")]
        for nome, tamanho, data in sorted(arquivos):
            if os.path.splitext(nome)[1].lower() not in extensoes:
                continue
            caminho = os.path.join(atual, nome)
            guardado = infos.get(caminho)
            if guardado and guardado[:2] == (tamanho, data):
                dados = {"media_key": guardado[2], "titulo": guardado[3]}
            else:
                dados = _do_json(Path(caminho), jsons)
                if dados:   # sem .json não guarda: ele pode chegar depois
                    novas.append((caminho, tamanho, data, dados["media_key"], dados["titulo"]))
            if not dados or dados["media_key"] in vistos:
                continue
            vistos.add(dados["media_key"])
            hash_guardado = hashes.get(caminho)
            sha = hash_guardado[2] if hash_guardado and hash_guardado[:2] == (tamanho, data) else sha_com_cache(banco, Path(caminho))
            itens.append({
                "media_key": dados["media_key"],
                "titulo": dados["titulo"],
                "caminho": caminho,
                "pasta": os.path.basename(atual),
                "fica": _onde_fica(mapa, raiz, sha),
            })
    if novas:
        with banco.lock:
            banco.conexao.executemany("INSERT OR REPLACE INTO google_info (caminho, tamanho, mtime, media_key, titulo) "
                                      "VALUES (?, ?, ?, ?, ?)", novas)
            banco.conexao.commit()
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


def registrar(banco: Banco, resultados: list[dict]) -> int:
    """Resultado por foto: [{"media_key", "ok": bool, "motivo"}]."""
    agora = datetime.now().isoformat(timespec="seconds")
    linhas = [("na_lixeira" if r.get("ok") else "falha", None if r.get("ok") else str(r.get("motivo") or "falhou"),
               agora, str(r["media_key"])) for r in resultados if r.get("media_key")]
    with banco.lock:
        banco.conexao.executemany(
            "INSERT INTO google_lixeira (situacao, motivo, atualizado_em, media_key) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(media_key) DO UPDATE SET situacao = excluded.situacao, motivo = excluded.motivo, "
            "atualizado_em = excluded.atualizado_em", linhas)
        banco.conexao.commit()
    return len(linhas)


class Limpeza:
    """Uma tarefa por vez no Chrome da CLIO (entrar, conferir a conta,
    apagar, conferir as fotos ou sincronizar os álbuns), com andamento para
    a tela."""

    def __init__(self, banco: Banco):
        self.banco = banco
        self.lock = threading.Lock()
        self.fase = "parada"          # parada | entrando | conferindo | apagando | planejando | sincronizando
        self.passo = ""
        self.feito = self.total = 0
        self.erro: str | None = None
        self.conta: dict | None = None   # {"logado", "conta"} da última conferência
        self.ultimo: dict | None = None
        self._thread: threading.Thread | None = None
        self.lado = google_albuns.Lado(banco, self)

    @property
    def rodando(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def estado(self) -> dict:
        return {"fase": self.fase if self.rodando else "parada", "feito": self.feito, "total": self.total,
                "passo": self.passo, "plano": self.lado.plano,
                "erro": self.erro, "conta": self.conta, "ultimo": self.ultimo,
                "chrome": chrome_google.achar_chrome() is not None}

    def _iniciar(self, fase: str, alvo, *args) -> None:
        with self.lock:
            if self.rodando:
                raise RuntimeError("O Google Fotos já está ocupado")
            self.fase, self.feito, self.total, self.erro, self.passo = fase, 0, 0, None, ""
            self._thread = threading.Thread(target=self._proteger, args=(alvo, *args), daemon=True)
            self._thread.start()

    def _proteger(self, alvo, *args) -> None:
        inicio = time.time()
        try:
            alvo(*args)
        except chrome_google.SemLogin as erro:   # esperado: a tela mostra "Entrar no Google"
            log.warning("Google Fotos: %s parou: %s", self.fase, erro)
            self.erro = str(erro)
        except Exception as erro:
            log.exception("Google Fotos: %s falhou", self.fase)
            self.erro = str(erro)
        log.info("Google Fotos: %s terminou em %.0f s", self.fase, time.time() - inicio)

    # --- conta -------------------------------------------------------------
    def conferir_conta(self) -> None:
        self._iniciar("conferindo", self._conferir)

    def _conferir(self) -> None:
        with chrome_google.Sessao() as sessao:
            self.conta = sessao.conta()
        log.info("Google Fotos: conta conferida: %s, logado=%s", self.conta.get("conta"), self.conta.get("logado"))

    def entrar(self) -> None:
        """Abre o Chrome da CLIO para o usuário entrar; quando ele fecha a
        janela, confere se o login ficou."""
        self._iniciar("entrando", self._entrar)

    def _entrar(self) -> None:
        janela = chrome_google.abrir_login()
        log.info("Google Fotos: janela de login aberta (pid %s)", janela.pid)
        janela.wait()
        log.info("Google Fotos: janela de login fechada")
        self.fase = "conferindo"
        self._conferir()

    # --- apagar ------------------------------------------------------------
    def apagar(self, banco_raiz: Path, chaves: list[str]) -> None:
        validas = {i["media_key"]: i for i in listar(self.banco, banco_raiz)["itens"] if i["situacao"] != "na_lixeira"}
        itens = [{"media_key": c, "titulo": validas[c]["titulo"]} for c in dict.fromkeys(chaves) if c in validas]
        if not itens:
            raise RuntimeError("Nada marcado para apagar")
        self._iniciar("apagando", self._apagar, itens)

    def _apagar(self, itens: list[dict]) -> None:
        self.total = len(itens)
        resultados: list[dict] = []
        log.info("Google Fotos: apagar %d (pedido do usuário)", len(itens))
        with chrome_google.Sessao() as sessao:
            self.conta = sessao.conta()
            log.info("Google Fotos: conta %s, logado=%s", self.conta.get("conta"), self.conta.get("logado"))
            if not self.conta.get("logado"):
                raise chrome_google.SemLogin("Entre no Google pela CLIO antes")
            prontos = []
            for inicio in range(0, len(itens), CONFERIR_POR_VEZ):
                lote = itens[inicio:inicio + CONFERIR_POR_VEZ]
                conferidos = sessao.avaliar(f"window.__clio.conferir({json.dumps(lote)})", 300)
                fora = sum(1 for r in conferidos if r.get("fora"))
                recusados = [r for r in conferidos if not r.get("dedup") and not r.get("ok")]
                log.info("Google Fotos: conferidas %d (prontas %d, já fora do Google %d, recusadas %d)",
                         len(conferidos), len(conferidos) - fora - len(recusados), fora, len(recusados))
                for r in recusados[:5]:
                    log.info("Google Fotos: recusada %s: %s", r.get("media_key"), r.get("motivo"))
                for r in conferidos:
                    if r.get("dedup"):
                        prontos.append(r)
                    else:
                        resultados.append(r)
                        self.feito += 1
            for inicio in range(0, len(prontos), LIXEIRA_POR_VEZ):
                lote = prontos[inicio:inicio + LIXEIRA_POR_VEZ]
                try:
                    sessao.avaliar(f"window.__clio.lixeira({json.dumps([p['dedup'] for p in lote])})", 120)
                    conferidas = sessao.avaliar(f"window.__clio.naLixeira({json.dumps([p['media_key'] for p in lote])})", 300)
                except Exception as erro:
                    conferidas = [{"media_key": p["media_key"], "ok": False, "motivo": f"lixeira: {erro}"} for p in lote]
                registrar(self.banco, conferidas)   # grava a cada lote: se cair no meio, o feito fica
                falhas = [c for c in conferidas if not c.get("ok")]
                log.info("Google Fotos: lote de %d para a lixeira, %d conferidas, %d falhas%s", len(lote),
                         len(conferidas) - len(falhas), len(falhas), f" (ex.: {falhas[0].get('motivo')})" if falhas else "")
                resultados += conferidas
                self.feito += len(lote)
        registrar(self.banco, [r for r in resultados if not r.get("dedup")])   # as já fora e as recusadas
        feitas = sum(1 for r in resultados if r.get("ok"))
        self.ultimo = {"acao": "apagar", "feitas": feitas, "falhas": len(resultados) - feitas}
        log.info("Google Fotos: %d na lixeira, %d falhas", feitas, len(resultados) - feitas)

    # --- lado do Google: álbuns e envio (0.47.0) ---------------------------
    def _sessao_logada(self):
        sessao = chrome_google.Sessao()
        self.conta = sessao.conta()
        if not self.conta.get("logado"):
            sessao.fechar()
            raise chrome_google.SemLogin("Entre no Google pela CLIO antes")
        return sessao

    def planejar(self, raiz: Path) -> None:
        """Confere o que está no Google e monta o plano (nada muda lá).

        Sem login na última conferência, avisa na hora: abrir o Chrome só
        para descobrir isso levava de 24 a 27 s (2026-12-06). Entrar pela
        CLIO confere a conta de novo e libera."""
        with self.lock:
            if not self.rodando and self.conta is not None and not self.conta.get("logado"):
                self.erro = str(chrome_google.SemLogin("Entre no Google pela CLIO antes"))
                log.info("Google Fotos: planejar pulado, sem login na última conferência")
                return
        self._iniciar("planejando", self._planejar, str(raiz))

    def _planejar(self, raiz: str) -> None:
        with self._sessao_logada() as sessao:
            self.lado.planejar(sessao, raiz)

    def sincronizar(self, nomes: list[str], enviar_albuns: bool, enviar_celular: bool) -> None:
        if self.lado.plano is None:
            raise RuntimeError("Confira as fotos antes")
        self._iniciar("sincronizando", self._sincronizar, nomes, enviar_albuns, enviar_celular)

    def _sincronizar(self, nomes, enviar_albuns, enviar_celular) -> None:
        log.info("Google Fotos: sincronizar %d álbuns, enviar álbuns=%s, celular=%s (pedido do usuário)",
                 len(nomes), enviar_albuns, enviar_celular)
        with self._sessao_logada() as sessao:
            self.ultimo = self.lado.executar(sessao, nomes, enviar_albuns, enviar_celular)
        log.info("Google Fotos: %s", self.ultimo)
