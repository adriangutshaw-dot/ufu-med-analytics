"""Conexão SQLite e migrações versionadas (PRAGMA user_version)."""
import sqlite3
from pathlib import Path

from flask import current_app, g

MIGRACOES = [
    """
    CREATE TABLE usuarios (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        email_indice  TEXT    NOT NULL UNIQUE,
        email_cifrado BLOB    NOT NULL,
        nome_cifrado  BLOB    NOT NULL,
        senha_hash    TEXT    NOT NULL,
        papel         TEXT    NOT NULL DEFAULT 'usuario' CHECK (papel IN ('usuario','admin')),
        falhas        INTEGER NOT NULL DEFAULT 0,
        bloqueado_ate INTEGER NOT NULL DEFAULT 0,
        versao_sessao INTEGER NOT NULL DEFAULT 1,
        criado_em     TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
    );
    CREATE TABLE provas (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        titulo       TEXT NOT NULL UNIQUE,
        ano          INTEGER,
        disciplina   TEXT NOT NULL DEFAULT 'Geral',
        instituicao  TEXT NOT NULL DEFAULT 'UFU',
        tipo         TEXT NOT NULL CHECK (tipo IN ('objetiva','discursiva')),
        arquivo_nome TEXT,
        arquivo_origem TEXT CHECK (arquivo_origem IN ('repositorio','upload')),
        link         TEXT,
        texto        TEXT,
        metadados    TEXT NOT NULL DEFAULT '{}',
        criado_em    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
    );
    CREATE INDEX idx_provas_filtros ON provas (ano, disciplina, instituicao, tipo);
    """,
]


def conectar(caminho: Path) -> sqlite3.Connection:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(caminho, timeout=10)
    con.row_factory = sqlite3.Row
    return con


def migrar(caminho: Path) -> int:
    con = conectar(caminho)
    try:
        versao = con.execute("PRAGMA user_version").fetchone()[0]
        for numero, sql in enumerate(MIGRACOES[versao:], start=versao + 1):
            con.executescript(f"BEGIN;{sql};PRAGMA user_version={numero};COMMIT;")
        return len(MIGRACOES)
    finally:
        con.close()


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = conectar(current_app.config["DATABASE_PATH"])
    return g.db


def fechar_db(_erro=None) -> None:
    con = g.pop("db", None)
    if con is not None:
        con.close()
