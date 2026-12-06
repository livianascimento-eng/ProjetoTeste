"""Envio de e-mails.

MODO_EMAIL no .env:
- "terminal": o e-mail não sai de verdade, aparece no terminal do servidor (bom para testar).
- "smtp":     envia de verdade pela conta configurada (ex.: Gmail com senha de app).

Se o envio falhar, o erro aparece no terminal e o resto do sistema continua funcionando.
"""
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr

from config import MODO_EMAIL, NOME_SALAO, SMTP_PORTA, SMTP_SENHA, SMTP_SERVIDOR, SMTP_USUARIO


def enviar_email(para, assunto, texto, html=None):
    """Envia um e-mail. Devolve True se deu certo."""
    if MODO_EMAIL != "smtp":
        linha = "=" * 64
        print(f"\n{linha}\n📧 E-MAIL (modo terminal, não foi enviado de verdade)\n"
              f"Para: {para}\nAssunto: {assunto}\n{linha}\n{texto}\n{linha}\n", flush=True)
        return True

    mensagem = EmailMessage()
    mensagem["Subject"] = assunto
    mensagem["From"] = formataddr((NOME_SALAO, SMTP_USUARIO))
    mensagem["To"] = para
    mensagem.set_content(texto)               # versão em texto simples
    if html:
        mensagem.add_alternative(html, subtype="html")  # versão bonita, para quem lê HTML

    try:
        with smtplib.SMTP(SMTP_SERVIDOR, SMTP_PORTA, timeout=15) as servidor:
            servidor.starttls(context=ssl.create_default_context())  # conexão criptografada
            servidor.login(SMTP_USUARIO, SMTP_SENHA)
            servidor.send_message(mensagem)
        return True
    except (smtplib.SMTPException, OSError) as erro:
        print(f"⚠️  Não foi possível enviar o e-mail para {para}: {erro}", flush=True)
        return False
