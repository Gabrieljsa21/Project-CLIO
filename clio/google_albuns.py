"""Lado do Google Fotos (pedido do usuário, 2026-12-06: "O Lado do Google
Fotos acho dahora, pode fazer", com Álbuns e Enviar fotos).

- **Álbuns**: cada coleção da CLIO e cada jogo vira um álbum no Google Fotos.
  A CLIO só acrescenta: nunca tira foto de álbum nem apaga álbum.
- **Enviar**: as fotos que não estão no Google vão para lá, para o Google
  marcar os rostos (o Takeout traz as marcações de volta). Duas levas, que o
  usuário escolhe: as que faltam para os álbuns e as de pessoas, momentos e
  lugares do celular e do WhatsApp.

Como a CLIO sabe o que está no Google: a busca `swbisb` da página acha o item
pelo SHA-1 do arquivo (o hash do original enviado; conferido em 2026-12-06
com fotos do Takeout, inclusive editadas). Sem Takeout e sem ler a
biblioteca do Google inteira. O resultado fica em `google_remoto`.

Nome do álbum de cada foto de uma coleção: o álbum do Google de onde a
coleção veio (o da edição do ano da foto, "RDPA 2025", quando há várias);
sem álbum de origem, ou sem edição daquele ano, um álbum com o nome da
coleção. Jogo: o nome do jogo.
"""

import base64
import datetime
import hashlib
import json
import logging
import time
import unicodedata
from collections import defaultdict
from pathlib import Path

from clio import biblioteca as estrutura
from clio import categorias, colecoes, jogos
from clio.banco import Banco

log = logging.getLogger("clio.google_albuns")

HASH_POR_VEZ = 100          # swbisb com 80 hashes respondeu em 0,6 s
ADICIONAR_POR_VEZ = 200
ENVIAR_POR_VEZ = 20
GRUPOS_ENVIO = {"pessoas", "momentos", "lugares"}
FORA = ("copia_album", "duplicatas")   # mesmo item de outra linha
JA_TEM_ALBUM = 0.8          # fração das fotos de um jogo já num álbum de coleção


def sha1_b64(caminho: str) -> str:
    resumo = hashlib.sha1()
    with open(caminho, "rb") as entrada:
        for bloco in iter(lambda: entrada.read(1 << 20), b""):
            resumo.update(bloco)
    return base64.b64encode(resumo.digest()).decode()


def dedup_do_sha1(sha1: str) -> str:
    """O dedup key do Google é o SHA-1 do original em base64 de URL, sem "="
    (conferido em 2026-12-06). Acha no álbum compartilhado as fotos de outra
    pessoa, que não estão na biblioteca do usuário (a busca não as vê)."""
    return sha1.replace("+", "-").replace("/", "_").rstrip("=")


def normal(texto: str) -> str:
    """Para casar nomes: sem acento, caixa e pontuação (o Takeout troca ":" e
    "/" do título do álbum por "_" e "-" no nome da pasta)."""
    sem = unicodedata.normalize("NFD", texto or "")
    return "".join(c for c in sem if c.isalnum()).casefold()


