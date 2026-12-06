"""Conta da cliente: criar conta, entrar, sair, esqueci a senha e "Meus agendamentos"."""
import re
from datetime import datetime, timedelta

from flask import (
    Blueprint, current_app, flash, redirect, render_template, request, session, url_for,
)
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from werkzeug.security import check_password_hash, generate_password_hash

from agenda import espera_ao_cancelar
from config import ANTECEDENCIA_CANCELAMENTO_HORAS
from db import get_db
from emails import enviar_email
from extensoes import limiter
from formatos import FORMATO_BANCO, so_numeros

bp = Blueprint("conta", __name__)

VALIDADE_LINK_SENHA = 60 * 60  # o link de "esqueci a senha" vale 1 hora (em segundos)
EMAIL_VALIDO = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# ---------- Quem está logada ----------

def cliente_logada():
    """A cliente que está logada agora, ou None."""
    cliente_id = session.get("cliente_id")
    if not cliente_id:
        return None
    return get_db().execute(
        "SELECT id, nome, telefone, email FROM clientes WHERE id = ? AND senha_hash IS NOT NULL",
        (cliente_id,),
    ).fetchone()


@bp.app_context_processor
def disponibilizar_cliente():
    """Deixa `cliente_atual` disponível em todos os templates (para o topo do site)."""
    return {"cliente_atual": cliente_logada()}


def entrar_como(cliente_id):
    session.pop("agendamento", None)  # começa um agendamento novo, sem sobras
    session["cliente_id"] = cliente_id


# ---------- Criar conta ----------

@bp.route("/criar-conta", methods=["GET", "POST"])
@limiter.limit("10 per hour", methods=["POST"])
def criar_conta():
    if cliente_logada():
        return redirect(url_for("cliente.servico"))

    erro = None
    dados = {}
    if request.method == "POST":
        dados = {
            "nome": request.form.get("nome", "").strip(),
            "email": request.form.get("email", "").strip().lower(),
            "telefone": request.form.get("telefone", ""),
        }
        senha = request.form.get("senha", "")
        confirmacao = request.form.get("confirmacao", "")
        telefone = so_numeros(dados["telefone"])
        db = get_db()

        if not dados["nome"]:
            erro = "Como podemos te chamar?"
        elif not EMAIL_VALIDO.match(dados["email"]):
            erro = "Digite um e-mail válido."
        elif len(telefone) not in (10, 11):
            erro = "Digite o WhatsApp com DDD. Ex.: (92) 99123-4567"
        elif len(senha) < 8:
            erro = "A senha precisa ter pelo menos 8 caracteres."
        elif senha != confirmacao:
            erro = "As duas senhas não são iguais."
        elif db.execute("SELECT 1 FROM clientes WHERE email = ?", (dados["email"],)).fetchone():
            erro = "Já existe uma conta com esse e-mail. Tente entrar ou use \"Esqueci minha senha\"."
        else:
            existente = db.execute(
                "SELECT id, senha_hash FROM clientes WHERE telefone = ?", (telefone,)
            ).fetchone()
            senha_hash = generate_password_hash(senha)

            if existente and existente["senha_hash"]:
                erro = "Esse WhatsApp já tem uma conta. Entre com o e-mail dela ou use \"Esqueci minha senha\"."
            elif existente:
                # Já veio pela recepção: liga a conta ao cadastro que existe (e aos agendamentos dele)
                db.execute(
                    "UPDATE clientes SET nome = ?, email = ?, senha_hash = ? WHERE id = ?",
                    (dados["nome"], dados["email"], senha_hash, existente["id"]),
                )
                cliente_id = existente["id"]
            else:
                cliente_id = db.execute(
                    "INSERT INTO clientes (nome, telefone, email, senha_hash) VALUES (?, ?, ?, ?)",
                    (dados["nome"], telefone, dados["email"], senha_hash),
                ).lastrowid

            if not erro:
                db.commit()
                entrar_como(cliente_id)
                return redirect(url_for("cliente.servico"))

    return render_template("conta/criar.html", erro=erro, dados=dados)


# ---------- Entrar e sair ----------

