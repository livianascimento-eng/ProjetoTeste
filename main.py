import sqlite3
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation

from flask import Flask, redirect, render_template, request, url_for

from db import close_db, get_db

app = Flask(__name__)
app.teardown_appcontext(close_db)


@app.template_filter("reais")
def formatar_reais(centavos):
    """Transforma 4590 em 'R$ 45,90' para mostrar na tela."""
    reais = f"{centavos / 100:,.2f}"  # 4590 -> '45.90' ; 123456 -> '1,234.56'
    reais = reais.replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {reais}"


FORMATO_BANCO = "%Y-%m-%d %H:%M:%S"  # formato das datas no banco
STATUS_VALIDOS = ("agendado", "concluido", "cancelado", "faltou")


@app.template_filter("data_hora")
def formatar_data_hora(texto):
    """Transforma '2026-12-05 14:00:00' em '05/12/2026 14:00'."""
    return datetime.strptime(texto, FORMATO_BANCO).strftime("%d/%m/%Y %H:%M")


@app.template_filter("hora")
def formatar_hora(texto):
    """Transforma '2026-12-05 14:40:00' em '14:40'."""
    return datetime.strptime(texto, FORMATO_BANCO).strftime("%H:%M")


def converter_preco(texto):
    """Transforma o que o usuário digitou ('45,90', '45.90', 'R$ 1.200,00') em centavos.
    Devolve None se o valor for inválido."""
    texto = texto.replace("R$", "").strip()
    if "," in texto:
        # formato brasileiro: ponto separa milhar, vírgula separa centavos
        texto = texto.replace(".", "").replace(",", ".")
    try:
        valor = Decimal(texto)
    except InvalidOperation:
        return None
    if not valor.is_finite() or valor < 0:
        return None
    return int(valor * 100)


@app.route("/")
def inicio():
    return redirect(url_for("listar_agendamentos"))


# ---------- Clientes ----------

@app.route("/clientes")
def listar_clientes():
    clientes = get_db().execute(
        "SELECT id, nome, telefone, email FROM clientes ORDER BY id"
    ).fetchall()
    return render_template("clientes/lista.html", clientes=clientes)


@app.route("/clientes/novo", methods=["GET", "POST"])
def novo_cliente():
    erro = None
    dados = {}

    if request.method == "POST":
        campos = ("nome", "telefone", "email", "observacoes")
        dados = {campo: request.form.get(campo, "").strip() for campo in campos}

        if not dados["nome"]:
            erro = "O nome é obrigatório."
        elif not dados["telefone"]:
            erro = "O telefone é obrigatório."
        else:
            db = get_db()
            db.execute(
                "INSERT INTO clientes (nome, telefone, email, observacoes) "
                "VALUES (?, ?, ?, ?)",
                (
                    dados["nome"],
                    dados["telefone"],
                    dados["email"] or None,
                    dados["observacoes"] or None,
                ),
            )
            db.commit()
            return redirect(url_for("listar_clientes"))

    return render_template("clientes/form.html", erro=erro, dados=dados)


# ---------- Serviços ----------

@app.route("/servicos")
def listar_servicos():
    servicos = get_db().execute(
        "SELECT id, nome, descricao, preco_centavos, duracao_minutos "
        "FROM servicos WHERE ativo = 1 ORDER BY id"
    ).fetchall()
    return render_template("servicos/lista.html", servicos=servicos)


@app.route("/servicos/novo", methods=["GET", "POST"])
def novo_servico():
    erro = None
    dados = {}

    if request.method == "POST":
        campos = ("nome", "descricao", "preco", "duracao")
        dados = {campo: request.form.get(campo, "").strip() for campo in campos}

        preco_centavos = converter_preco(dados["preco"])
        duracao = int(dados["duracao"]) if dados["duracao"].isdigit() else 0

        if not dados["nome"]:
            erro = "O nome é obrigatório."
        elif preco_centavos is None:
            erro = "Preço inválido. Use o formato 45,90."
        elif duracao <= 0:
            erro = "A duração deve ser um número de minutos maior que zero."
        else:
            db = get_db()
            try:
                db.execute(
                    "INSERT INTO servicos (nome, descricao, preco_centavos, duracao_minutos) "
                    "VALUES (?, ?, ?, ?)",
                    (dados["nome"], dados["descricao"] or None, preco_centavos, duracao),
                )
                db.commit()
                return redirect(url_for("listar_servicos"))
            except sqlite3.IntegrityError:
                erro = "Já existe um serviço com esse nome."

    return render_template("servicos/form.html", erro=erro, dados=dados)


# ---------- Profissionais ----------

@app.route("/profissionais")
def listar_profissionais():
    profissionais = get_db().execute(
        "SELECT id, nome, especialidade, telefone "
        "FROM profissionais WHERE ativo = 1 ORDER BY id"
    ).fetchall()
    return render_template("profissionais/lista.html", profissionais=profissionais)


@app.route("/profissionais/novo", methods=["GET", "POST"])
def novo_profissional():
    erro = None
    dados = {}

    if request.method == "POST":
        campos = ("nome", "especialidade", "telefone")
        dados = {campo: request.form.get(campo, "").strip() for campo in campos}

        if not dados["nome"]:
            erro = "O nome é obrigatório."
        else:
            db = get_db()
            db.execute(
                "INSERT INTO profissionais (nome, especialidade, telefone) "
                "VALUES (?, ?, ?)",
                (
                    dados["nome"],
                    dados["especialidade"] or None,
                    dados["telefone"] or None,
                ),
            )
            db.commit()
            return redirect(url_for("listar_profissionais"))

    return render_template("profissionais/form.html", erro=erro, dados=dados)


