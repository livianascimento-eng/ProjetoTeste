"""Site de agendamento da cliente, em 4 passos:
1. Seus dados  ->  2. Serviço  ->  3. Dia e horário  ->  4. Confirmar

O que a cliente escolhe vai sendo guardado na "session" (um cookie seguro do
navegador), para lembrar as escolhas de uma página para a outra.
"""
from datetime import datetime, timedelta

from flask import Blueprint, redirect, render_template, request, session, url_for

from agenda import dias_disponiveis, escolher_profissional, horarios_livres
from config import AREAS
from db import get_db
from formatos import FORMATO_BANCO, ler_data, so_numeros

bp = Blueprint("cliente", __name__)


# ---------- Funções auxiliares ----------

def rascunho():
    """O que a cliente já escolheu até agora."""
    return session.get("agendamento", {})


def guardar(**campos):
    dados = rascunho()
    dados.update(campos)
    session["agendamento"] = dados


def servico_escolhido():
    servico_id = rascunho().get("servico_id")
    if not servico_id:
        return None
    return get_db().execute(
        "SELECT id, nome, area, preco_centavos, duracao_minutos "
        "FROM servicos WHERE id = ? AND ativo = 1",
        (servico_id,),
    ).fetchone()


def profissionais_da_area(area):
    return get_db().execute(
        "SELECT id, nome FROM profissionais WHERE ativo = 1 AND area = ? ORDER BY nome",
        (area,),
    ).fetchall()


# ---------- Passo 1: dados da cliente ----------

@bp.route("/", methods=["GET", "POST"])
def inicio():
    erro = None
    nome = rascunho().get("nome", "")
    telefone = rascunho().get("telefone", "")

    if request.method == "POST":
        nome = request.form.get("nome", "").strip()
        telefone = so_numeros(request.form.get("telefone"))

        if not nome:
            erro = "Como podemos te chamar?"
        elif len(telefone) not in (10, 11):
            erro = "Digite o WhatsApp com DDD. Ex.: (92) 99123-4567"
        else:
            guardar(nome=nome, telefone=telefone)
            return redirect(url_for("cliente.servico"))

    return render_template("cliente/inicio.html", erro=erro, nome=nome, telefone=telefone, passo=1)


# ---------- Passo 2: serviço ----------

@bp.route("/servico")
def servico():
    if not rascunho().get("telefone"):
        return redirect(url_for("cliente.inicio"))

    servicos = get_db().execute(
        "SELECT id, nome, area, descricao, preco_centavos, duracao_minutos "
        "FROM servicos WHERE ativo = 1 ORDER BY nome"
    ).fetchall()
    areas = [a for a in AREAS if any(s["area"] == a for s in servicos)]

    area = request.args.get("area")
    if area not in areas:
        escolhido = servico_escolhido()
        area = escolhido["area"] if escolhido else (areas[0] if areas else None)

    return render_template(
        "cliente/servico.html",
        areas=areas,
        area=area,
        servicos=[s for s in servicos if s["area"] == area],
        selecionado=rascunho().get("servico_id"),
        primeiro_nome=rascunho()["nome"].split()[0],
        passo=2,
    )


@bp.route("/servico/<int:servico_id>")
def escolher_servico(servico_id):
    guardar(servico_id=servico_id, profissional_id=None)
    return redirect(url_for("cliente.horario"))


# ---------- Passo 3: dia, profissional e horário ----------

@bp.route("/horario")
def horario():
    servico = servico_escolhido()
    if not rascunho().get("telefone") or not servico:
        return redirect(url_for("cliente.servico"))

    db = get_db()
    dias = dias_disponiveis()
    dia = ler_data(request.args.get("data")) or ler_data(rascunho().get("data"))
    if dia not in dias:
        dia = dias[0] if dias else None

    profissionais = profissionais_da_area(servico["area"])
    if "profissional" in request.args:
        guardar(profissional_id=request.args.get("profissional") or None)
    preferida_id = rascunho().get("profissional_id")
    preferida = next((p for p in profissionais if str(p["id"]) == str(preferida_id)), None)

    horarios = horarios_livres(db, servico, dia, preferida["id"] if preferida else None) if dia else []

    return render_template(
        "cliente/horario.html",
        servico=servico,
        dias=dias,
        dia=dia,
        profissionais=profissionais,
        preferida=preferida,
        horarios=horarios,
        passo=3,
    )


