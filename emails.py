"""Envio de e-mails.

Modo "terminal" (o padrão por enquanto): o e-mail não sai de verdade,
ele aparece no terminal onde o servidor está rodando. Serve para testar
"esqueci minha senha" sem configurar nenhuma conta de e-mail.
"""
from config import MODO_EMAIL


def enviar_email(para, assunto, texto):
    if MODO_EMAIL == "terminal":
        linha = "=" * 64
        print(f"\n{linha}\n📧 E-MAIL (modo terminal, não foi enviado de verdade)\n"
              f"Para: {para}\nAssunto: {assunto}\n{linha}\n{texto}\n{linha}\n", flush=True)
        return
    raise NotImplementedError("Envio real de e-mail entra na etapa 6.")
