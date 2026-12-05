"""Sistema interno do salão. Tudo aqui exige senha."""
import sqlite3
from datetime import date, datetime, timedelta

from flask import Blueprint, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from agenda import escolher_profissional, horarios_livres
from config import AREAS, SENHA_SALAO_HASH
from db import get_db
from extensoes import limiter
from formatos import FORMATO_BANCO, converter_preco, ler_data, so_numeros

bp = Blueprint("salao", __name__, url_prefix="/salao")

STATUS_VALIDOS = ("agendado", "concluido", "cancelado", "faltou")


@bp.before_request
def exigir_login():
    """Roda antes de toda página do salão: sem login, vai para a tela de senha."""
    if request.endpoint != "salao.login" and not session.get("salao_logado"):
        return redirect(url_for("salao.login"))


# ---------- Login ----------

@bp.route("/entrar", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])  # no máximo 5 tentativas por minuto
def login():
    erro = None
    if request.method == "POST":
        senha = request.form.get("senha", "")
        # Embaralha a senha digitada do mesmo jeito e compara com o hash guardado
        if check_password_hash(SENHA_SALAO_HASH, senha):
            session["salao_logado"] = True
            return redirect(url_for("salao.agenda"))
        erro = "Senha incorreta."
    return render_template("salao/login.html", erro=erro)


@bp.route("/sair")
def sair():
    session.pop("salao_logado", None)
    return redirect(url_for("salao.login"))


# ---------- Agenda ----------

CONSULTA_AGENDAMENTOS = """
    SELECT a.id, a.data_hora_inicio, a.data_hora_fim, a.status, a.criado_em, a.origem,
           c.nome AS cliente, c.telefone,
           p.nome AS profissional,
           GROUP_CONCAT(s.nome, ', ') AS servicos,
           SUM(ags.preco_cobrado_centavos) AS total_centavos
    FROM agendamentos a
    JOIN clientes c       ON c.id = a.cliente_id
    JOIN profissionais p  ON p.id = a.profissional_id
    LEFT JOIN agendamento_servicos ags ON ags.agendamento_id = a.id
    LEFT JOIN servicos s  ON s.id = ags.servico_id
"""


@bp.route("/")
def agenda():
    db = get_db()
    dia = ler_data(request.args.get("data")) or date.today()
    inicio_dia = datetime.combine(dia, datetime.min.time())
    fim_dia = inicio_dia + timedelta(days=1)

    do_dia = db.execute(
        CONSULTA_AGENDAMENTOS
        + " WHERE a.data_hora_inicio >= ? AND a.data_hora_inicio < ?"
        + " GROUP BY a.id ORDER BY a.data_hora_inicio",
        (inicio_dia.strftime(FORMATO_BANCO), fim_dia.strftime(FORMATO_BANCO)),
    ).fetchall()

    # Agendamentos que as clientes marcaram pelo site nas últimas 24 horas (de qualquer dia)
    limite_novos = (datetime.now() - timedelta(hours=24)).strftime(FORMATO_BANCO)
    novos = db.execute(
        CONSULTA_AGENDAMENTOS
        + " WHERE a.criado_em >= ? AND a.status = 'agendado' AND a.origem = 'site'"
        + " GROUP BY a.id ORDER BY a.criado_em DESC",
        (limite_novos,),
    ).fetchall()

    resumo = {
        "total": sum(1 for a in do_dia if a["status"] in ("agendado", "concluido")),
        "concluidos": sum(1 for a in do_dia if a["status"] == "concluido"),
        "faturamento": sum(
            a["total_centavos"] or 0 for a in do_dia if a["status"] in ("agendado", "concluido")
        ),
    }

    return render_template(
        "salao/agenda.html",
        dia=dia,
        hoje=date.today(),
        dia_anterior=dia - timedelta(days=1),
        dia_seguinte=dia + timedelta(days=1),
        agendamentos=do_dia,
        novos=novos,
        resumo=resumo,
    )


