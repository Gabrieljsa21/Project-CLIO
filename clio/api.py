"""API HTTP e a interface web (servida em http://127.0.0.1:8795)."""

import datetime
import hashlib
import json
import logging
import subprocess
import threading
import time
import webbrowser
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from clio import __version__, agenda, aniversarios, colecoes, google_fotos, jogos, nuvem, olhos, preferencias, revisao, steam, steam_envio
from clio.analise import Analise, caminho_miniatura
from clio.banco import Banco
from clio import categorias
from clio.categorias import POR_ID, catalogo_publico
from clio.config import CAMINHO_BANCO, NOME_PASTA_SAIDA, PASTA_DADOS, PASTA_WEB
from clio.guarda_local import GuardaASGI
from clio.ia import Clip
from clio.organizar import Organizador
from clio.seletor import escolher_pasta

log_api = logging.getLogger("clio.api")
log_tela = logging.getLogger("clio.tela")


class PedidoPasta(BaseModel):
    caminho: str


class PedidoOrganizar(BaseModel):
    modo: str


class PedidoGirar(BaseModel):
    horario: bool = True


class PedidoDesfazer(BaseModel):
    lote: int | None = None   # o lote que a confirmação mostrou


class PedidoDecisao(BaseModel):
    chave: str
    manter: list[int]


class PedidoAjuste(BaseModel):
    originais: list[str]
    nome: str | None = None
    oculta: bool | None = None
    divisao: str | None = None


class PedidoFotosColecao(BaseModel):
    incluir: list[int]
    recusar: list[int] = []


class PedidoDias(BaseModel):
    dias: list[str]
    incluir: bool


class PedidoAniversario(BaseModel):
    dias: list[str]
    pessoa: str | None = None
    status: str


class PedidoMelhores(BaseModel):
    ids: list[int]
    n: int = colecoes.MELHORES_PADRAO


class PedidoJogo(BaseModel):
    ids: list[int]
    jogo: str | None = None


class PedidoEnvioSteam(BaseModel):
    ids: list[int]
    appid: str


class PedidoNuvem(BaseModel):
    appids: list[str]
    so_descartadas: bool = False


class PedidoAceitar(BaseModel):
    origem: str | None = None   # manter a cópia desta origem ("Steam", "Google Fotos"...)


class PedidoGoogle(BaseModel):
    chaves: list[str]


class PedidoSincronia(BaseModel):
    albuns: list[str]
    enviar_albuns: bool = False
    enviar_celular: bool = False


class PedidoLog(BaseModel):
    nivel: str = "info"
    texto: str


class PedidoNovaCategoria(BaseModel):
    nome: str
    grupo: str


class PedidoIds(BaseModel):
    ids: list[int]


class PedidoCategoria(BaseModel):
    ids: list[int]
    categoria: str | None   # None devolve a decisão para a IA


def _validar_pasta(caminho: str) -> Path:
    pasta = Path(caminho).expanduser()
    if not pasta.is_dir():
        raise HTTPException(400, "Pasta não encontrada")
    if pasta.name == NOME_PASTA_SAIDA:
        raise HTTPException(400, "Escolha a pasta de fotos, não a pasta Clio")
    return pasta.resolve()


