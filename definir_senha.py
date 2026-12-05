"""Define a senha da recepção.

Pede a senha, gera o HASH dela e grava no arquivo .env.
A senha em si nunca é salva em lugar nenhum.

Uso: python definir_senha.py
"""
from getpass import getpass

from werkzeug.security import generate_password_hash

senha = getpass("Nova senha da recepção (não aparece enquanto digita): ")
confirmacao = getpass("Digite de novo para confirmar: ")

if not senha:
    print("A senha não pode ficar vazia. Nada foi alterado.")
elif senha != confirmacao:
    print("As senhas não são iguais. Nada foi alterado.")
elif len(senha) < 8:
    print("Use pelo menos 8 caracteres. Nada foi alterado.")
else:
    senha_hash = generate_password_hash(senha)

    # Lê o .env, tira as linhas antigas da senha e acrescenta o hash novo
    with open(".env", encoding="utf-8") as arquivo:
        linhas = [
            linha for linha in arquivo.read().splitlines()
            if not linha.startswith(("SENHA_SALAO=", "SENHA_SALAO_HASH="))
        ]
    # Aspas simples: impedem que o "$" dentro do hash seja interpretado
    linhas.append(f"SENHA_SALAO_HASH='{senha_hash}'")

    with open(".env", "w", encoding="utf-8") as arquivo:
        arquivo.write("\n".join(linhas) + "\n")

    print("Pronto! Senha atualizada. Reinicie o servidor para valer.")