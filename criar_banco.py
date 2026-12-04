import sqlite3

conexao = sqlite3.connect("salao.db")

with open("schema.sql", encoding="utf-8") as arquivo:
    conexao.executescript(arquivo.read())

tabelas = conexao.execute(
    "SELECT name FROM sqlite_master WHERE type = 'table'"
).fetchall()

print("Tabelas criadas:", [t[0] for t in tabelas])
conexao.close()