# ---------- Agendamentos ----------

@app.route("/agendamentos")
def listar_agendamentos():
    agendamentos = get_db().execute(
        """
        SELECT a.id, a.data_hora_inicio, a.data_hora_fim, a.status, a.observacoes,
               c.nome AS cliente,
               p.nome AS profissional,
               GROUP_CONCAT(s.nome, ', ') AS servicos,
               SUM(ags.preco_cobrado_centavos) AS total_centavos
        FROM agendamentos a
        JOIN clientes c       ON c.id = a.cliente_id
        JOIN profissionais p  ON p.id = a.profissional_id
        LEFT JOIN agendamento_servicos ags ON ags.agendamento_id = a.id
        LEFT JOIN servicos s  ON s.id = ags.servico_id
        GROUP BY a.id
        ORDER BY a.data_hora_inicio
        """
    ).fetchall()
    return render_template("agendamentos/lista.html", agendamentos=agendamentos)


@app.route("/agendamentos/novo", methods=["GET", "POST"])
def novo_agendamento():
    db = get_db()
    clientes = db.execute("SELECT id, nome FROM clientes ORDER BY nome").fetchall()
    profissionais = db.execute(
        "SELECT id, nome, especialidade FROM profissionais WHERE ativo = 1 ORDER BY nome"
    ).fetchall()
    servicos = db.execute(
        "SELECT id, nome, preco_centavos, duracao_minutos "
        "FROM servicos WHERE ativo = 1 ORDER BY nome"
    ).fetchall()

    erro = None
    dados = {"servicos": []}

    if request.method == "POST":
        dados = {
            "cliente_id": request.form.get("cliente_id", ""),
            "profissional_id": request.form.get("profissional_id", ""),
            "data": request.form.get("data", ""),
            "hora": request.form.get("hora", ""),
            "observacoes": request.form.get("observacoes", "").strip(),
            "servicos": request.form.getlist("servicos"),
        }

        # 1) Validações básicas
        try:
            inicio = datetime.strptime(f"{dados['data']} {dados['hora']}", "%Y-%m-%d %H:%M")
        except ValueError:
            inicio = None

        escolhidos = [s for s in servicos if str(s["id"]) in dados["servicos"]]

        if not dados["cliente_id"]:
            erro = "Escolha o cliente."
        elif not dados["profissional_id"]:
            erro = "Escolha o profissional."
        elif not escolhidos:
            erro = "Escolha pelo menos um serviço."
        elif inicio is None:
            erro = "Informe a data e o horário."
        elif inicio < datetime.now():
            erro = "Não dá para agendar no passado."
        else:
            # 2) Calcula o horário de término somando a duração dos serviços
            duracao_total = sum(s["duracao_minutos"] for s in escolhidos)
            fim = inicio + timedelta(minutes=duracao_total)
            inicio_txt = inicio.strftime(FORMATO_BANCO)
            fim_txt = fim.strftime(FORMATO_BANCO)

            # 3) Regra de conflito: mesmo profissional, horários que se sobrepõem
            conflito = db.execute(
                """
                SELECT data_hora_inicio, data_hora_fim FROM agendamentos
                WHERE profissional_id = ?
                  AND status = 'agendado'
                  AND data_hora_inicio < ?
                  AND data_hora_fim > ?
                LIMIT 1
                """,
                (dados["profissional_id"], fim_txt, inicio_txt),
            ).fetchone()

            if conflito:
                erro = (
                    "Esse profissional já tem um atendimento das "
                    f"{formatar_hora(conflito['data_hora_inicio'])} às "
                    f"{formatar_hora(conflito['data_hora_fim'])} nesse dia."
                )
            else:
                # 4) Salva o agendamento e os serviços dele
                cursor = db.execute(
                    "INSERT INTO agendamentos "
                    "(cliente_id, profissional_id, data_hora_inicio, data_hora_fim, observacoes) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (
                        dados["cliente_id"],
                        dados["profissional_id"],
                        inicio_txt,
                        fim_txt,
                        dados["observacoes"] or None,
                    ),
                )
                agendamento_id = cursor.lastrowid
                for s in escolhidos:
                    db.execute(
                        "INSERT INTO agendamento_servicos "
                        "(agendamento_id, servico_id, preco_cobrado_centavos) "
                        "VALUES (?, ?, ?)",
                        (agendamento_id, s["id"], s["preco_centavos"]),
                    )
                db.commit()
                return redirect(url_for("listar_agendamentos"))

    return render_template(
        "agendamentos/form.html",
        erro=erro,
        dados=dados,
        clientes=clientes,
        profissionais=profissionais,
        servicos=servicos,
    )


@app.route("/agendamentos/<int:agendamento_id>/status", methods=["POST"])
def mudar_status(agendamento_id):
    novo_status = request.form.get("status")
    if novo_status in STATUS_VALIDOS:
        db = get_db()
        db.execute(
            "UPDATE agendamentos SET status = ? WHERE id = ?",
            (novo_status, agendamento_id),
        )
        db.commit()
    return redirect(url_for("listar_agendamentos"))


if __name__ == "__main__":
    app.run(debug=True)