import os
import sqlite3

from flask import g

CAMINHO_BANCO = os.path.join(os.path.dirname(__file__), "salao.db")


def get_db():
    """Abre uma conexão por requisição e reaproveita se já existir."""
    if "db" not in g:
        g.db = sqlite3.connect(CAMINHO_BANCO)
        g.db.row_factory = sqlite3.Row  # permite acessar colunas pelo nome
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(erro=None):
    """Fecha a conexão no fim de cada requisição."""
    db = g.pop("db", None)
    if db is not None:
        db.close()