def candidatos(banco: Banco, raiz: str) -> tuple[dict[str, dict[str, dict]], list[dict]]:
    """({álbum: {sha256: linha}}, [linhas do celular e do WhatsApp para enviar])."""
    linhas = {l["id"]: dict(l) for l in banco.consultar(
        "SELECT id, caminho, sha256, tamanho, data_foto, categoria FROM arquivos WHERE raiz = ? "
        "AND tipo IN ('foto', 'video') AND sha256 IS NOT NULL AND categoria NOT IN (?, ?)", (raiz, *FORA))}
    biblioteca = Path(raiz)
    for linha in linhas.values():
        # Veio do Takeout: está no Google, mesmo quando a busca não acha (foto
        # de outra pessoa num álbum compartilhado). Nunca é enviada de novo.
        linha["takeout"] = estrutura.origem(linha["caminho"], biblioteca)[0] in ("ano", "album")
    por_arquivo, info = colecoes.calcular(banco, raiz)
    reais: dict[str, set[str]] = defaultdict(set)
    for l in banco.consultar("SELECT DISTINCT a.nome FROM albuns a JOIN arquivos f ON f.id = a.arquivo_id "
                             "WHERE f.raiz = ?", (raiz,)):
        reais[colecoes.nome_da_colecao(l["nome"])].add(l["nome"].strip())

    def album_da(colecao: str, linha: dict) -> str:
        nomes = sorted(set().union(*(reais.get(o, set()) for o in info[colecao]["originais"])))
        if linha["data_foto"] and len(nomes) > 1:
            ano = str(datetime.date.fromtimestamp(linha["data_foto"]).year)
            edicao = next((n for n in nomes if n.endswith(ano)), None)
            if edicao:
                return edicao
        return nomes[0] if len(nomes) == 1 else colecao

    alvos: dict[str, dict[str, dict]] = defaultdict(dict)
    for arquivo_id, nomes in por_arquivo.items():
        linha = linhas.get(arquivo_id)
        if linha:
            for colecao in nomes:
                alvos[album_da(colecao, linha)].setdefault(linha["sha256"], linha)
    por_jogo: dict[str, dict[str, dict]] = defaultdict(dict)
    for arquivo_id, jogo in jogos.calcular(banco, raiz).items():
        linha = linhas.get(arquivo_id)
        if linha and jogo:
            por_jogo[jogo].setdefault(linha["sha256"], linha)
    for jogo, membros in por_jogo.items():
        # Jogo que já tem álbum próprio ("B&S" para Blade & Soul) não ganha outro.
        if any(nome != colecoes.COLECAO_JOGOS and len(membros.keys() & outros.keys()) >= JA_TEM_ALBUM * len(membros)
               for nome, outros in alvos.items() if normal(nome) != normal(jogo)):
            continue
        alvos[jogo].update(membros)

    extra = []
    for linha in linhas.values():
        grupo = (categorias.POR_ID.get(linha["categoria"]) or {}).get("grupo")
        if grupo not in GRUPOS_ENVIO:
            continue
        if estrutura.origem(linha["caminho"], biblioteca)[0] == "celular" or estrutura.do_whatsapp(linha["caminho"], biblioteca):
            extra.append(linha)
    return dict(alvos), extra


