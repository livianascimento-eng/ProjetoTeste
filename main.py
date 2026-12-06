"""Ponto de partida do sistema: cria o app e junta as duas partes.

- conta.py   -> conta da cliente: entrar, criar conta, meus agendamentos
- cliente.py -> site de agendamento das clientes  (http://127.0.0.1:5000/)
- salao.py   -> sistema interno do salão, com senha (http://127.0.0.1:5000/salao)
"""
from flask import Flask, render_template
from flask_limiter.errors import RateLimitExceeded
from flask_wtf.csrf import CSRFError, CSRFProtect

import formatos
from cliente import bp as cliente_bp
from conta import bp as conta_bp
from config import FRASE_SALAO, NOME_SALAO, SECRET_KEY, WHATSAPP_SALAO
from db import close_db
from extensoes import limiter
from salao import bp as salao_bp

app = Flask(__name__)
app.config["SECRET_KEY"] = SECRET_KEY  # necessário para usar a "session"
app.teardown_appcontext(close_db)
CSRFProtect(app)  # exige o código secreto (csrf_token) em todo formulário POST
limiter.init_app(app)  # ativa o limite de tentativas

app.register_blueprint(cliente_bp)
app.register_blueprint(conta_bp)
app.register_blueprint(salao_bp)

# Filtros usados nos templates: {{ valor | reais }}, {{ dia | dia_curto }} ...
FILTROS = (
    "reais", "data_hora", "hora", "dia_curto", "dia_por_extenso", "telefone",
    "periodo", "duracao", "minutos", "data_texto",
)
for nome in FILTROS:
    app.add_template_filter(getattr(formatos, nome), nome)


@app.context_processor
def variaveis_globais():
    """Variáveis disponíveis em todos os templates."""
    iniciais = "".join(parte[0] for parte in NOME_SALAO.split()[:2]).upper()
    return {
        "NOME_SALAO": NOME_SALAO,
        "FRASE_SALAO": FRASE_SALAO,
        "INICIAIS_SALAO": iniciais,
        "FUNCIONAMENTO": formatos.texto_funcionamento(),
        "WHATSAPP_SALAO": WHATSAPP_SALAO,
    }


@app.errorhandler(CSRFError)
def erro_csrf(erro):
    """Formulário sem o código secreto (ou página aberta há muito tempo)."""
    return "A página expirou. Volte, aperte F5 e tente de novo.", 400


@app.errorhandler(RateLimitExceeded)
def muitas_tentativas(erro):
    """Passou do limite de tentativas de login."""
    mensagem = "Muitas tentativas seguidas. Espere 1 minuto e tente de novo."
    return render_template("salao/login.html", erro=mensagem), 429


if __name__ == "__main__":
    print("Site da cliente:  http://127.0.0.1:5000")
    print("Sistema do salão: http://127.0.0.1:5000/salao")
    app.run(debug=True)