@bp.route("/entrar", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
def entrar():
    if cliente_logada():
        return redirect(url_for("cliente.servico"))

    erro = None
    email = ""
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        senha = request.form.get("senha", "")
        cliente = get_db().execute(
            "SELECT id, senha_hash FROM clientes WHERE email = ?", (email,)
        ).fetchone()
        # Mesma mensagem para e-mail errado e senha errada: não revela quem tem conta
        if cliente and cliente["senha_hash"] and check_password_hash(cliente["senha_hash"], senha):
            entrar_como(cliente["id"])
            return redirect(url_for("cliente.servico"))
        erro = "E-mail ou senha incorretos."

    return render_template("conta/entrar.html", erro=erro, email=email)


@bp.route("/sair")
def sair():
    session.pop("cliente_id", None)
    session.pop("agendamento", None)
    return redirect(url_for("conta.entrar"))


# ---------- Esqueci minha senha ----------

def _serializador():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="nova-senha")


def _gerar_token(cliente):
    # Inclui um pedaço do hash atual: depois que a senha muda, o link antigo para de valer
    return _serializador().dumps({"id": cliente["id"], "h": cliente["senha_hash"][-10:]})


@bp.route("/esqueci-senha", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
def esqueci_senha():
    enviado = False
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        cliente = get_db().execute(
            "SELECT id, nome, email, senha_hash FROM clientes WHERE email = ? AND senha_hash IS NOT NULL",
            (email,),
        ).fetchone()
        if cliente:
            link = url_for("conta.nova_senha", token=_gerar_token(cliente), _external=True)
            enviar_email(
                cliente["email"],
                "Criar uma nova senha",
                f"Olá, {cliente['nome'].split()[0]}!\n\n"
                f"Para criar uma nova senha, abra o link abaixo (vale por 1 hora):\n{link}\n\n"
                "Se não foi você que pediu, pode ignorar este e-mail.",
            )
        enviado = True  # responde igual, exista ou não a conta
    return render_template("conta/esqueci.html", enviado=enviado)


@bp.route("/nova-senha/<token>", methods=["GET", "POST"])
def nova_senha(token):
    db = get_db()
    try:
        dados = _serializador().loads(token, max_age=VALIDADE_LINK_SENHA)
    except SignatureExpired:
        return render_template("conta/nova_senha.html", invalido="Esse link expirou. Peça um novo.")
    except BadSignature:
        return render_template("conta/nova_senha.html", invalido="Esse link não é válido.")

    cliente = db.execute(
        "SELECT id, senha_hash FROM clientes WHERE id = ?", (dados["id"],)
    ).fetchone()
    if not cliente or not cliente["senha_hash"] or cliente["senha_hash"][-10:] != dados["h"]:
        return render_template("conta/nova_senha.html", invalido="Esse link já foi usado. Peça um novo.")

    erro = None
    if request.method == "POST":
        senha = request.form.get("senha", "")
        if len(senha) < 8:
            erro = "A senha precisa ter pelo menos 8 caracteres."
        elif senha != request.form.get("confirmacao", ""):
            erro = "As duas senhas não são iguais."
        else:
            db.execute(
                "UPDATE clientes SET senha_hash = ? WHERE id = ?",
                (generate_password_hash(senha), cliente["id"]),
            )
            db.commit()
            entrar_como(cliente["id"])
            flash("Senha alterada! Você já está dentro da sua conta.")
            return redirect(url_for("conta.meus_agendamentos"))

    return render_template("conta/nova_senha.html", erro=erro, invalido=None)


# ---------- Meus agendamentos ----------

def pode_cancelar(servico, agora=None):
    """Só serviços 'agendado' e com pelo menos X horas de antecedência."""
    agora = agora or datetime.now()
    inicio = datetime.strptime(servico["data_hora_inicio"], FORMATO_BANCO)
    return servico["status"] == "agendado" and inicio - agora >= timedelta(hours=ANTECEDENCIA_CANCELAMENTO_HORAS)


@bp.route("/meus-agendamentos")
def meus_agendamentos():
    cliente = cliente_logada()
    if not cliente:
        return redirect(url_for("conta.entrar"))

    linhas = get_db().execute(
        """
        SELECT a.id, a.visita_id, a.data_hora_inicio, a.data_hora_fim, a.status,
               p.nome AS profissional, s.nome AS servico, ags.preco_cobrado_centavos AS preco
        FROM agendamentos a
        JOIN profissionais p ON p.id = a.profissional_id
        JOIN agendamento_servicos ags ON ags.agendamento_id = a.id
        JOIN servicos s ON s.id = ags.servico_id
        WHERE a.cliente_id = ?
        ORDER BY a.data_hora_inicio
        """,
        (cliente["id"],),
    ).fetchall()

    # Junta os serviços por visita
    visitas = {}
    for linha in linhas:
        visitas.setdefault(linha["visita_id"], []).append(linha)

    agora = datetime.now()
    proximas, historico = [], []
    for servicos in visitas.values():
        ultimo_fim = datetime.strptime(servicos[-1]["data_hora_fim"], FORMATO_BANCO)
        visita = {
            "servicos": servicos,
            "dia": datetime.strptime(servicos[0]["data_hora_inicio"], FORMATO_BANCO).date(),
            "total": sum(s["preco"] for s in servicos if s["status"] in ("agendado", "concluido")),
            "cancelaveis": {s["id"] for s in servicos if pode_cancelar(s, agora)},
        }
        ativa = any(s["status"] == "agendado" for s in servicos)
        (proximas if ultimo_fim > agora and ativa else historico).append(visita)

    historico.reverse()  # mais recentes primeiro
    return render_template(
        "conta/meus.html",
        proximas=proximas,
        historico=historico,
        antecedencia=ANTECEDENCIA_CANCELAMENTO_HORAS,
    )


@bp.route("/meus-agendamentos/<int:agendamento_id>/cancelar", methods=["GET", "POST"])
def cancelar(agendamento_id):
    cliente = cliente_logada()
    if not cliente:
        return redirect(url_for("conta.entrar"))

    db = get_db()
    servico = db.execute(
        """
        SELECT a.id, a.visita_id, a.data_hora_inicio, a.data_hora_fim, a.status,
               p.nome AS profissional, s.nome AS servico
        FROM agendamentos a
        JOIN profissionais p ON p.id = a.profissional_id
        JOIN agendamento_servicos ags ON ags.agendamento_id = a.id
        JOIN servicos s ON s.id = ags.servico_id
        WHERE a.id = ? AND a.cliente_id = ?
        """,
        (agendamento_id, cliente["id"]),
    ).fetchone()

    # Só a dona do agendamento pode cancelar, e só dentro do prazo
    if servico is None or not pode_cancelar(servico):
        flash("Esse serviço não pode mais ser cancelado pelo site. Fale com o salão pelo WhatsApp.")
        return redirect(url_for("conta.meus_agendamentos"))

    if request.method == "POST":
        db.execute("UPDATE agendamentos SET status = 'cancelado' WHERE id = ?", (agendamento_id,))
        db.commit()
        flash(f"{servico['servico']} cancelado.")
        return redirect(url_for("conta.meus_agendamentos"))

    # Se for um serviço do meio da visita, mostra quanto tempo ela vai esperar
    espera = espera_ao_cancelar(db, agendamento_id)
    vizinhos = None
    if espera:
        resto = db.execute(
            """
            SELECT a.data_hora_inicio, a.data_hora_fim, s.nome AS servico
            FROM agendamentos a
            JOIN agendamento_servicos ags ON ags.agendamento_id = a.id
            JOIN servicos s ON s.id = ags.servico_id
            WHERE a.visita_id = ? AND a.status IN ('agendado', 'concluido')
            ORDER BY a.data_hora_inicio
            """,
            (servico["visita_id"],),
        ).fetchall()
        posicao = [r["data_hora_inicio"] for r in resto].index(servico["data_hora_inicio"])
        vizinhos = {"antes": resto[posicao - 1], "depois": resto[posicao + 1]}

    return render_template("conta/cancelar.html", s=servico, espera=espera, vizinhos=vizinhos)