def criar_app(caminho_banco: Path = CAMINHO_BANCO) -> FastAPI:
    app = FastAPI(title="CLIO", version=__version__)
    app.add_middleware(GuardaASGI)   # página de fora não lê nem comanda o servidor local
    banco = Banco(caminho_banco)
    analise = Analise(banco, Clip())
    organizador = Organizador(banco)
    capturas = nuvem.Nuvem(banco)
    app.state.banco, app.state.analise, app.state.organizador = banco, analise, organizador
    categorias.definir_do_usuario(banco.consultar("SELECT id, nome, grupo FROM categorias_usuario ORDER BY criada_em"))
    # A tela abre com a última distribuição da biblioteca, sem esperar a
    # conferência do disco (que a tela pede em segundo plano).
    biblioteca = preferencias.carregar()["biblioteca"]
    if biblioteca and Path(biblioteca).is_dir():
        analise.retomar(Path(biblioteca).resolve())
    cache_resultado: dict = {}
    # Um monta e os outros esperam: o aquecimento e a tela recém-aberta
    # montavam a mesma lista ao mesmo tempo (6,9 s na primeira abertura).
    lock_resultado = threading.Lock()

    @app.post("/api/log")
    def registrar_log(pedido: PedidoLog):
        """Erros e avisos da tela vão para o mesmo log da CLIO."""
        nivel = logging.ERROR if pedido.nivel == "erro" else logging.INFO
        log_tela.log(nivel, "%s", pedido.texto[:2000])
        return {"ok": True}

    @app.get("/api/saude")
    def saude():
        return {"ok": True, "versao": __version__}

    @app.get("/api/catalogo")
    def catalogo():
        return catalogo_publico()

    @app.post("/api/categorias")
    def criar_categoria(pedido: PedidoNovaCategoria):
        nome = " ".join(pedido.nome.split())[:40]
        if not nome:
            raise HTTPException(400, "Dê um nome à categoria")
        if pedido.grupo not in categorias.GRUPOS_DO_USUARIO:
            raise HTTPException(400, "Grupo inválido")
        if any(c["nome"].lower() == nome.lower() for c in POR_ID.values()):
            raise HTTPException(409, f"Já existe a categoria {nome}")
        novo = categorias.id_novo(nome, POR_ID)
        banco.executar("INSERT INTO categorias_usuario (id, nome, grupo) VALUES (?, ?, ?)", (novo, nome, pedido.grupo))
        categorias.definir_do_usuario(banco.consultar("SELECT id, nome, grupo FROM categorias_usuario ORDER BY criada_em"))
        log_api.info("Categoria criada: %s (%s)", nome, pedido.grupo)
        return {"id": novo, "nome": nome, "grupo": pedido.grupo}

    @app.get("/api/estado")
    def estado():
        return {"analise": analise.estado(), "organizar": organizador.estado()}

    @app.post("/api/escolher-pasta")
    def escolher():
        caminho = escolher_pasta()
        return {"caminho": caminho}

    @app.post("/api/analisar")
    def analisar(pedido: PedidoPasta):
        pasta = _validar_pasta(pedido.caminho)
        if analise.rodando or organizador.rodando:
            raise HTTPException(409, "Aguarde a operação atual terminar")
        preferencias.salvar(biblioteca=str(pasta))   # a pasta escolhida vira a biblioteca
        analise.iniciar(pasta)
        return {"raiz": str(pasta)}

    @app.get("/api/preferencias")
    def ler_preferencias():
        return preferencias.carregar()

    @app.post("/api/vigiar")
    def vigiar():
        """Importa ZIPs novos do Takeout e analisa só o que mudou na
        biblioteca (chamado pela GAIA uma vez por dia, ou ao abrir a CLIO)."""
        biblioteca = preferencias.carregar()["biblioteca"]
        if not biblioteca or not Path(biblioteca).is_dir():
            raise HTTPException(409, "Nenhuma biblioteca escolhida")
        if analise.rodando or organizador.rodando:
            return {"raiz": biblioteca, "ja_rodando": True}
        analise.iniciar(Path(biblioteca).resolve())
        return {"raiz": biblioteca}

    @app.post("/api/abrir-takeout")
    def abrir_takeout():
        webbrowser.open("https://takeout.google.com/")
        return {"ok": True}

    def _chave_resultado() -> tuple:
        """Muda quando algo que entra no resultado muda: qualquer gravação no
        banco (a conexão é uma só), o dia (Neste dia) e a agenda da GAIA."""
        try:
            agenda_mtime = agenda.ARQUIVO.stat().st_mtime
        except OSError:
            agenda_mtime = None
        return (str(analise.raiz), banco.conexao.total_changes, datetime.date.today(), agenda_mtime)

    @app.get("/api/resultado")
    def resultado():
        """Com cache (2026-12-06): montar a lista levava de 5 a 55 s com a
        análise rodando, e a tela pedia de novo a cada volta sem nada mudar."""
        if analise.raiz is None:
            return {"raiz": None, "itens": []}
        with lock_resultado:
            chave = _chave_resultado()
            if cache_resultado.get("chave") != chave:
                # Já em JSON: converter os ~4 mil itens a cada pedido levava ~1 s.
                corpo = json.dumps(_montar_resultado(), ensure_ascii=False).encode("utf-8")
                cache_resultado.update(chave=chave, corpo=corpo)
            corpo = cache_resultado["corpo"]
        return Response(corpo, media_type="application/json")

    def _montar_resultado() -> dict:
        linhas = banco.consultar(
            "SELECT id, nome, caminho, tipo, tamanho, categoria, categoria_ia, confianca, categoria_manual, "
            "grupo_rajada, nitidez, duracao, data_foto, sha256, erro FROM arquivos WHERE raiz = ? "
            "AND categoria != 'copia_album' ORDER BY data_foto, caminho", (str(analise.raiz),))
        # Pessoas por SHA: a cópia do celular herda as marcações da do Google.
        pessoas_por_sha: dict[str, set[str]] = {}
        for p in banco.consultar(
                "SELECT f.sha256, p.nome FROM pessoas p JOIN arquivos f ON f.id = p.arquivo_id WHERE f.raiz = ?",
                (str(analise.raiz),)):
            pessoas_por_sha.setdefault(p["sha256"], set()).add(p["nome"])
        colecoes_por_id, _ = colecoes.calcular(banco, str(analise.raiz))
        jogo_por_id = jogos.calcular(banco, str(analise.raiz))
        itens = []
        for l in linhas:
            item = dict(l)
            item["miniatura"] = bool(l["sha256"]) and caminho_miniatura(l["sha256"]).exists()
            item["pessoas"] = sorted(pessoas_por_sha.get(l["sha256"], ()))
            item["colecoes"] = sorted(colecoes_por_id.get(l["id"], ()))
            item["jogo"] = jogo_por_id.get(l["id"])
            item.pop("sha256")
            itens.append(item)
        return {"raiz": str(analise.raiz), "itens": itens}

    @app.get("/api/colecoes")
    def info_colecoes():
        """Coleções e quais crescem pelo lugar (para a dica do navegador)."""
        if analise.raiz is None:
            return {"colecoes": {}}
        _, info = colecoes.calcular(banco, str(analise.raiz))
        return {"colecoes": {nome: {"de_lugar": dados["lugar"] is not None, "pelo_lugar": dados["pelo_lugar"],
                                    "recorrente": dados["recorrente"], "viagem": dados["viagem"],
                                    "jogos": dados["jogos"], "originais": dados["originais"],
                                    "divisao": dados["divisao"], "divisao_auto": dados["divisao_auto"],
                                    "secoes": dados["secoes"]}
                             for nome, dados in info.items()},
                "ocultas": colecoes.ocultas(banco, str(analise.raiz))}

    @app.post("/api/colecoes-ajustar")
    def ajustar_colecoes(pedido: PedidoAjuste):
        """Renomear (nome vazio volta ao original) e ocultar/mostrar."""
        if not pedido.originais:
            raise HTTPException(400, "Nenhuma coleção")
        try:
            colecoes.ajustar(banco, pedido.originais, pedido.nome, pedido.oculta, pedido.divisao)
        except ValueError as erro:
            raise HTTPException(400, str(erro)) from erro
        return {"ok": True}

    @app.get("/api/aniversarios")
    def lista_aniversarios():
        """Aniversários detectados (bolo), aprendidos (data) e confirmados.
        Carrega a IA se preciso (para a nota de "bolo com velas")."""
        raiz = str(_raiz_legivel())
        clip = analise.clip if analise.clip.carregar() else None
        return {"eventos": aniversarios.eventos(banco, raiz, clip), "dono": aniversarios.dono(banco, raiz)}

    @app.post("/api/aniversarios/{chave}")
    def decidir_aniversario(chave: str, pedido: PedidoAniversario):
        try:
            aniversarios.decidir(banco, chave, pedido.dias, pedido.pessoa, pedido.status)
        except ValueError as erro:
            raise HTTPException(400, str(erro)) from erro
        return {"ok": True}

    @app.get("/api/agenda/sugestoes")
    def sugestoes_agenda():
        """Eventos da agenda com fotos naquelas datas, como coleção sugerida."""
        return {"eventos": colecoes.sugestoes_agenda(banco, str(_raiz_legivel()))}

    @app.get("/api/jogos/sugestoes")
    def sugestoes_jogos():
        """Álbuns de jogo e prints parecidos com os de um jogo, para confirmar."""
        return {"sugestoes": jogos.sugestoes(banco, str(_raiz_legivel()))}

    @app.post("/api/jogos/decidir")
    def decidir_jogo(pedido: PedidoJogo):
        jogos.decidir(banco, pedido.ids, pedido.jogo)
        return {"ok": True}

    @app.post("/api/jogos/{nome}/privado")
    def jogo_privado(nome: str):
        """Jogo da Steam vira privado: os prints vão para a pasta oculta."""
        raiz = _raiz_pronta()
        movidos = sum(steam.tornar_privado(raiz, pasta) for pasta in jogos.pastas_do_jogo(nome))
        if not analise.rodando:
            analise.iniciar(raiz)   # os arquivos movidos saem da biblioteca
        return {"movidos": movidos}

    @app.get("/api/steam/buscar")
    def steam_buscar(termo: str):
        """Jogo da Steam pelo nome, link da loja ou appid."""
        return {"jogos": steam_envio.buscar_jogos(termo)}

    @app.get("/api/steam/estado")
    def steam_estado():
        return {"aberta": steam_envio.steam_aberta(), "instalada": steam.pasta_steam() is not None}

    @app.post("/api/steam/fechar")
    def steam_fechar():
        return {"fechada": steam_envio.fechar_steam()}

    @app.post("/api/steam/enviar")
    def steam_enviar(pedido: PedidoEnvioSteam):
        """Copia e registra os prints na Steam (fechada); o envio para a
        nuvem o usuário faz na própria Steam."""
        appid = steam_envio.appid_de(pedido.appid)
        if not appid:
            raise HTTPException(400, "Jogo da Steam inválido")
        try:
            return steam_envio.enviar(banco, pedido.ids, appid)
        except RuntimeError as erro:
            raise HTTPException(409, str(erro)) from erro

    @app.get("/api/nuvem")
    def nuvem_estado():
        """Capturas da Steam Cloud: andamento e resumo da última leitura.
        `disponivel` falso (HESTIA desligada) esconde a parte da nuvem."""
        return {"disponivel": nuvem.hestia_no_ar(), **capturas.estado()}

    def _nuvem(acao, *args):
        try:
            acao(*args)
        except RuntimeError as erro:
            raise HTTPException(409, str(erro)) from erro
        return capturas.estado()

    def _biblioteca() -> Path:
        """Ler a nuvem só olha o HD: não precisa esperar a análise."""
        raiz = analise.raiz or (Path(preferencias.carregar()["biblioteca"]) if preferencias.carregar()["biblioteca"] else None)
        if raiz is None:
            raise HTTPException(409, "Escolha a pasta da biblioteca primeiro")
        return raiz

    @app.post("/api/nuvem/ler")
    def nuvem_ler():
        """Lê a nuvem pela HESTIA (~4 s por página de 50) e compara com o HD."""
        return _nuvem(capturas.ler, _biblioteca())

    @app.post("/api/nuvem/baixar")
    def nuvem_baixar():
        """Baixa o que só está na nuvem; no fim, a análise põe na biblioteca."""
        raiz = _raiz_pronta()
        return _nuvem(capturas.baixar, raiz, lambda: analise.rodando or analise.iniciar(raiz))

    @app.post("/api/nuvem/apagar")
    def nuvem_apagar(pedido: PedidoNuvem):
        """Apaga da nuvem só as que têm cópia no HD conferida (a tela confirma antes)."""
        return _nuvem(capturas.apagar, pedido.appids, pedido.so_descartadas)

    @app.post("/api/nuvem/comparar")
    def nuvem_comparar():
        """Compara de novo com o HD (sem ler a nuvem): pega o que foi descartado."""
        capturas.recomparar(_biblioteca())
        return capturas.estado()

    # --- apagar no Google Fotos (pelo Chrome próprio da CLIO) ---------------
    limpeza = google_fotos.Limpeza(banco)

    @app.get("/api/google")
    def google_lista():
        """Descartadas que vieram do Google, agrupadas pela cópia que fica,
        e o andamento do Chrome da CLIO (conta, apagando...)."""
        return {**google_fotos.listar(banco, _biblioteca()), "tarefa": limpeza.estado()}

    @app.get("/api/google/tarefa")
    def google_tarefa():
        """Só o andamento (barato, para acompanhar a cada segundo)."""
        return limpeza.estado()

    def _google(acao, *args):
        try:
            acao(*args)
        except RuntimeError as erro:
            raise HTTPException(409, str(erro)) from erro
        return limpeza.estado()

    @app.get("/api/google/miniatura")
    def google_miniatura(caminho: str):
        """Miniatura de uma descartada (só dentro de Clio/Descartadas/Google Fotos)."""
        arquivo = Path(caminho).resolve()
        if not arquivo.is_relative_to(google_fotos.pasta_descartadas_google(_biblioteca()).resolve()) or not arquivo.is_file():
            raise HTTPException(404)
        destino = PASTA_DADOS / "previas" / "google" / f"{hashlib.md5(str(arquivo).encode()).hexdigest()}.jpg"
        if not destino.exists():
            from PIL import Image, ImageOps

            try:
                with Image.open(arquivo) as bruta:
                    imagem = ImageOps.exif_transpose(bruta).convert("RGB")
            except Exception as erro:
                raise HTTPException(404, f"Não abriu: {erro}") from erro
            imagem.thumbnail((240, 240))
            destino.parent.mkdir(parents=True, exist_ok=True)
            imagem.save(destino, "JPEG", quality=80)
        return FileResponse(destino, media_type="image/jpeg", headers={"Cache-Control": "max-age=86400"})

    @app.post("/api/google/conta")
    def google_conta():
        """Confere se o Chrome da CLIO está logado no Google Fotos (~30 s)."""
        return _google(limpeza.conferir_conta)

    @app.post("/api/google/entrar")
    def google_entrar():
        """Abre o Chrome da CLIO para entrar na conta; fechar a janela confere."""
        return _google(limpeza.entrar)

    @app.post("/api/google/apagar")
    def google_apagar(pedido: PedidoGoogle):
        """Manda para a lixeira do Google as marcadas e confirmadas na tela."""
        return _google(limpeza.apagar, _biblioteca(), pedido.chaves)

    @app.post("/api/google/conferir")
    def google_conferir():
        """Lado do Google: confere o que já está lá e monta o plano de álbuns e envio."""
        return _google(limpeza.planejar, _raiz_pronta())

    @app.post("/api/google/sincronizar")
    def google_sincronizar(pedido: PedidoSincronia):
        """Envia as escolhidas e põe as fotos nos álbuns marcados (só acrescenta)."""
        return _google(limpeza.sincronizar, pedido.albuns, pedido.enviar_albuns, pedido.enviar_celular)

    @app.get("/api/colecoes/{nome}/sugestoes")
    def sugestoes_colecao(nome: str):
        return {"eventos": colecoes.sugestoes(banco, str(_raiz_legivel()), nome)}

    @app.post("/api/melhores")
    def melhores(pedido: PedidoMelhores):
        """As melhores fotos de uma coleção, espalhadas pelo evento."""
        return {"ids": colecoes.melhores_fotos(banco, pedido.ids, max(1, min(pedido.n, 200)))}

    @app.get("/api/colecoes/{nome}/fotos-sugeridas")
    def fotos_sugeridas(nome: str):
        """Fotos da biblioteca parecidas com as da coleção, para pôr nela."""
        return {"fotos": colecoes.sugestoes_fotos(banco, str(_raiz_legivel()), nome)}

    @app.post("/api/colecoes/{nome}/fotos")
    def fotos_colecao(nome: str, pedido: PedidoFotosColecao):
        colecoes.decidir_fotos(banco, str(_raiz_pronta()), nome, pedido.incluir, pedido.recusar)
        return {"ok": True}

    @app.post("/api/colecoes/{nome}/dias")
    def dias_colecao(nome: str, pedido: PedidoDias):
        colecoes.decidir_dias(banco, nome, pedido.dias, pedido.incluir, str(_raiz_pronta()))
        return {"ok": True}

    @app.get("/api/miniatura/{arquivo_id}")
    def miniatura(arquivo_id: int):
        linha = banco.consultar("SELECT sha256 FROM arquivos WHERE id = ?", (arquivo_id,))
        if not linha or not linha[0]["sha256"]:
            raise HTTPException(404)
        caminho = caminho_miniatura(linha[0]["sha256"])
        if not caminho.exists():
            raise HTTPException(404)
        return FileResponse(caminho, media_type="image/jpeg", headers={"Cache-Control": "max-age=86400"})

    @app.get("/api/original/{arquivo_id}")
    def original(arquivo_id: int):
        """Foto original (lupa da comparação); formato que o navegador não abre cai na prévia."""
        linha = banco.consultar("SELECT caminho, tipo FROM arquivos WHERE id = ?", (arquivo_id,))
        if not linha or linha[0]["tipo"] != "foto":
            raise HTTPException(404)
        caminho = Path(linha[0]["caminho"])
        if caminho.suffix.lower() not in {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".avif"} or not caminho.is_file():
            return previa(arquivo_id)
        return FileResponse(caminho, headers={"Cache-Control": "max-age=86400"})

    @app.post("/api/girar/{arquivo_id}")
    def girar(arquivo_id: int, pedido: PedidoGirar):
        if analise.rodando or organizador.rodando:
            raise HTTPException(409, "Aguarde a operação atual terminar")
        try:
            analise.girar(arquivo_id, pedido.horario)
        except (ValueError, OSError) as erro:
            raise HTTPException(400, str(erro)) from erro
        return {"ok": True}

    @app.post("/api/mostrar/{arquivo_id}")
    def mostrar_na_pasta(arquivo_id: int):
        """Abre o Explorer com o arquivo selecionado (pedido do usuário,
        2026-11-19: "só queria ver ele na pasta"). Não mexe no arquivo."""
        linhas = banco.consultar("SELECT caminho FROM arquivos WHERE id = ?", (arquivo_id,))
        if not linhas or not Path(linhas[0]["caminho"]).is_file():
            raise HTTPException(404, "Arquivo não encontrado")
        subprocess.Popen(f'explorer /select,"{linhas[0]["caminho"]}"')
        return {"ok": True}

    @app.get("/api/previa/{arquivo_id}")
    def previa(arquivo_id: int):
        """Foto em até 1600 px para comparar na revisão (cache em data/previas)."""
        linha = banco.consultar("SELECT caminho, sha256, tipo FROM arquivos WHERE id = ?", (arquivo_id,))
        if not linha or not linha[0]["sha256"]:
            raise HTTPException(404)
        destino = PASTA_DADOS / "previas" / f"{linha[0]['sha256']}.jpg"
        if not destino.exists():
            if linha[0]["tipo"] != "foto":
                return miniatura(arquivo_id)
            from PIL import Image, ImageOps

            try:
                with Image.open(linha[0]["caminho"]) as bruta:
                    imagem = ImageOps.exif_transpose(bruta).convert("RGB")
            except Exception as erro:
                raise HTTPException(404, f"Não abriu: {erro}") from erro
            imagem.thumbnail((1600, 1600))
            destino.parent.mkdir(parents=True, exist_ok=True)
            imagem.save(destino, "JPEG", quality=88)
        return FileResponse(destino, media_type="image/jpeg", headers={"Cache-Control": "max-age=86400"})

    def _raiz_pronta() -> Path:
        """Para o que grava: espera a análise terminar."""
        if analise.raiz is None or analise.rodando:
            raise HTTPException(409, "Aguarde a análise terminar")
        return analise.raiz

    def _raiz_legivel() -> Path:
        """Para o que só lê: o banco tem a última distribuição enquanto a
        conferência lê o disco; só espera quando as categorias estão sendo
        refeitas (2026-12-06: Coleções e revisões recusavam os ~4 s da
        conferência que roda a cada abertura)."""
        if analise.raiz is None or (analise.rodando and analise.fase == "classificando"):
            raise HTTPException(409, "Aguarde a análise terminar")
        return analise.raiz

    @app.get("/api/olhos")
    def olhos_das_fotos(ids: str):
        """Rostos e olhos fechados das fotos (ids separados por vírgula); calcula
        o que falta (~175 ms por foto) e guarda por SHA."""
        lista = [int(i) for i in ids.split(",") if i.strip().isdigit()][:40]
        return {"olhos": olhos.para_arquivos(banco, lista)}

    @app.get("/api/revisao/{tipo}")
    def revisao_grupos(tipo: str):
        if tipo not in revisao.TIPOS:
            raise HTTPException(404)
        return {"grupos": revisao.grupos(banco, _raiz_legivel(), tipo)}

    @app.post("/api/revisao/{tipo}/decidir")
    def revisao_decidir(tipo: str, pedido: PedidoDecisao):
        try:
            revisao.decidir(banco, _raiz_pronta(), tipo, pedido.chave, pedido.manter)
        except ValueError as erro:
            raise HTTPException(400, str(erro)) from erro
        return {"ok": True}

    @app.post("/api/revisao/{tipo}/aceitar-sugestoes")
    def revisao_aceitar(tipo: str, pedido: PedidoAceitar | None = None):
        origem = pedido.origem if pedido else None
        return {"decididos": revisao.aceitar_sugestoes(banco, _raiz_pronta(), tipo, origem)}

    @app.get("/api/revisao-resumo")
    def revisao_resumo():
        return revisao.resumo(banco, _raiz_legivel())

    @app.post("/api/revisao-concluir")
    def revisao_concluir():
        """Reclassifica com as decisões (os cards passam a refletir a revisão)."""
        analise.reclassificar(_raiz_pronta())
        return {"ok": True}

    @app.post("/api/revisao-aplicar")
    def revisao_aplicar():
        raiz = _raiz_pronta()
        if organizador.rodando:
            raise HTTPException(409, "Aguarde a operação atual terminar")
        ids = revisao.ids_para_descartar(banco, raiz)
        if not ids:
            raise HTTPException(409, "Nada para descartar")

        def _marcar_aplicadas():
            banco.executar("UPDATE revisoes SET aplicada = 1 WHERE aplicada = 0")
            _apagar_da_nuvem(raiz)

        organizador.descartar(raiz, ids, ao_terminar=_marcar_aplicadas)
        return {"descartar": len(ids)}

    def _apagar_da_nuvem(raiz: Path) -> None:
        """Prints da Steam do último lote excluído saem também da Steam Cloud (pela HESTIA)."""
        prints = [l["destino"] for l in banco.consultar(
            "SELECT destino FROM operacoes WHERE lote = ? AND destino LIKE ?",
            (organizador.ultimo_lote, str(raiz / NOME_PASTA_SAIDA / "Descartadas" / steam.PASTA_STEAM / "%")))]
        if not prints:
            return
        if not nuvem.hestia_no_ar():
            log_api.info("%d prints da Steam excluídos; HESTIA desligada, ficam na nuvem", len(prints))
            return
        try:
            capturas.apagar_excluidas(raiz, prints)
        except RuntimeError as erro:
            log_api.warning("Não apagou da Steam Cloud: %s", erro)

    @app.post("/api/excluir")
    def excluir(pedido: PedidoIds):
        """Exclui direto de uma categoria (pedido do usuário, 2026-11-27: "deveria
        ser possível excluir imagens de vez por dentro das categorias"): vai para
        `Clio/Descartadas` com as cópias de álbum da mesma foto, num lote que o
        Desfazer volta; prints da Steam saem também da nuvem.

        Sem reanalisar a biblioteca (pedido do usuário, 2026-12-01: "removi 2
        fotos e peguei um loading demorado e desnecessario"): mover já apaga as
        linhas do banco, então basta reclassificar, em segundo plano, para as
        rajadas e as cópias acharem a nova melhor foto. A tela tira as fotos na hora."""
        raiz = _raiz_pronta()
        if organizador.rodando:
            raise HTTPException(409, "Aguarde a operação atual terminar")
        ids = revisao.com_copias(banco, raiz, pedido.ids)
        if not ids:
            raise HTTPException(400, "Nada para excluir")

        def _depois():
            _apagar_da_nuvem(raiz)
            if not analise.rodando:
                analise.reclassificar(raiz)

        organizador.descartar(raiz, ids, ao_terminar=_depois)
        return {"excluir": len(ids), "ids": ids}

    @app.post("/api/categoria")
    def corrigir(pedido: PedidoCategoria):
        if pedido.categoria is not None and pedido.categoria not in POR_ID:
            raise HTTPException(400, "Categoria inválida")
        with banco.lock:
            banco.conexao.executemany("UPDATE arquivos SET categoria_manual = ? WHERE id = ?",
                                      [(pedido.categoria, arquivo_id) for arquivo_id in pedido.ids])
            banco.conexao.commit()
        if analise.raiz and not analise.rodando:   # com a análise rodando, ela reclassifica no fim
            analise.reclassificar_depois(analise.raiz)
        return {"ok": True}

    @app.post("/api/organizar")
    def organizar(pedido: PedidoOrganizar):
        if analise.raiz is None or analise.fase != "pronta":
            raise HTTPException(409, "Analise uma pasta primeiro")
        if analise.rodando or organizador.rodando:
            raise HTTPException(409, "Aguarde a operação atual terminar")
        try:
            organizador.organizar(analise.raiz, pedido.modo)
        except ValueError as erro:
            raise HTTPException(400, str(erro)) from erro
        return {"ok": True}

    @app.post("/api/desfazer")
    def desfazer(pedido: PedidoDesfazer | None = None):
        if analise.rodando or organizador.rodando:
            raise HTTPException(409, "Aguarde a operação atual terminar")
        try:
            organizador.desfazer(pedido.lote if pedido else None)
        except RuntimeError as erro:
            raise HTTPException(409, str(erro)) from erro
        return {"ok": True}

    @app.get("/")
    def inicio():
        return RedirectResponse("/app/")

    @app.middleware("http")
    async def interface_sempre_atual(request, chamar_proximo):
        """A interface (HTML/JS/CSS) sempre revalida: depois de atualizar a CLIO,
        a janela não pode ficar com um JS antigo do cache. Também registra no
        log toda ação (POST) e toda consulta lenta, para acompanhar o uso
        (pedido do usuário, 2026-11-14: "pode pôr logs em tudo")."""
        inicio = time.perf_counter()
        resposta = await chamar_proximo(request)
        ms = (time.perf_counter() - inicio) * 1000
        caminho = request.url.path
        if caminho != "/api/log" and (request.method != "GET" or ms > 2000 or resposta.status_code >= 400):
            log_api.info("%s %s -> %d em %.0f ms", request.method, caminho, resposta.status_code, ms)
        if request.url.path.startswith("/app"):
            resposta.headers["Cache-Control"] = "no-cache"
            # Título de álbum compartilhado e nome de arquivo vêm de fora: sem isto, HTML num deles viraria
            # script com acesso à API. `unsafe-eval` é do `evaluate_js` do pywebview.
            resposta.headers["Content-Security-Policy"] = ("script-src 'self' 'unsafe-eval'; object-src 'none'; "
                                                           "base-uri 'none'")
        return resposta

    app.mount("/app", StaticFiles(directory=PASTA_WEB, html=True), name="web")
    def _aquecer_resultado() -> None:
        try:
            resultado()
        except Exception:
            log_api.exception("Falha ao preparar o resultado")

    if analise.raiz is not None:   # a lista fica pronta enquanto a janela abre (fria, levava ~9 s)
        threading.Thread(target=_aquecer_resultado, daemon=True, name="clio-aquecer").start()
    return app