# ---------- Passo 4: confirmar ----------

@bp.route("/confirmar", methods=["GET", "POST"])
def confirmar():
    servico = servico_escolhido()
    if not rascunho().get("telefone") or not servico:
        return redirect(url_for("cliente.servico"))

    db = get_db()

    # Vindo da tela de horários, o dia e a hora chegam pela URL
    if request.method == "GET" and request.args.get("hora"):
        guardar(data=request.args.get("data"), hora=request.args.get("hora"))

    dados = rascunho()
    dia = ler_data(dados.get("data"))
    profissionais = profissionais_da_area(servico["area"])
    preferida = next(
        (p for p in profissionais if str(p["id"]) == str(dados.get("profissional_id"))), None
    )
    preferida_id = preferida["id"] if preferida else None

    # Confere se o horário continua livre (outra cliente pode ter pegado)
    livres = horarios_livres(db, servico, dia, preferida_id) if dia else []
    if dados.get("hora") not in livres:
        return render_template(
            "cliente/horario_ocupado.html", passo=3
        )

    if request.method == "POST":
        inicio_atendimento = datetime.combine(dia, datetime.strptime(dados["hora"], "%H:%M").time())
        profissional = escolher_profissional(db, servico, inicio_atendimento, preferida_id)
        if profissional is None:
            return render_template("cliente/horario_ocupado.html", passo=3)

        # Procura a cliente pelo telefone; se for a primeira vez, cadastra
        cliente = db.execute(
            "SELECT id FROM clientes WHERE telefone = ?", (dados["telefone"],)
        ).fetchone()
        if cliente:
            cliente_id = cliente["id"]
        else:
            cliente_id = db.execute(
                "INSERT INTO clientes (nome, telefone) VALUES (?, ?)",
                (dados["nome"], dados["telefone"]),
            ).lastrowid

        fim_atendimento = inicio_atendimento + timedelta(minutes=servico["duracao_minutos"])
        agendamento_id = db.execute(
            "INSERT INTO agendamentos "
            "(cliente_id, profissional_id, data_hora_inicio, data_hora_fim) VALUES (?, ?, ?, ?)",
            (
                cliente_id,
                profissional["id"],
                inicio_atendimento.strftime(FORMATO_BANCO),
                fim_atendimento.strftime(FORMATO_BANCO),
            ),
        ).lastrowid
        db.execute(
            "INSERT INTO agendamento_servicos "
            "(agendamento_id, servico_id, preco_cobrado_centavos) VALUES (?, ?, ?)",
            (agendamento_id, servico["id"], servico["preco_centavos"]),
        )
        db.commit()

        # Mantém nome e telefone (para agendar outro serviço), limpa o resto
        session["agendamento"] = {"nome": dados["nome"], "telefone": dados["telefone"]}
        session["ultimo_agendamento"] = agendamento_id
        return redirect(url_for("cliente.pronto"))

    return render_template(
        "cliente/confirmar.html",
        servico=servico,
        dia=dia,
        hora=dados["hora"],
        preferida=preferida,
        nome=dados["nome"],
        passo=4,
    )


@bp.route("/pronto")
def pronto():
    agendamento_id = session.get("ultimo_agendamento")
    agendamento = get_db().execute(
        """
        SELECT a.data_hora_inicio, c.nome AS cliente, p.nome AS profissional,
               s.nome AS servico, ags.preco_cobrado_centavos AS preco
        FROM agendamentos a
        JOIN clientes c ON c.id = a.cliente_id
        JOIN profissionais p ON p.id = a.profissional_id
        JOIN agendamento_servicos ags ON ags.agendamento_id = a.id
        JOIN servicos s ON s.id = ags.servico_id
        WHERE a.id = ?
        """,
        (agendamento_id,),
    ).fetchone()
    if agendamento is None:
        return redirect(url_for("cliente.inicio"))

    inicio_atendimento = datetime.strptime(agendamento["data_hora_inicio"], FORMATO_BANCO)
    return render_template("cliente/pronto.html", a=agendamento, inicio=inicio_atendimento)
