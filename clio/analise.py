"""Análise de uma pasta, em segundo plano, com andamento para a interface.

Fases: ler a pasta > analisar arquivos novos ou alterados (hash, metadados,
miniatura, nitidez, CLIP) > aplicar as regras e gravar a categoria final.
"""

import json
import logging
import os
from collections import defaultdict
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

from clio import __version__, biblioteca as estrutura, cidades, classificacao, preferencias, steam, takeout as takeout_zip
from clio.banco import Banco
from clio.categorias import CATEGORIAS_TELA
from clio.config import (
    ARQUIVOS_SISTEMA,
    EXTENSOES_FOTO,
    EXTENSOES_VIDEO,
    NOME_PASTA_SAIDA,
    PASTA_MINIATURAS,
)
from clio.ia import Clip
from clio.midia import (analisar_foto, analisar_video, chave_takeout, data_do_nome, girar_arquivo, ler_json_takeout,
                        assinatura_pixels, luz_perdida, sha256_arquivo)

log = logging.getLogger("clio.analise")

LOTE = 32
COPIA_ALBUM = "copia_album"   # categoria oculta: cópia que o Takeout põe na pasta do álbum


def caminho_miniatura(sha: str) -> Path:
    return PASTA_MINIATURAS / sha[:2] / f"{sha}.jpg"


def tipo_do_arquivo(nome: str) -> str:
    extensao = os.path.splitext(nome)[1].lower()
    if extensao in EXTENSOES_FOTO:
        return "foto"
    if extensao in EXTENSOES_VIDEO:
        return "video"
    return "outro"


def varrer(raiz: Path, banco: Banco | None = None) -> tuple[list[Path], dict[str, dict], int]:
    """Arquivos da pasta e subpastas (menos `Clio/`), os .json do Takeout e
    quantos .json foram lidos de novo.

    Com o banco, cada .json só é relido se o tamanho ou a data mudaram
    (2026-12-06): ler os ~7 mil .json do Takeout a cada abertura levava
    2,5 min, quase todo o tempo da análise, e eles quase nunca mudam."""
    arquivos: list[Path] = []
    takeout: dict[str, dict] = {}
    cache = {}
    if banco is not None:
        cache = {r["caminho"]: r for r in banco.consultar(
            "SELECT caminho, tamanho, mtime, titulo, info FROM takeout_json WHERE caminho LIKE ?",
            (os.path.join(str(raiz), "%"),))}
    lidos: list[tuple] = []
    vistos: set[str] = set()
    for pasta, subpastas, nomes in os.walk(raiz):
        if Path(pasta) == raiz:
            subpastas[:] = [s for s in subpastas if s != NOME_PASTA_SAIDA]
        subpastas[:] = [s for s in subpastas if not s.startswith(".")]
        for nome in nomes:
            if nome.lower() in ARQUIVOS_SISTEMA or nome.startswith(".") or nome.endswith(".parcial"):
                continue
            caminho = Path(pasta) / nome
            if nome.lower().endswith(".json"):
                lido = _ler_json(caminho, cache, lidos)
                vistos.add(str(caminho))
                if lido:
                    titulo, info = lido
                    takeout[str(Path(pasta) / titulo).lower()] = info
                    continue
            arquivos.append(caminho)
    if banco is not None:
        sumidos = [(c,) for c in cache if c not in vistos]
        with banco.lock:
            banco.conexao.executemany("INSERT OR REPLACE INTO takeout_json (caminho, tamanho, mtime, titulo, info) "
                                      "VALUES (?, ?, ?, ?, ?)", lidos)
            banco.conexao.executemany("DELETE FROM takeout_json WHERE caminho = ?", sumidos)
            banco.conexao.commit()
    return arquivos, takeout, len(lidos)


def _ler_json(caminho: Path, cache: dict, lidos: list[tuple]) -> tuple[str, dict] | None:
    """`ler_json_takeout` com o cache do banco (pelo tamanho e pela data)."""
    try:
        info_arquivo = caminho.stat()
    except OSError:
        return None
    salvo = cache.get(str(caminho))
    if salvo is not None and salvo["tamanho"] == info_arquivo.st_size and salvo["mtime"] == info_arquivo.st_mtime:
        return (salvo["titulo"], json.loads(salvo["info"])) if salvo["titulo"] is not None else None
    lido = ler_json_takeout(caminho)
    lidos.append((str(caminho), info_arquivo.st_size, info_arquivo.st_mtime,
                  lido[0] if lido else None, json.dumps(lido[1]) if lido else None))
    return lido