@bp.route("/agenda/novo", methods=["GET", "POST"])
def novo_agendamento():
    """Agendamento feito pela recepção: só nome e telefone, sem conta.
    Usa as mesmas regras de horário livre do site."""
    db = get_db()
    form = request.form if request.method == "POST" else request.args

    servicos = db.execute(
        "SELECT id, nome, area, preco_centavos, duracao_minutos "
        "FROM servicos WHERE ativo = 1 ORDER BY area, nome"
    ).fetchall()
    servico = next((s for s in servicos if str(s["id"]) == form.get("servico")), None)

    dia = ler_data(form.get("data")) or date.today()

    profissionais = []
    preferida = None
    horarios = []
    if servico:
        profissionais = db.execute(
            "SELECT id, nome FROM profissionais WHERE ativo = 1 AND area = ? ORDER BY nome",
            (servico["area"],),
        ).fetchall()
        preferida = next(
            (p for p in profissionais if str(p["id"]) == form.get("profissional")), None
        )
        if dia >= date.today():
            horarios = horarios_livres(db, servico, dia, preferida["id"] if preferida else None)

    hora = form.get("hora") if form.get("hora") in horarios else None
    nome = form.get("nome", "").strip()
    telefone = form.get("telefone", "")
    observacoes = form.get("observacoes", "").strip()
    erro = None

    if request.method == "POST":
        numeros = so_numeros(telefone)
        if not hora:
            erro = "Esse horário não está mais livre. Escolha outro."
        elif not nome:
            erro = "Digite o nome da cliente."
        elif len(numeros) not in (10, 11):
            erro = "Digite o telefone com DDD. Ex.: (92) 99123-4567"
        else:
            inicio = datetime.combine(dia, datetime.strptime(hora, "%H:%M").time())
            profissional = escolher_profissional(
                db, servico, inicio, preferida["id"] if preferida else None
            )
            if profissional is None:
                erro = "Esse horário não está mais livre. Escolha outro."
            else:
                # Mesma cliente = mesmo telefone. Se não existir, cadastra sem e-mail.
                cliente = db.execute(
                    "SELECT id FROM clientes WHERE telefone = ?", (numeros,)
                ).fetchone()
                if cliente:
                    cliente_id = cliente["id"]
                else:
                    cliente_id = db.execute(
                        "INSERT INTO clientes (nome, telefone) VALUES (?, ?)", (nome, numeros)
                    ).lastrowid

                fim = inicio + timedelta(minutes=servico["duracao_minutos"])
                agendamento_id = db.execute(
                    "INSERT INTO agendamentos (cliente_id, profissional_id, data_hora_inicio, "
                    "data_hora_fim, observacoes, origem) VALUES (?, ?, ?, ?, ?, 'recepcao')",
                    (
                        cliente_id,
                        profissional["id"],
                        inicio.strftime(FORMATO_BANCO),
                        fim.strftime(FORMATO_BANCO),
                        observacoes or None,
                    ),
                ).lastrowid
                db.execute(
                    "INSERT INTO agendamento_servicos "
                    "(agendamento_id, servico_id, preco_cobrado_centavos) VALUES (?, ?, ?)",
                    (agendamento_id, servico["id"], servico["preco_centavos"]),
                )
                db.commit()
                return redirect(url_for("salao.agenda", data=dia.isoformat()))

    return render_template(
        "salao/novo_agendamento.html",
        servicos=servicos,
        areas=[a for a in AREAS if any(s["area"] == a for s in servicos)],
        servico=servico,
        dia=dia,
        hoje=date.today(),
        profissionais=profissionais,
        preferida=preferida,
        horarios=horarios,
        hora=hora,
        nome=nome,
        telefone=telefone,
        observacoes=observacoes,
        erro=erro,
    )


@bp.route("/agenda/<int:agendamento_id>/status", methods=["POST"])
def mudar_status(agendamento_id):
    novo_status = request.form.get("status")
    if novo_status in STATUS_VALIDOS:
        db = get_db()
        db.execute(
            "UPDATE agendamentos SET status = ? WHERE id = ?", (novo_status, agendamento_id)
        )
        db.commit()
    return redirect(request.referrer or url_for("salao.agenda"))


# ---------- Clientes ----------

@bp.route("/clientes")
def clientes():
    lista = get_db().execute(
        """
        SELECT c.id, c.nome, c.telefone,
               COUNT(a.id) AS total_agendamentos,
               MAX(a.data_hora_inicio) AS ultimo
        FROM clientes c
        LEFT JOIN agendamentos a ON a.cliente_id = c.id
        GROUP BY c.id
        ORDER BY c.id
        """
    ).fetchall()
    return render_template("salao/clientes.html", clientes=lista)


# ---------- Serviços ----------

@bp.route("/servicos")
def servicos():
    lista = get_db().execute(
        "SELECT id, nome, area, descricao, preco_centavos, duracao_minutos "
        "FROM servicos WHERE ativo = 1 ORDER BY area, nome"
    ).fetchall()
    return render_template("salao/servicos.html", servicos=lista)


@bp.route("/servicos/novo", methods=["GET", "POST"])
def novo_servico():
    erro = None
    dados = {}

    if request.method == "POST":
        campos = ("nome", "area", "descricao", "preco", "duracao")
        dados = {campo: request.form.get(campo, "").strip() for campo in campos}

        preco_centavos = converter_preco(dados["preco"])
        duracao = int(dados["duracao"]) if dados["duracao"].isdigit() else 0

        if not dados["nome"]:
            erro = "O nome é obrigatório."
        elif dados["area"] not in AREAS:
            erro = "Escolha a área do serviço."
        elif preco_centavos is None:
            erro = "Preço inválido. Use o formato 45,90."
        elif duracao <= 0:
            erro = "A duração deve ser um número de minutos maior que zero."
        else:
            db = get_db()
            try:
                db.execute(
                    "INSERT INTO servicos (nome, area, descricao, preco_centavos, duracao_minutos) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (dados["nome"], dados["area"], dados["descricao"] or None,
                     preco_centavos, duracao),
                )
                db.commit()
                return redirect(url_for("salao.servicos"))
            except sqlite3.IntegrityError:
                erro = "Já existe um serviço com esse nome."

    return render_template("salao/servico_form.html", erro=erro, dados=dados, areas=AREAS)


# ---------- Profissionais ----------

@bp.route("/profissionais")
def profissionais():
    lista = get_db().execute(
        "SELECT id, nome, area, telefone FROM profissionais WHERE ativo = 1 ORDER BY area, nome"
    ).fetchall()
    return render_template("salao/profissionais.html", profissionais=lista)


@bp.route("/profissionais/nova", methods=["GET", "POST"])
def nova_profissional():
    erro = None
    dados = {}

    if request.method == "POST":
        campos = ("nome", "area", "telefone")
        dados = {campo: request.form.get(campo, "").strip() for campo in campos}

        if not dados["nome"]:
            erro = "O nome é obrigatório."
        elif dados["area"] not in AREAS:
            erro = "Escolha a área em que a profissional atende."
        else:
            db = get_db()
            db.execute(
                "INSERT INTO profissionais (nome, area, telefone) VALUES (?, ?, ?)",
                (dados["nome"], dados["area"], so_numeros(dados["telefone"]) or None),
            )
            db.commit()
            return redirect(url_for("salao.profissionais"))

    return render_template("salao/profissional_form.html", erro=erro, dados=dados, areas=AREAS)
