"""Banco SQLite: um registro por arquivo analisado e o histórico de operações.

A análise é incremental: um arquivo com o mesmo caminho, tamanho e data de
modificação não é processado de novo.
"""

import sqlite3
import threading
from pathlib import Path

ESQUEMA = """
CREATE TABLE IF NOT EXISTS arquivos (
    id INTEGER PRIMARY KEY,
    caminho TEXT NOT NULL UNIQUE,
    raiz TEXT NOT NULL,
    nome TEXT NOT NULL,
    tamanho INTEGER NOT NULL,
    mtime REAL NOT NULL,
    tipo TEXT NOT NULL,              -- foto | video | outro
    sha256 TEXT,
    dhash TEXT,
    largura INTEGER,
    altura INTEGER,
    data_foto REAL,                  -- epoch em segundos
    lat REAL,
    lng REAL,
    camera TEXT,
    duracao REAL,
    nitidez REAL,
    embedding BLOB,                  -- float32[512] normalizado
    categoria_ia TEXT,               -- categoria vinda do CLIP (antes das regras)
    confianca REAL,
    categoria TEXT,                  -- categoria final
    categoria_manual TEXT,           -- correção feita na revisão (vence tudo)
    grupo_rajada INTEGER,
    erro TEXT
);
CREATE INDEX IF NOT EXISTS idx_arquivos_raiz ON arquivos(raiz);
CREATE INDEX IF NOT EXISTS idx_arquivos_sha ON arquivos(sha256);   -- cópias pelo SHA (Google, olhos, revisão)

CREATE TABLE IF NOT EXISTS operacoes (
    id INTEGER PRIMARY KEY,
    lote INTEGER NOT NULL,
    modo TEXT NOT NULL,              -- copiar | mover
    origem TEXT NOT NULL,
    destino TEXT NOT NULL,
    desfeita INTEGER NOT NULL DEFAULT 0,
    criado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS importacoes (   -- ZIPs do Google Takeout já extraídos
    id INTEGER PRIMARY KEY,
    nome TEXT NOT NULL,
    tamanho INTEGER NOT NULL,
    arquivos INTEGER NOT NULL,
    criado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    UNIQUE (nome, tamanho)
);

CREATE TABLE IF NOT EXISTS albuns (        -- álbuns do Google Fotos (a cópia do álbum vira etiqueta)
    arquivo_id INTEGER NOT NULL,
    nome TEXT NOT NULL,
    PRIMARY KEY (arquivo_id, nome)
);

CREATE TABLE IF NOT EXISTS pessoas (       -- pessoas marcadas no Google Fotos (.json do Takeout)
    arquivo_id INTEGER NOT NULL,
    nome TEXT NOT NULL,
    PRIMARY KEY (arquivo_id, nome)
);

CREATE TABLE IF NOT EXISTS colecao_dias (  -- dias que o usuário confirmou (ou recusou) numa coleção
    colecao TEXT NOT NULL,
    dia TEXT NOT NULL,                     -- AAAA-MM-DD
    incluir INTEGER NOT NULL,              -- 1 = "É <coleção>", 0 = "Não é"
    PRIMARY KEY (colecao, dia)
);

CREATE TABLE IF NOT EXISTS aniversarios (  -- aniversários confirmados ou recusados
    chave TEXT PRIMARY KEY,                -- primeiro dia do evento (AAAA-MM-DD)
    dias TEXT NOT NULL,                    -- JSON: dias do evento
    pessoa TEXT,                           -- aniversariante
    status TEXT NOT NULL                   -- confirmado | nao_e
);

CREATE TABLE IF NOT EXISTS colecao_ajustes ( -- coleções renomeadas ou ocultas pelo usuário
    original TEXT PRIMARY KEY,             -- nome vindo do álbum (sem o ano)
    nome TEXT,                             -- nome escolhido (NULL = o original)
    oculta INTEGER NOT NULL DEFAULT 0,
    divisao TEXT                           -- ano, saida, edicao, nenhuma (NULL = automática)
);

CREATE TABLE IF NOT EXISTS colecao_fotos (  -- fotos sugeridas que o usuário pôs (ou recusou) numa coleção
    colecao TEXT NOT NULL,                 -- nome original
    arquivo_id INTEGER NOT NULL,
    incluir INTEGER NOT NULL,              -- 1 = entra, 0 = não é
    PRIMARY KEY (colecao, arquivo_id)
);

CREATE TABLE IF NOT EXISTS jogo_arquivos (  -- jogo de cada print confirmado pelo usuário (NULL = não é jogo)
    arquivo_id INTEGER PRIMARY KEY,
    jogo TEXT
);

CREATE TABLE IF NOT EXISTS steam_envios (   -- prints que a CLIO pôs na Steam (não manda de novo)
    sha256 TEXT NOT NULL,
    appid TEXT NOT NULL,
    arquivo TEXT NOT NULL,
    PRIMARY KEY (sha256, appid)
);

CREATE TABLE IF NOT EXISTS steam_copias (   -- prints da Steam já copiados para a biblioteca (descartado não volta)
    origem TEXT PRIMARY KEY
);

CREATE TABLE IF NOT EXISTS google_lixeira (  -- descartadas do Google: liberada | na_lixeira | falha
    media_key TEXT PRIMARY KEY,
    situacao TEXT NOT NULL,
    motivo TEXT,
    atualizado_em TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS google_hash (     -- SHA das descartadas (não estão em arquivos)
    caminho TEXT PRIMARY KEY,
    tamanho INTEGER NOT NULL,
    mtime REAL NOT NULL,
    sha256 TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS google_info (     -- media key e título do .json de cada descartada (ler o HD levava 1 min)
    caminho TEXT PRIMARY KEY,
    tamanho INTEGER NOT NULL,
    mtime REAL NOT NULL,
    media_key TEXT NOT NULL,
    titulo TEXT
);

CREATE TABLE IF NOT EXISTS google_remoto (   -- a foto está no Google? (busca pelo SHA-1 do arquivo)
    sha256 TEXT PRIMARY KEY,
    sha1 TEXT NOT NULL,                      -- base64, o formato que o Google usa
    media_key TEXT,                          -- NULL = não está no Google
    dedup TEXT,
    conferido_em TEXT
);

CREATE TABLE IF NOT EXISTS olhos (         -- rostos e olhos fechados por foto (cache do MediaPipe)
    sha256 TEXT PRIMARY KEY,
    rostos INTEGER NOT NULL,
    fechados INTEGER NOT NULL,
    piscada REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS revisoes (      -- decisões da revisão de duplicatas e quase iguais
    tipo TEXT NOT NULL,                    -- duplicatas | quase_iguais
    chave TEXT NOT NULL,                   -- sha256 ou id do grupo de rajada
    manter TEXT NOT NULL,                  -- JSON: ids mantidos
    descartar TEXT NOT NULL,               -- JSON: ids descartados
    aplicada INTEGER NOT NULL DEFAULT 0,
    atualizado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    PRIMARY KEY (tipo, chave)
);

CREATE TABLE IF NOT EXISTS categorias_usuario ( -- categorias criadas pelo usuário (sem IA)
    id TEXT PRIMARY KEY,
    nome TEXT NOT NULL,
    grupo TEXT NOT NULL,
    criada_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS estado (        -- valores soltos (ex.: assinatura dos prompts da IA)
    chave TEXT PRIMARY KEY,
    valor TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS takeout_json (  -- o que cada .json do Takeout diz (relido só se o arquivo mudar)
    caminho TEXT PRIMARY KEY,
    tamanho INTEGER NOT NULL,
    mtime REAL NOT NULL,
    titulo TEXT,                           -- NULL: .json que não é do Takeout
    info TEXT                              -- data, GPS e pessoas, em JSON
);

CREATE TABLE IF NOT EXISTS exposicao (     -- pixels perdidos (pretos ou brancos) da miniatura, por SHA
    sha256 TEXT PRIMARY KEY,
    perdida REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS parecidas_mantidas ( -- fotos mantidas na revisão de quase iguais (o grupo só volta com foto nova)
    sha256 TEXT PRIMARY KEY
);

CREATE TABLE IF NOT EXISTS copias (        -- mesma foto com bytes diferentes (recomprimida); fica mesmo depois do descarte
    sha256 TEXT PRIMARY KEY,
    grupo TEXT NOT NULL                    -- menor SHA do conjunto
);

CREATE VIEW IF NOT EXISTS arquivos_copia AS   -- grupo_copia: o SHA, ou o grupo da cópia recomprimida
    SELECT arquivos.*, COALESCE(copias.grupo, arquivos.sha256) AS grupo_copia
    FROM arquivos LEFT JOIN copias ON copias.sha256 = arquivos.sha256;
"""


