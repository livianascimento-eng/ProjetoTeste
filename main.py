import sqlite3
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
    return redirect(url_for("listar_clientes"))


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


if __name__ == "__main__":
    app.run(debug=True)