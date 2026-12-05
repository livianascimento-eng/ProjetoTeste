"""Aplica no banco as migrações que ainda não rodaram, sem apagar nenhum dado.

Cada arquivo em migracoes/ começa com um número (001_..., 002_...).
O banco guarda o número da última migração aplicada em "PRAGMA user_version".

Uso: python migrar.py
"""
import os
import sqlite3

PASTA = "migracoes"

conexao = sqlite3.connect("salao.db")
versao_atual = conexao.execute("PRAGMA user_version").fetchone()[0]

arquivos = sorted(nome for nome in os.listdir(PASTA) if nome.endswith(".sql"))
pendentes = [nome for nome in arquivos if int(nome.split("_")[0]) > versao_atual]

if not pendentes:
    print(f"O banco já está atualizado (versão {versao_atual}).")

for nome in pendentes:
    numero = int(nome.split("_")[0])
    with open(os.path.join(PASTA, nome), encoding="utf-8") as arquivo:
        sql = arquivo.read()
    try:
        # Tudo ou nada: se der erro no meio, nada dessa migração fica pela metade
        conexao.executescript(f"BEGIN;\n{sql}\nPRAGMA user_version = {numero};\nCOMMIT;")
        print(f"Aplicada: {nome}")
    except sqlite3.Error as erro:
        conexao.rollback()
        print(f"Erro na migração {nome}: {erro}")
        print("Nada desta migração foi aplicado. As próximas também não.")
        break

conexao.close()
