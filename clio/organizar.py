"""Copia ou move os arquivos para `<pasta>/Clio/<Grupo>/<Categoria>/`.

Regras de segurança:
- nunca apaga nem sobrescreve: nome repetido no destino ganha " (2)", " (3)"...;
- "mover" só remove a origem depois de conferir que o destino tem o mesmo tamanho;
- o .json do Google Takeout acompanha a foto (cópia ou movimento);
- cada execução é um lote no banco e pode ser desfeita.
"""

import logging
import os
import shutil
import threading
from pathlib import Path

from clio.banco import Banco
from clio.categorias import pasta_destino
from clio.config import NOME_PASTA_SAIDA

log = logging.getLogger("clio.organizar")


def nome_livre(destino: Path) -> Path:
    if not destino.exists():
        return destino
    n = 2
    while True:
        candidato = destino.with_name(f"{destino.stem} ({n}){destino.suffix}")
        if not candidato.exists():
            return candidato
        n += 1


def _transferir(origem: Path, destino: Path, modo: str) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    if modo == "copiar":
        shutil.copy2(origem, destino)
        return
    if os.path.splitdrive(origem)[0].lower() == os.path.splitdrive(destino)[0].lower():
        os.rename(origem, destino)   # mesmo disco: instantâneo e falha se o destino existir
        return
    shutil.copy2(origem, destino)
    if destino.stat().st_size != origem.stat().st_size:
        destino.unlink()
        raise OSError(f"cópia incompleta de {origem.name}; original mantido")
    origem.unlink()


def jsons_do_takeout(foto: Path) -> list[Path]:
    """`.json` do Takeout ao lado da foto (nome inteiro ou cortado)."""
    if not foto.parent.exists():
        return []
    prefixo = foto.name.lower()
    return [p for p in foto.parent.iterdir()
            if p.suffix.lower() == ".json" and p.name.lower().startswith(prefixo[:46])
            and p.name.lower() != prefixo]


