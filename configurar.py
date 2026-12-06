"""Configura o WhatsApp do salão e o envio de e-mail, gravando tudo no arquivo .env.

Uso: python configurar.py
Deixe em branco o que não quiser mudar.
"""
from getpass import getpass


def ler_env():
    try:
        with open(".env", encoding="utf-8") as arquivo:
            return arquivo.read().splitlines()
    except FileNotFoundError:
        return []


def gravar(linhas, chave, valor):
    """Troca (ou acrescenta) a linha CHAVE=valor."""
    linhas[:] = [l for l in linhas if not l.startswith(f"{chave}=")]
    linhas.append(f"{chave}='{valor}'")


linhas = ler_env()

print("\n--- WhatsApp do salão (aparece no botão 'Falar com o salão') ---")
whatsapp = input("Número com DDD, ex.: 92991234567 (Enter para pular): ").strip()
if whatsapp:
    gravar(linhas, "WHATSAPP_SALAO", whatsapp)

print("\n--- Envio de e-mail (Gmail com senha de app) ---")
email = input("E-mail que vai enviar as mensagens (Enter para pular): ").strip()
if email:
    senha = getpass("Senha de app de 16 letras (não aparece enquanto digita): ").replace(" ", "")
    gravar(linhas, "SMTP_USUARIO", email)
    gravar(linhas, "SMTP_SENHA", senha)
    gravar(linhas, "MODO_EMAIL", "smtp")

with open(".env", "w", encoding="utf-8") as arquivo:
    arquivo.write("\n".join(linhas) + "\n")

print("\nPronto! Reinicie o servidor para valer.")
print("Para voltar a mostrar os e-mails só no terminal, troque MODO_EMAIL para 'terminal' no .env.")
