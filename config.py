"""Configurações do salão. Mude aqui e o sistema inteiro acompanha."""
import os
import re
from datetime import time

from dotenv import load_dotenv

load_dotenv(override=True)  # lê o arquivo .env e coloca os valores nas variáveis de ambiente

NOME_SALAO = "Studio Rosé"
FRASE_SALAO = "Beleza com hora marcada."

# Áreas de atendimento. Cada profissional e cada serviço pertencem a uma delas.
AREAS = ["Cabelo", "Unhas", "Depilação", "Sobrancelha", "Maquiagem"]

# Horário de funcionamento por dia da semana (igual para todas as profissionais).
# 0 = segunda, 1 = terça ... 5 = sábado, 6 = domingo. None = fechado.
HORARIOS = {
    0: (time(8, 0), time(18, 0)),
    1: (time(8, 0), time(18, 0)),
    2: (time(8, 0), time(18, 0)),
    3: (time(8, 0), time(18, 0)),
    4: (time(8, 0), time(18, 0)),
    5: (time(8, 0), time(14, 0)),
    6: None,
}

# Pausa de almoço (igual para todas). Nenhum horário é oferecido nesse intervalo.
ALMOCO = (time(12, 0), time(13, 0))
DIAS_COM_ALMOCO = {0, 1, 2, 3, 4}  # sábado fecha às 14h, então não tem almoço

INTERVALO_MINUTOS = 30  # de quanto em quanto tempo os horários aparecem
ESPERA_MAXIMA_MINUTOS = 60  # espera máxima oferecida entre um serviço e outro da mesma visita
ANTECEDENCIA_CANCELAMENTO_HORAS = 2  # a cliente cancela pelo site até X horas antes

# ---------- Contato e e-mail ----------
# Estes dados ficam no .env (não vão para o GitHub). Para configurar: python configurar.py

# WhatsApp do salão (só números, com DDD). Vazio = o botão "Falar com o salão" não aparece.
WHATSAPP_SALAO = re.sub(r"\D", "", os.environ.get("WHATSAPP_SALAO", ""))

# E-mail: "terminal" = só mostra o e-mail no terminal (para testar sem configurar nada)
#         "smtp"     = envia de verdade, pela conta configurada abaixo
MODO_EMAIL = os.environ.get("MODO_EMAIL", "terminal")
SMTP_SERVIDOR = os.environ.get("SMTP_SERVIDOR", "smtp.gmail.com")
SMTP_PORTA = int(os.environ.get("SMTP_PORTA", "587"))
SMTP_USUARIO = os.environ.get("SMTP_USUARIO", "")
SMTP_SENHA = os.environ.get("SMTP_SENHA", "")
DIAS_A_FRENTE = 14      # até quantos dias no futuro dá para agendar

# Segurança: os valores secretos ficam no arquivo .env, que NÃO vai para o GitHub
SECRET_KEY = os.environ.get("SECRET_KEY")
SENHA_SALAO_HASH = os.environ.get("SENHA_SALAO_HASH")

if not SECRET_KEY or not SENHA_SALAO_HASH:
    raise RuntimeError(
        "Faltam SECRET_KEY e/ou SENHA_SALAO_HASH no arquivo .env. "
        "Veja o .env.example e rode: python definir_senha.py"
    )
