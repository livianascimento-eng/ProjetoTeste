from flask import Flask, redirect, render_template, request, url_for

from db import close_db, get_db

app = Flask(__name__)
app.teardown_appcontext(close_db)


@app.route("/")
def inicio():
    return redirect(url_for("listar_clientes"))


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


if __name__ == "__main__":
    app.run(debug=True)