def etiquetar_parecidas(conexao: sqlite3.Connection, manter: list[int], descartar: list[int]) -> None:
    """Etiqueta "parecidas mantidas" (por SHA): põe nas mantidas e tira das
    descartadas de uma decisão de quase iguais. Não faz commit."""
    for ids, sql in ((descartar, "DELETE FROM parecidas_mantidas WHERE sha256 = ?"),
                     (manter, "INSERT OR IGNORE INTO parecidas_mantidas (sha256) VALUES (?)")):
        for inicio in range(0, len(ids), 500):
            parte = ids[inicio:inicio + 500]
            shas = conexao.execute(f"SELECT sha256 FROM arquivos WHERE sha256 IS NOT NULL AND id IN "
                                   f"({','.join('?' * len(parte))})", parte).fetchall()
            conexao.executemany(sql, [(r[0],) for r in shas])


class Banco:
    """Conexão única protegida por lock (a análise roda numa thread à parte)."""

    def __init__(self, caminho: Path):
        caminho.parent.mkdir(parents=True, exist_ok=True)
        self.conexao = sqlite3.connect(caminho, check_same_thread=False)
        self.conexao.row_factory = sqlite3.Row
        self.conexao.execute("PRAGMA journal_mode=WAL")
        self.conexao.executescript(ESQUEMA)
        versao = self.conexao.execute("PRAGMA user_version").fetchone()[0]
        if versao < 1:
            self._carregar_parecidas()
        if versao < 2:   # 0.31.0: Memes virou Artes
            for coluna in ("categoria", "categoria_manual", "categoria_ia"):
                self.conexao.execute(f"UPDATE arquivos SET {coluna} = 'artes' WHERE {coluna} = 'memes'")
            self.conexao.execute("PRAGMA user_version = 2")
            self.conexao.commit()
        if versao < 3:   # 0.36.0: Jogos entrou em Prints
            for coluna in ("categoria", "categoria_manual", "categoria_ia"):
                self.conexao.execute(f"UPDATE arquivos SET {coluna} = 'prints' WHERE {coluna} = 'jogos'")
            self.conexao.execute("PRAGMA user_version = 3")
            self.conexao.commit()
        if versao < 4:   # 0.37.0: divisão escolhida pelo usuário
            colunas = {c[1] for c in self.conexao.execute("PRAGMA table_info(colecao_ajustes)")}
            if "divisao" not in colunas:
                self.conexao.execute("ALTER TABLE colecao_ajustes ADD COLUMN divisao TEXT")
            self.conexao.execute("PRAGMA user_version = 4")
            self.conexao.commit()
        self.lock = threading.Lock()

    @classmethod
    def so_leitura(cls, caminho: Path) -> "Banco":
        """Conexão que não grava nada, nem o esquema: a consulta da GAIA roda noutro
        processo, com a CLIO aberta ou fechada (`consulta.py`)."""
        banco = cls.__new__(cls)
        banco.conexao = sqlite3.connect(f"{caminho.resolve().as_uri()}?mode=ro", uri=True, check_same_thread=False, timeout=15)
        banco.conexao.row_factory = sqlite3.Row
        banco.lock = threading.Lock()
        return banco

    def _carregar_parecidas(self) -> None:
        """Uma vez: etiqueta as fotos mantidas em todas as revisões de quase
        iguais já feitas, na ordem em que foram decididas (a última manda)."""
        import json
        for r in self.conexao.execute("SELECT manter, descartar FROM revisoes WHERE tipo = 'quase_iguais' "
                                      "ORDER BY atualizado_em").fetchall():
            etiquetar_parecidas(self.conexao, json.loads(r["manter"]), json.loads(r["descartar"]))
        self.conexao.commit()

    def executar(self, sql: str, parametros=()) -> sqlite3.Cursor:
        with self.lock:
            cursor = self.conexao.execute(sql, parametros)
            self.conexao.commit()
            return cursor

    def consultar(self, sql: str, parametros=()) -> list[sqlite3.Row]:
        with self.lock:
            return self.conexao.execute(sql, parametros).fetchall()

    def salvar_arquivo(self, dados: dict) -> None:
        colunas = list(dados)
        marcadores = ", ".join("?" for _ in colunas)
        atualizar = ", ".join(f"{c}=excluded.{c}" for c in colunas if c != "caminho")
        sql = (f"INSERT INTO arquivos ({', '.join(colunas)}) VALUES ({marcadores}) "
               f"ON CONFLICT(caminho) DO UPDATE SET {atualizar}")
        self.executar(sql, [dados[c] for c in colunas])