class Organizador:
    def __init__(self, banco: Banco):
        self.banco = banco
        self.fase = "parada"   # parada | organizando | desfazendo | pronta | erro
        self.feito = 0
        self.total = 0
        self.detalhe = ""
        self.ultimo_lote: int | None = None
        self._thread: threading.Thread | None = None

    @property
    def rodando(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def estado(self) -> dict:
        return {"fase": self.fase, "feito": self.feito, "total": self.total, "detalhe": self.detalhe,
                "lote_desfazivel": self.lote_desfazivel(), "desfazer": self.resumo_desfazer()}

    def resumo_desfazer(self) -> dict | None:
        """O que o Desfazer vai voltar, para a confirmação (pedido do usuário,
        2026-11-16: confundiu Desfazer com descartar e voltou 658 fotos).
        `tipo`: excluir (revisão), organizar ou separar (Lixeira e Pasta
        trancada do Takeout). Conta só fotos e vídeos, sem os JSON do Takeout."""
        lote = self.lote_desfazivel()
        if lote is None:
            return None
        ops = self.banco.consultar("SELECT modo, destino, criado_em FROM operacoes WHERE lote = ? AND desfeita = 0", (lote,))
        destinos = [op["destino"] for op in ops]
        if any(f"{os.sep}.privado{os.sep}" in d or "Lixeira do Google" in d for d in destinos):
            tipo = "separar"
        elif any(f"{NOME_PASTA_SAIDA}{os.sep}Descartadas{os.sep}" in d for d in destinos):
            tipo = "excluir"
        else:
            tipo = "organizar"
        return {"lote": lote, "tipo": tipo, "modo": ops[0]["modo"], "quando": min(op["criado_em"] for op in ops),
                "arquivos": sum(1 for d in destinos if not d.lower().endswith(".json"))}

    def lote_desfazivel(self) -> int | None:
        linha = self.banco.consultar("SELECT MAX(lote) AS lote FROM operacoes WHERE desfeita = 0")
        return linha[0]["lote"] if linha else None

    def _rodar(self, alvo, fase: str, *args) -> None:
        if self.rodando:
            raise RuntimeError("Já existe uma operação em andamento")
        # Fase marcada antes da thread: a interface consulta logo em seguida.
        self.fase, self.feito, self.total = fase, 0, 1
        self._thread = threading.Thread(target=alvo, args=args, daemon=True, name="clio-organizar")
        self._thread.start()

    # ------------------------------------------------------------------
    def organizar(self, raiz: Path, modo: str) -> None:
        if modo not in ("copiar", "mover"):
            raise ValueError("modo inválido")
        self._rodar(self._organizar, "organizando", raiz, modo)

    def _organizar(self, raiz: Path, modo: str) -> None:
        # Cópias de álbum do Takeout ficam onde estão: viraram etiqueta.
        linhas = self.banco.consultar(
            "SELECT id, caminho, categoria FROM arquivos WHERE raiz = ? AND categoria IS NOT NULL "
            "AND categoria != 'copia_album'", (str(raiz),))
        saida = raiz / NOME_PASTA_SAIDA
        self._transferir_lote([(l["id"], Path(l["caminho"]), saida / pasta_destino(l["categoria"])) for l in linhas],
                              modo)

    # ------------------------------------------------------------------
    def descartar(self, raiz: Path, ids: list[int], ao_terminar=None) -> None:
        """Move os arquivos escolhidos na revisão para `Clio/Descartadas`,
        mantendo as subpastas de origem (o Desfazer volta)."""
        self._rodar(self._descartar, "organizando", raiz, ids, ao_terminar)

    def _descartar(self, raiz: Path, ids: list[int], ao_terminar) -> None:
        destino_base = raiz / NOME_PASTA_SAIDA / "Descartadas"
        itens = []
        for inicio in range(0, len(ids), 500):
            parte = ids[inicio:inicio + 500]
            for linha in self.banco.consultar(
                    f"SELECT id, caminho FROM arquivos WHERE id IN ({','.join('?' * len(parte))})", parte):
                origem = Path(linha["caminho"])
                try:
                    relativo = origem.parent.relative_to(raiz)
                except ValueError:
                    relativo = Path()
                itens.append((linha["id"], origem, destino_base / relativo))
        self._transferir_lote(itens, "mover")
        if ao_terminar:
            ao_terminar()

    def _transferir_lote(self, itens: list[tuple[int, Path, Path]], modo: str) -> None:
        """(id, arquivo, pasta de destino) num lote só de operações."""
        lote = self.banco.consultar("SELECT COALESCE(MAX(lote), 0) AS lote FROM operacoes")[0]["lote"] + 1
        self.fase, self.feito, self.total, self.detalhe = "organizando", 0, len(itens), ""
        falhas = 0
        for arquivo_id, origem, pasta in itens:
            try:
                if not origem.exists():
                    raise FileNotFoundError(origem.name)
                pares = [(origem, nome_livre(pasta / origem.name))]
                for extra in jsons_do_takeout(origem):
                    pares.append((extra, nome_livre(pares[0][1].parent / extra.name)))
                for de, para in pares:
                    _transferir(de, para, modo)
                    self.banco.executar("INSERT INTO operacoes (lote, modo, origem, destino) VALUES (?, ?, ?, ?)",
                                        (lote, modo, str(de), str(para)))
                if modo == "mover":
                    self.banco.executar("DELETE FROM arquivos WHERE id = ?", (arquivo_id,))
            except Exception as erro:
                falhas += 1
                log.warning("Não transferiu %s: %s", origem, erro)
            self.feito += 1
        self.ultimo_lote = lote
        self.detalhe = f"{falhas} falharam" if falhas else ""
        self.fase = "pronta"

    # ------------------------------------------------------------------
    def desfazer(self, lote_esperado: int | None = None) -> None:
        lote = self.lote_desfazivel()
        if lote is None:
            raise RuntimeError("Nada para desfazer")
        if lote_esperado is not None and lote != lote_esperado:
            raise RuntimeError("O último lote mudou; confira de novo")
        self._rodar(self._desfazer, "desfazendo", lote)

    def _desfazer(self, lote: int) -> None:
        operacoes = self.banco.consultar("SELECT * FROM operacoes WHERE lote = ? AND desfeita = 0 ORDER BY id DESC", (lote,))
        self.fase, self.feito, self.total, self.detalhe = "desfazendo", 0, len(operacoes), ""
        falhas = 0
        pastas: set[Path] = set()
        for op in operacoes:
            origem, destino = Path(op["origem"]), Path(op["destino"])
            try:
                if op["modo"] == "copiar":
                    if destino.exists():
                        destino.unlink()   # só a cópia que o próprio Clio criou
                else:
                    if destino.exists():
                        _transferir(destino, nome_livre(origem), "mover")
                pastas.add(destino.parent)
                self.banco.executar("UPDATE operacoes SET desfeita = 1 WHERE id = ?", (op["id"],))
            except Exception as erro:
                falhas += 1
                log.warning("Não desfez %s: %s", destino, erro)
            self.feito += 1
        for pasta in sorted(pastas, key=lambda p: len(p.parts), reverse=True):
            # remove só pastas que ficaram vazias, subindo até Clio/
            atual = pasta
            while atual.name and atual.exists() and not any(atual.iterdir()):
                atual.rmdir()
                if atual.name == NOME_PASTA_SAIDA:
                    break
                atual = atual.parent
        self.detalhe = f"{falhas} falharam" if falhas else ""
        self.fase = "pronta"