class Analise:
    def __init__(self, banco: Banco, clip: Clip):
        self.banco = banco
        self.clip = clip
        self.raiz: Path | None = None
        self.fase = "parada"        # parada | importando | lendo | analisando | classificando | pronta | erro
        self.feito = 0
        self.total = 0
        self.detalhe = ""
        self.iniciada_em = 0.0
        self.resumo: dict | None = None   # última análise: novos, importados, total
        self._novos = 0
        self._thread: threading.Thread | None = None
        self._fila_lock = threading.Lock()
        self._fila_pendente = False
        self._fila_thread: threading.Thread | None = None

    @property
    def rodando(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def estado(self) -> dict:
        return {
            "fase": self.fase, "feito": self.feito, "total": self.total, "detalhe": self.detalhe,
            "raiz": str(self.raiz) if self.raiz else None,
            "resumo": self.resumo,
            "reclassificando": self._fila_thread is not None,
            "ia": {"estado": self.clip.estado, "dispositivo": self.clip.dispositivo, "detalhe": self.clip.detalhe},
        }

    def retomar(self, raiz: Path) -> None:
        """Servidor recém-aberto: a pasta já analisada vale como pronta (o
        resultado está no banco) até a próxima conferência."""
        if self.rodando or self.raiz is not None:
            return
        if self.banco.consultar("SELECT 1 FROM arquivos WHERE raiz = ? LIMIT 1", (str(raiz),)):
            self.raiz, self.fase = raiz, "pronta"

    def iniciar(self, raiz: Path) -> None:
        if self.rodando:
            raise RuntimeError("Já existe uma análise em andamento")
        self.raiz = raiz
        self.fase, self.feito, self.total, self.detalhe = "lendo", 0, 0, ""
        self._thread = threading.Thread(target=self._executar, args=(raiz,), daemon=True, name="clio-analise")
        self._thread.start()

    # ------------------------------------------------------------------
    def _executar(self, raiz: Path) -> None:
        self.iniciada_em = time.time()
        try:
            importados = self._importar_takeout(raiz)
            importados += self._importar_steam(raiz)
            self._arrumar_especiais(raiz)
            self.fase, self.feito, self.total, self.detalhe = "lendo", 0, 0, ""
            arquivos, takeout, jsons_relidos = varrer(raiz, self.banco)
            removidos = self._esquecer_removidos(raiz, arquivos)
            pendentes = self._pendentes(arquivos)
            self.fase, self.total = "analisando", len(pendentes)
            self.detalhe = f"{len(arquivos) - len(pendentes)} já analisados"
            if any(tipo_do_arquivo(p.name) == "foto" for p in pendentes):
                self.clip.carregar()   # se falhar, segue sem IA
            with ThreadPoolExecutor(max_workers=4) as executor:
                for inicio in range(0, len(pendentes), LOTE):
                    lote = pendentes[inicio:inicio + LOTE]
                    resultados = list(executor.map(lambda c: self._analisar_arquivo(c, raiz, takeout), lote))
                    self._aplicar_ia(resultados)
                    for dados in resultados:
                        dados.pop("_miniatura", None)
                        self.banco.salvar_arquivo(dados)
            ia_refeita = self._refazer_ia_se_mudou()
            cidades.baixar_se_faltar()   # uma vez: nome do destino das viagens (sem internet, segue sem)
            # Nada mudou desde a última vez que as regras desta versão rodaram
            # nesta pasta: o banco já está certo (as correções reclassificam na
            # hora), então não refaz grupos e categorias.
            assinatura = f"{__version__}|{raiz}"
            salva = self.banco.consultar("SELECT valor FROM estado WHERE chave = 'classificado'")
            mudou = bool(importados or removidos or pendentes or jsons_relidos or ia_refeita
                         or not salva or salva[0]["valor"] != assinatura)
            if mudou:
                self.fase, self.detalhe = "classificando", ""
                self._gravar_pessoas(raiz, takeout)
                self.reclassificar(raiz)
                self.banco.executar("INSERT OR REPLACE INTO estado (chave, valor) VALUES ('classificado', ?)",
                                    (assinatura,))
            self.resumo = {"quando": time.strftime("%Y-%m-%d %H:%M"), "novos": self._novos,
                           "importados": importados, "removidos": removidos, "total": len(arquivos),
                           "mudou": mudou}
            self.fase = "pronta"
            log.info("Análise de %s concluída em %.1fs (%s; %d .json relidos, %d pendentes, %d removidos)",
                     raiz, time.time() - self.iniciada_em, "reclassificada" if mudou else "sem mudança",
                     jsons_relidos, len(pendentes), removidos)
        except Exception as erro:
            log.exception("Falha na análise")
            self.fase, self.detalhe = "erro", str(erro)[:300]

    def _importar_steam(self, raiz: Path) -> int:
        """Prints novos da Steam vão para a biblioteca (os de jogo adulto, para
        a pasta privada). Só na biblioteca; sem Steam no PC, não faz nada."""
        prefs = preferencias.carregar()
        if not prefs["biblioteca"] or Path(prefs["biblioteca"]).resolve() != raiz.resolve():
            return 0
        self.fase, self.feito, self.total, self.detalhe = "importando", 0, 0, "Prints da Steam"

        def avancar():
            self.feito += 1

        try:
            resultado = steam.importar(raiz, ao_avancar=avancar, banco=self.banco)
        except Exception:
            log.exception("Falha ao importar os prints da Steam")
            return 0
        return resultado["copiados"]

    def _gravar_pessoas(self, raiz: Path, takeout: dict) -> None:
        """Pessoas marcadas no Google (lidas dos .json a cada varredura, que já
        lê todos) vão para a tabela `pessoas`, refeita por inteiro."""
        linhas = self.banco.consultar("SELECT id, caminho, nome FROM arquivos WHERE raiz = ?", (str(raiz),))
        registros = []
        for linha in linhas:
            caminho = Path(linha["caminho"])
            info = takeout.get(str(caminho.parent / chave_takeout(caminho.name)).lower())
            for nome in (info or {}).get("pessoas", []):
                registros.append((linha["id"], nome))
        ids = [l["id"] for l in linhas]
        with self.banco.lock:
            for inicio in range(0, len(ids), 500):
                parte = ids[inicio:inicio + 500]
                self.banco.conexao.execute(
                    f"DELETE FROM pessoas WHERE arquivo_id IN ({','.join('?' * len(parte))})", parte)
            self.banco.conexao.executemany("INSERT OR IGNORE INTO pessoas (arquivo_id, nome) VALUES (?, ?)", registros)
            self.banco.conexao.commit()

    def _arrumar_especiais(self, raiz: Path) -> None:
        """Lixeira e Pasta trancada já extraídas saem de `Google Fotos/`
        (só na biblioteca)."""
        prefs = preferencias.carregar()
        if prefs["biblioteca"] and Path(prefs["biblioteca"]).resolve() == raiz.resolve():
            movidos = estrutura.arrumar_pastas_especiais(raiz, self.banco)
            if any(movidos.values()):
                log.info("Pastas especiais: %s", movidos)

    def _importar_takeout(self, raiz: Path) -> int:
        """ZIPs novos do Takeout na pasta de downloads vão para a biblioteca
        antes da varredura. Só vale quando a pasta analisada é a biblioteca."""
        prefs = preferencias.carregar()
        if not prefs["biblioteca"] or Path(prefs["biblioteca"]).resolve() != raiz.resolve():
            return 0
        zips = takeout_zip.zips_pendentes(Path(prefs["pasta_takeout"]), self.banco)
        if not zips:
            return 0
        total = 0
        for z in zips:
            with zipfile.ZipFile(z) as arquivo_zip:
                total += len(takeout_zip.membros_de_fotos(arquivo_zip))
        self.fase, self.feito, self.total = "importando", 0, total
        self.detalhe = f"{len(zips)} ZIP(s) do Takeout"

        def avancar():
            self.feito += 1

        novos = 0
        for z in zips:
            try:
                novos += takeout_zip.importar(z, raiz, self.banco, avancar)
            except takeout_zip.ZipSuspeito as erro:   # os outros ZIPs e a análise seguem
                log.warning("%s não foi importado: %s", z.name, erro)
        return novos

    def _esquecer_removidos(self, raiz: Path, arquivos: list[Path]) -> int:
        existentes = {str(c) for c in arquivos}
        linhas = self.banco.consultar("SELECT id, caminho FROM arquivos WHERE raiz = ?", (str(raiz),))
        removidos = 0
        for linha in linhas:
            if linha["caminho"] not in existentes:
                self.banco.executar("DELETE FROM arquivos WHERE id = ?", (linha["id"],))
                removidos += 1
        return removidos

    def _pendentes(self, arquivos: list[Path]) -> list[Path]:
        conhecidos = {
            l["caminho"]: (l["tamanho"], l["mtime"], l["erro"], l["embedding"] is not None or l["tipo"] != "foto")
            for l in self.banco.consultar("SELECT caminho, tamanho, mtime, erro, embedding, tipo FROM arquivos")
        }
        pendentes = []
        self._novos = 0
        for caminho in arquivos:
            info = caminho.stat()
            atual = conhecidos.get(str(caminho))
            if atual is None:
                self._novos += 1
            ia_pendente = atual is not None and not atual[3] and self.clip.estado != "erro"
            if atual is None or atual[0] != info.st_size or atual[1] != info.st_mtime or atual[2] or ia_pendente:
                pendentes.append(caminho)
        return pendentes

    def _analisar_arquivo(self, caminho: Path, raiz: Path, takeout: dict) -> dict:
        info = caminho.stat()
        tipo = tipo_do_arquivo(caminho.name)
        dados = {
            "caminho": str(caminho), "raiz": str(raiz), "nome": caminho.name,
            "tamanho": info.st_size, "mtime": info.st_mtime, "tipo": tipo,
            "sha256": None, "dhash": None, "largura": None, "altura": None, "data_foto": None,
            "lat": None, "lng": None, "camera": None, "duracao": None, "nitidez": None,
            "embedding": None, "categoria_ia": None, "confianca": None, "erro": None,
        }
        try:
            dados["sha256"] = sha256_arquivo(caminho)
            if tipo == "foto":
                lido = analisar_foto(caminho, caminho_miniatura(dados["sha256"]))
            elif tipo == "video":
                lido = analisar_video(caminho, caminho_miniatura(dados["sha256"]))
            else:
                lido = {}
            dados["_miniatura"] = lido.pop("miniatura", None)
            dados.update(lido)
        except Exception as erro:
            dados["erro"] = f"{type(erro).__name__}: {erro}"[:200]
        extra = takeout.get(str(caminho.parent / chave_takeout(caminho.name)).lower())
        if extra:
            for chave in ("data_foto", "lat", "lng"):   # pessoas vão para a tabela própria
                if dados.get(chave) is None and extra.get(chave) is not None:
                    dados[chave] = extra[chave]
        if dados["data_foto"] is None:
            # Sem EXIF nem .json: a data do nome (prints da Steam, celular) vale
            # mais que a de modificação, que pode ser a do download.
            dados["data_foto"] = data_do_nome(caminho.name) or info.st_mtime
        self.feito += 1   # por arquivo, para a barra andar sem esperar o lote
        return dados

    def girar(self, arquivo_id: int, horario: bool) -> None:
        """Gira a foto no arquivo e refaz a análise só dela, para a tela já
        mostrar girada. Data, lugar e câmera ficam os de antes (podiam vir do
        .json do Takeout, que aqui não é lido)."""
        linhas = self.banco.consultar("SELECT * FROM arquivos WHERE id = ?", (arquivo_id,))
        if not linhas or linhas[0]["tipo"] != "foto":
            raise ValueError("Só fotos giram")
        antes = linhas[0]
        caminho = Path(antes["caminho"])
        girar_arquivo(caminho, horario)
        dados = self._analisar_arquivo(caminho, Path(antes["raiz"]), {})
        if dados["erro"]:
            raise ValueError(dados["erro"])
        for chave in ("data_foto", "lat", "lng", "camera"):
            if antes[chave] is not None:
                dados[chave] = antes[chave]
        if self.clip is not None:
            self._aplicar_ia([dados])
        dados.pop("_miniatura", None)
        self.banco.salvar_arquivo(dados)
        log.info("Foto girada (%s): %s", "horário" if horario else "anti-horário", caminho)

    def _refazer_ia_se_mudou(self) -> bool:
        """Prompts novos (categoria nova, renomeada ou ajustada) valem também
        para as fotos já analisadas: refaz a classificação com os vetores
        salvos, sem reabrir as fotos (segundos para a biblioteca toda)."""
        assinatura = Clip.assinatura()
        salva = self.banco.consultar("SELECT valor FROM estado WHERE chave = 'prompts_ia'")
        if salva and salva[0]["valor"] == assinatura:
            return False
        if not self.clip.carregar():
            return False
        linhas = self.banco.consultar("SELECT id, embedding, camera FROM arquivos WHERE embedding IS NOT NULL")
        if linhas:
            vetores = np.stack([np.frombuffer(l["embedding"], dtype=np.float32) for l in linhas])
            resultado = self.clip.classificar(vetores, [bool(l["camera"]) for l in linhas])
            with self.banco.lock:
                self.banco.conexao.executemany("UPDATE arquivos SET categoria_ia = ?, confianca = ? WHERE id = ?",
                                               [(c, p, l["id"]) for l, (c, p) in zip(linhas, resultado)])
                self.banco.conexao.commit()
        self.banco.executar("INSERT OR REPLACE INTO estado (chave, valor) VALUES ('prompts_ia', ?)", (assinatura,))
        log.info("IA: classificação refeita com os prompts novos (%d fotos)", len(linhas))
        return True

    def _aplicar_ia(self, resultados: list[dict]) -> None:
        if self.clip.estado != "pronta":
            return
        fotos = [d for d in resultados if d["tipo"] == "foto" and d.get("_miniatura") is not None]
        if not fotos:
            return
        try:
            embeddings = self.clip.embeddings([d["_miniatura"] for d in fotos])
            com_camera = [bool(d.get("camera")) for d in fotos]
            for dados, vetor, (categoria, confianca) in zip(fotos, embeddings, self.clip.classificar(embeddings, com_camera)):
                dados["embedding"] = vetor.astype(np.float32).tobytes()
                dados["categoria_ia"], dados["confianca"] = categoria, confianca
        except Exception:
            log.exception("Falha no CLIP; lote segue sem IA")

    # ------------------------------------------------------------------
    @staticmethod
    def resolver_copias(linhas: list[dict], raiz: Path, decisoes: dict,
                        chave_de: dict[int, str] | None = None) -> tuple[set, set, list]:
        """Arquivos idênticos (mesmo SHA-256, ou a mesma foto recomprimida pela
        `chave_de`): um fica como "oficial" e os outros são cópia de álbum
        (oculta, vira etiqueta) ou duplicata. Fica a de maior resolução
        (pedido do usuário, 2026-11-16: "priorizado a de melhor resolução");
        empatada, a origem abaixo e, na mesma origem, o maior arquivo (o
        original, não a cópia recomprimida).

        Oficial: o que o usuário manteve na revisão; senão o print da pasta
        Steam (o usuário guarda prints na Steam, não no Google), depois o da
        pasta "Fotos de AAAA", álbum, outra pasta e por último o do celular (o
        do Google traz o .json com data, GPS e pessoas). Devolve (duplicatas,
        cópias de álbum, [(id oficial, nome do álbum)])."""
        prioridade = {"steam": 0, "ano": 1, "album": 2, "outro": 3, "celular": 4}
        if chave_de is None:
            chave_de = {l["id"]: l["sha256"] for l in linhas if l["sha256"] and not l["erro"]}
        por_sha: dict[str, list[dict]] = defaultdict(list)
        for linha in linhas:
            if linha["id"] in chave_de:
                por_sha[chave_de[linha["id"]]].append(linha)
        duplicatas: set[int] = set()
        copias_album: set[int] = set()
        albuns: list[tuple[int, str]] = []
        for sha, grupo in por_sha.items():
            origens = {l["id"]: estrutura.origem(Path(l["caminho"]), raiz) for l in grupo}
            mantidos = decisoes.get(("duplicatas", sha), set()) & set(origens)
            candidatos = [l for l in grupo if l["id"] in mantidos] or grupo
            oficial = min(candidatos, key=lambda l: (-((l["largura"] or 0) * (l["altura"] or 0)),
                                                     prioridade[origens[l["id"]][0]], -(l["tamanho"] or 0), l["caminho"]))
            for linha in grupo:
                tipo, album = origens[linha["id"]]
                if album:
                    albuns.append((oficial["id"], album))
                if linha["id"] == oficial["id"] or linha["id"] in mantidos:
                    continue
                if tipo == "album":
                    copias_album.add(linha["id"])
                else:
                    duplicatas.add(linha["id"])
        return duplicatas, copias_album, albuns

    def _juntar_decisoes(self, tipo: str, novo_de: dict[int, str], antigo_de: dict[int, str], decisoes: dict,
                         exigir_todas: bool, fora: set[int] = frozenset()) -> None:
        """Grupos que viraram um só levam junto o que já foi revisado: fica o
        que foi mantido em alguma das partes.

        Rajadas (`exigir_todas`): se alguma parte não estava decidida, o grupo
        volta para a revisão (o usuário ainda não viu aquelas fotos).
        Duplicatas: a cópia recomprimida que chegou entra na decisão e sai.
        `fora`: ids que nunca vão para "descartar" (cópias de álbum)."""
        antigos: dict[str, set[str]] = defaultdict(set)
        membros: dict[str, set[int]] = defaultdict(set)
        for arquivo, novo in novo_de.items():
            membros[novo].add(arquivo)
            if antigo_de.get(arquivo) is not None:
                antigos[novo].add(antigo_de[arquivo])
        atuais = set(novo_de.values())
        for chave, chaves in antigos.items():
            if chaves <= {chave}:
                continue
            decididas = [k for k in chaves if (tipo, k) in decisoes]
            if not decididas:
                continue
            vale = not exigir_todas or len(decididas) == len(chaves)
            manter = set().union(*(decisoes[(tipo, k)] for k in decididas)) & membros[chave]
            for k in chaves | {chave}:
                if k == chave or k not in atuais:
                    decisoes.pop((tipo, k), None)
                    self.banco.executar("DELETE FROM revisoes WHERE tipo = ? AND chave = ? AND aplicada = 0", (tipo, k))
            if vale:
                decisoes[(tipo, chave)] = manter
                self.banco.executar(
                    "INSERT INTO revisoes (tipo, chave, manter, descartar, aplicada) VALUES (?, ?, ?, ?, 0) "
                    "ON CONFLICT(tipo, chave) DO UPDATE SET manter = excluded.manter, descartar = excluded.descartar, aplicada = 0",
                    (tipo, chave, json.dumps(sorted(manter)), json.dumps(sorted(membros[chave] - manter - fora))))
            log.info("%s: grupos %s juntados em %s (%s)", tipo, sorted(chaves), chave,
                     "decisões somadas" if vale else "volta para a revisão")

    @staticmethod
    def _diferenca_pixels():
        """Diferença média de pixels entre as miniaturas de duas fotos (com
        cache só durante uma reclassificação; poucas centenas de pares)."""
        cache: dict[str, np.ndarray | None] = {}

        def assinatura(sha: str):
            if sha not in cache:
                try:
                    with Image.open(caminho_miniatura(sha)) as imagem:
                        cache[sha] = assinatura_pixels(imagem)
                except OSError:
                    cache[sha] = None
            return cache[sha]

        def diferenca(a: dict, b: dict) -> float:
            va, vb = assinatura(a["sha256"]), assinatura(b["sha256"])
            return float("inf") if va is None or vb is None else float(np.abs(va - vb).mean())
        return diferenca

    def luz_perdida(self, sha_de: dict[int, str]) -> dict[int, float]:
        """Exposição das fotos (pela miniatura, com cache por SHA na tabela
        `exposicao`). Só as dos grupos de quase iguais: é lá que ela decide."""
        cache = {r["sha256"]: r["perdida"] for r in self.banco.consultar("SELECT sha256, perdida FROM exposicao")}
        novas = []
        for sha in set(sha_de.values()) - set(cache):
            try:
                with Image.open(caminho_miniatura(sha)) as imagem:
                    cache[sha] = luz_perdida(imagem)
            except OSError:
                continue
            novas.append((sha, cache[sha]))
        if novas:
            with self.banco.lock:
                self.banco.conexao.executemany("INSERT OR REPLACE INTO exposicao (sha256, perdida) VALUES (?, ?)", novas)
                self.banco.conexao.commit()
            log.info("exposição calculada de %d miniaturas", len(novas))
        return {i: cache[s] for i, s in sha_de.items() if s in cache}

    def reclassificar_depois(self, raiz: Path) -> None:
        """Reclassifica em segundo plano (uma correção manual respondia só
        depois dos ~13 s da reclassificação, e a CLIO inteira esperava).
        Pedidos seguidos viram uma reclassificação só, depois do último."""
        with self._fila_lock:
            self._fila_pendente = True
            if self._fila_thread is not None:
                return
            self._fila_thread = threading.Thread(target=self._fila, args=(raiz,), daemon=True, name="clio-reclassificar")
            self._fila_thread.start()

    def _fila(self, raiz: Path) -> None:
        while True:
            with self._fila_lock:
                if not self._fila_pendente:
                    self._fila_thread = None
                    return
                self._fila_pendente = False
            try:
                self.reclassificar(raiz)
            except Exception:
                log.exception("Falha ao reclassificar em segundo plano")

    def reclassificar(self, raiz: Path) -> None:
        """Aplica as regras sobre o que está no banco (rápido, sem abrir arquivos).
        Também roda depois de uma correção manual."""
        linhas = [dict(l) for l in self.banco.consultar(
            "SELECT * FROM arquivos WHERE raiz = ? ORDER BY data_foto, caminho", (str(raiz),))]
        for linha in linhas:
            if linha["embedding"] is not None:
                linha["embedding"] = np.frombuffer(linha["embedding"], dtype=np.float32)

        decisoes = {
            (r["tipo"], r["chave"]): set(json.loads(r["manter"]))
            for r in self.banco.consultar("SELECT tipo, chave, manter FROM revisoes WHERE aplicada = 0")
        }
        copia = classificacao.chaves_de_copia(linhas, self._diferenca_pixels())
        antes = {r["sha256"]: r["grupo"] for r in self.banco.consultar("SELECT sha256, grupo FROM copias")}
        sha_de = {l["id"]: l["sha256"] for l in linhas if l["id"] in copia}
        recomprimidas = {copia[i] for i, s in sha_de.items() if copia[i] != s}   # só nelas a decisão pode mudar
        album = {l["id"] for l in linhas if copia.get(l["id"]) in recomprimidas
                 and estrutura.origem(Path(l["caminho"]), raiz)[0] == "album"}
        self._juntar_decisoes("duplicatas", copia, {i: antes.get(s, s) for i, s in sha_de.items()}, decisoes,
                              exigir_todas=False, fora=album)
        with self.banco.lock:   # sem apagar as que saíram da biblioteca: o Limpar Google ainda precisa delas
            self.banco.conexao.executemany("INSERT OR REPLACE INTO copias (sha256, grupo) VALUES (?, ?)",
                                           {(s, copia[i]) for i, s in sha_de.items() if copia[i] != s})
            self.banco.conexao.executemany("DELETE FROM copias WHERE sha256 = ?",
                                           {(s,) for i, s in sha_de.items() if copia[i] == s and s in antes})
            self.banco.conexao.commit()
        duplicatas, copias_album, albuns = self.resolver_copias(linhas, raiz, decisoes, copia)

        from clio import revisao   # import tardio: revisao importa analise
        sobras = set(revisao.sobras(self.banco, raiz))   # cópias de fotos já excluídas: vão no próximo Excluir
        if sobras:
            log.info("quase_iguais: %d cópias de fotos já excluídas esperam o próximo Excluir", len(sobras))
        fotos = [l for l in linhas if l["tipo"] == "foto" and not l["erro"]
                 and l["id"] not in duplicatas and l["id"] not in copias_album and l["id"] not in sobras]
        soltas = {l["id"] for l in fotos if l["categoria_ia"] not in CATEGORIAS_TELA
                  and estrutura.origem(Path(l["caminho"]), raiz)[0] != "steam"
                  and not classificacao.parece_print(l["nome"], l["camera"], l["largura"], l["altura"])}
        grupos = classificacao.agrupar_rajadas(fotos, soltas)
        self._juntar_decisoes("quase_iguais", {i: str(g) for i, g in grupos.items()},
                              {l["id"]: str(l["grupo_rajada"]) for l in linhas if l["grupo_rajada"] is not None},
                              decisoes, exigir_todas=True)
        # Rajada que deixou de existir (era o print e a própria cópia, agora
        # duplicata): a decisão dela não pode descartar nada às escondidas.
        atuais = {str(g) for g in grupos.values()}
        for _, chave in [d for d in decisoes if d[0] == "quase_iguais" and d[1] not in atuais]:
            decisoes.pop(("quase_iguais", chave))
            self.banco.executar("DELETE FROM revisoes WHERE tipo = 'quase_iguais' AND chave = ? AND aplicada = 0", (chave,))
            log.info("quase_iguais: decisão do grupo %s apagada (o grupo não existe mais)", chave)
        luz = self.luz_perdida({l["id"]: l["sha256"] for l in fotos if l["id"] in grupos and l["sha256"]})
        melhores = classificacao.melhores_das_rajadas(fotos, grupos, luz)
        membros_de: dict[int, set[int]] = defaultdict(set)
        for i, g in grupos.items():
            membros_de[g].add(i)
        etiquetadas = {r["sha256"] for r in self.banco.consultar("SELECT sha256 FROM parecidas_mantidas")}
        mantidas_antes = {l["id"] for l in fotos if l["sha256"] in etiquetadas}
        voltam = escondidos = 0
        for grupo, membros in membros_de.items():
            mantidas = decisoes.get(("quase_iguais", str(grupo)))
            if mantidas is not None:   # rajada já revisada: vale o que o usuário manteve (vazio = "Descartar todas")
                melhores = (melhores - membros) | (mantidas & membros)
            elif membros & mantidas_antes:
                # Fotos já mantidas numa revisão (etiqueta "parecidas mantidas")
                # ficam; o grupo só volta se tem foto que o usuário ainda não
                # viu, e ela vem para a revisão com as mantidas como sugestão.
                melhores = (melhores - membros) | (membros & mantidas_antes)
                novas = membros - mantidas_antes
                if novas:
                    voltam += 1
                    log.info("quase_iguais: grupo %s volta, fotos novas %s junto das mantidas %s",
                             grupo, sorted(novas), sorted(membros & mantidas_antes))
                else:
                    escondidos += 1
        log.info("quase_iguais: %d grupos, %d escondidos (só parecidas mantidas), %d voltam com foto nova",
                 len(membros_de), escondidos, voltam)
        casa = classificacao.calcular_casa([(l["lat"], l["lng"]) for l in fotos if l["lat"] is not None])

        with self.banco.lock:
            ids_raiz = [l["id"] for l in linhas]
            for inicio in range(0, len(ids_raiz), 500):
                parte = ids_raiz[inicio:inicio + 500]
                self.banco.conexao.execute(
                    f"DELETE FROM albuns WHERE arquivo_id IN ({','.join('?' * len(parte))})", parte)
            self.banco.conexao.executemany("INSERT OR IGNORE INTO albuns (arquivo_id, nome) VALUES (?, ?)", albuns)
            mudancas = []
            for linha in linhas:
                if linha["id"] in copias_album:
                    categoria = COPIA_ALBUM
                elif linha["id"] in sobras:
                    categoria = "quase_iguais"
                else:
                    categoria = classificacao.categoria_final(
                        linha,
                        duplicata=linha["id"] in duplicatas,
                        rajada_descartada=linha["id"] in grupos and linha["id"] not in melhores,
                        casa=casa,
                        steam=estrutura.origem(linha["caminho"], raiz)[0] == "steam",
                        whatsapp=estrutura.do_whatsapp(linha["caminho"], raiz),
                    )
                if (categoria, grupos.get(linha["id"])) != (linha["categoria"], linha["grupo_rajada"]):
                    mudancas.append((categoria, grupos.get(linha["id"]), linha["id"]))
            # Só as que mudaram, de uma vez (uma UPDATE por arquivo custava ~1,5 s).
            self.banco.conexao.executemany("UPDATE arquivos SET categoria = ?, grupo_rajada = ? WHERE id = ?", mudancas)
            self.banco.conexao.commit()