class Lado:
    """Conferir o que está no Google, montar o plano e executá-lo, dentro de
    uma sessão do Chrome da CLIO. `tarefa` é a `Limpeza` (andamento)."""

    def __init__(self, banco: Banco, tarefa):
        self.banco = banco
        self.tarefa = tarefa
        self.plano: dict | None = None     # o que a tela mostra
        self._detalhe: dict = {}            # por álbum: chave, membros, dedups já dentro
        self._enviar: dict = {"albuns": {}, "celular": {}}

    def _remoto(self) -> dict[str, dict]:
        return {l["sha256"]: dict(l) for l in self.banco.consultar("SELECT * FROM google_remoto")}

    def _gravar(self, linhas: list[tuple]) -> None:
        with self.banco.lock:
            self.banco.conexao.executemany(
                "INSERT INTO google_remoto (sha256, sha1, media_key, dedup, conferido_em) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(sha256) DO UPDATE SET sha1 = excluded.sha1, media_key = excluded.media_key, "
                "dedup = excluded.dedup, conferido_em = excluded.conferido_em", linhas)
            self.banco.conexao.commit()

    def conferir(self, sessao, linhas: list[dict]) -> dict[str, dict]:
        """SHA-1 de quem ainda não tem (lido do HD uma vez) e busca no Google
        de quem não estava lá (as que já estavam não voltam a ser buscadas)."""
        remoto = self._remoto()
        sem_hash = {l["sha256"]: l for l in linhas if l["sha256"] not in remoto}
        pendentes = {l["sha256"] for l in linhas if not (remoto.get(l["sha256"]) or {}).get("media_key")}
        t = self.tarefa
        t.feito, t.total, t.passo = 0, len(sem_hash) + len(pendentes), "Lendo as fotos"
        novos = []
        for sha256, linha in sem_hash.items():
            try:
                novos.append((sha256, sha1_b64(linha["caminho"]), None, None, None))
            except OSError as erro:
                log.warning("Google: não leu %s: %s", linha["caminho"], erro)
                pendentes.discard(sha256)
            t.feito += 1
            if len(novos) >= 200:
                self._gravar(novos)
                novos = []
        self._gravar(novos)
        remoto = self._remoto()
        t.passo = "Procurando no Google"
        por_sha1 = {remoto[s]["sha1"]: s for s in pendentes if s in remoto}
        agora = datetime.datetime.now().isoformat(timespec="seconds")
        lista = list(por_sha1)
        achadas = 0
        for inicio in range(0, len(lista), HASH_POR_VEZ):
            lote = lista[inicio:inicio + HASH_POR_VEZ]
            achados = {a["sha1"]: a for a in sessao.avaliar(f"window.__clio.porHash({_json(lote)})", 120)}
            achadas += len(achados)
            self._gravar([(por_sha1[h], h, (achados.get(h) or {}).get("media_key"), (achados.get(h) or {}).get("dedup"), agora)
                          for h in lote])
            t.feito += len(lote)
        log.info("Google: %d lidas do HD, %d procuradas, %d achadas no Google", len(sem_hash), len(lista), achadas)
        return self._remoto()

    def planejar(self, sessao, raiz: str) -> dict:
        alvos, extra = candidatos(self.banco, raiz)
        todas = {s: l for membros in alvos.values() for s, l in membros.items()}
        todas.update({l["sha256"]: l for l in extra})
        remoto = self.conferir(sessao, list(todas.values()))
        no_google = lambda s: bool((remoto.get(s) or {}).get("media_key"))
        no_album = lambda s, dentro: s in remoto and (remoto[s]["dedup"] in dentro or dedup_do_sha1(remoto[s]["sha1"]) in dentro)

        self.tarefa.passo = "Lendo os álbuns do Google"
        albuns = sessao.avaliar("window.__clio.albuns()", 120)
        por_titulo: dict[str, dict] = {}
        for a in sorted(albuns, key=lambda a: (a["compartilhado"], -a["n"]), reverse=True):
            por_titulo[normal(a["titulo"])] = a   # o próprio e maior fica por último (vence)
        plano, self._detalhe = [], {}
        self.tarefa.feito, self.tarefa.total = 0, len(alvos)
        for nome in sorted(alvos, key=normal):
            membros = alvos[nome]
            existente = por_titulo.get(normal(nome))
            dentro = set(sessao.avaliar(f"window.__clio.itensDoAlbum({_json(existente['chave'])})", 300)) if existente else set()
            faltam = [s for s in membros if no_google(s) and not no_album(s, dentro)]
            sem = [s for s in membros if not no_google(s) and not no_album(s, dentro) and not membros[s]["takeout"]]
            self.tarefa.feito += 1
            if not faltam and not sem:
                continue
            self._detalhe[nome] = {"chave": existente["chave"] if existente else None, "membros": list(membros),
                                   "dentro": dentro, "faltam_enviar": set(sem)}
            plano.append({"nome": nome, "existe": bool(existente), "fotos": len(membros),
                          "adicionar": len(faltam), "sem_google": len(sem)})
        para_albuns = {s: todas[s] for d in self._detalhe.values() for s in d["faltam_enviar"]}
        celular = {l["sha256"]: l for l in extra if not no_google(l["sha256"]) and l["sha256"] not in para_albuns}
        self._enviar = {"albuns": para_albuns, "celular": celular}
        mb = lambda d: round(sum(l["tamanho"] for l in d.values()) / 2**20)
        self.plano = {"albuns": plano,
                      "enviar": {"albuns": {"n": len(para_albuns), "mb": mb(para_albuns)},
                                 "celular": {"n": len(celular), "mb": mb(celular)}},
                      "no_google": sum(1 for s in todas if no_google(s)), "total": len(todas)}
        log.info("Google: plano com %d álbuns, enviar %d para os álbuns e %d do celular e WhatsApp",
                 len(plano), len(para_albuns), len(celular))
        return self.plano

    def enviar(self, sessao, linhas: list[dict]) -> tuple[int, int]:
        """Envia em levas e confere cada leva pelo hash. (enviadas, falhas)."""
        remoto = self._remoto()
        t = self.tarefa
        t.feito, t.total, t.passo = 0, len(linhas), "Enviando ao Google"
        enviadas = falhas = 0
        for inicio in range(0, len(linhas), ENVIAR_POR_VEZ):
            lote = linhas[inicio:inicio + ENVIAR_POR_VEZ]
            por_sha1 = {remoto[l["sha256"]]["sha1"]: l["sha256"] for l in lote}
            achados: dict[str, dict] = {}
            try:
                if inicio:
                    sessao.recarregar()   # o painel de envio da leva anterior fica na frente do menu
                sessao.enviar_arquivos([str(Path(l["caminho"])) for l in lote])
            except Exception as erro:
                log.warning("Google: leva de %d não foi enviada: %s", len(lote), erro)
                falhas += len(lote)
                t.feito += len(lote)
                continue
            limite = time.time() + 120 + sum(l["tamanho"] for l in lote) / 2**20 * 3
            while len(achados) < len(por_sha1) and time.time() < limite:
                time.sleep(5)
                faltam = [h for h in por_sha1 if h not in achados]
                achados.update({a["sha1"]: a for a in sessao.avaliar(f"window.__clio.porHash({_json(faltam)})", 120)})
            agora = datetime.datetime.now().isoformat(timespec="seconds")
            self._gravar([(s, h, achados[h]["media_key"], achados[h]["dedup"], agora) for h, s in por_sha1.items() if h in achados])
            enviadas += len(achados)
            falhas += len(por_sha1) - len(achados)
            t.feito += len(lote)
            log.info("Google: leva de %d enviada, %d conferidas", len(lote), len(achados))
        return enviadas, falhas

    def executar(self, sessao, nomes: list[str], enviar_albuns: bool, enviar_celular: bool) -> dict:
        if self.plano is None:
            raise RuntimeError("Confira as fotos antes")
        escolhidos = [n for n in nomes if n in self._detalhe]
        linhas = []
        if enviar_albuns:
            linhas += [l for s, l in self._enviar["albuns"].items() if any(s in self._detalhe[n]["faltam_enviar"] for n in escolhidos)]
        if enviar_celular:
            linhas += list(self._enviar["celular"].values())
        enviadas, falhas = self.enviar(sessao, linhas) if linhas else (0, 0)

        remoto = self._remoto()
        t = self.tarefa
        t.feito, t.total, t.passo = 0, len(escolhidos), "Montando os álbuns"
        postas = criados = 0
        for nome in escolhidos:
            d = self._detalhe[nome]
            chaves = [remoto[s]["media_key"] for s in d["membros"] if (remoto.get(s) or {}).get("media_key")
                      and remoto[s]["dedup"] not in d["dentro"] and dedup_do_sha1(remoto[s]["sha1"]) not in d["dentro"]]
            if chaves:
                if not d["chave"]:
                    d["chave"] = sessao.avaliar(f"window.__clio.criarAlbum({_json(nome)})", 60)
                    criados += 1
                for inicio in range(0, len(chaves), ADICIONAR_POR_VEZ):
                    sessao.avaliar(f"window.__clio.adicionar({_json(chaves[inicio:inicio + ADICIONAR_POR_VEZ])}, "
                                   f"{_json(d['chave'])})", 120)
                d["dentro"] |= {remoto[s]["dedup"] for s in d["membros"] if (remoto.get(s) or {}).get("media_key")}
                postas += len(chaves)
                log.info("Google: %d fotos no álbum %s", len(chaves), nome)
            t.feito += 1
        self.plano = None
        return {"acao": "sincronizar", "enviadas": enviadas, "falhas": falhas, "postas": postas, "criados": criados}


def _json(valor) -> str:
    return json.dumps(valor, ensure_ascii=False)
