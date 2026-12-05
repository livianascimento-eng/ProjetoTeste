"""Sistema interno do salão. Tudo aqui exige senha."""
import sqlite3
from datetime import date, datetime, timedelta

from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from agenda import (
    almoco_do_dia, bloqueios_do_dia, escolher_profissional, horario_do_dia, horarios_livres,
)
from config import ALMOCO, AREAS, DIAS_COM_ALMOCO, INTERVALO_MINUTOS, SENHA_SALAO_HASH
from db import get_db
from extensoes import limiter
from formatos import (
    FORMATO_BANCO, converter_preco, ler_data, so_numeros, telefone, texto_funcionamento,
)

bp = Blueprint("salao", __name__, url_prefix="/salao")

# O que a recepção pode marcar pela agenda (concluir é automático)
STATUS_MANUAIS = ("cancelado", "faltou")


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
    SELECT a.id, a.profissional_id, a.data_hora_inicio, a.data_hora_fim, a.status,
           a.criado_em, a.origem, a.observacoes,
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


ALTURA_LINHA_MIN = 15  # cada linha da grade representa 15 minutos


def concluir_passados(db):
    """Conclusão automática: o que já passou do horário e continua 'agendado'
    vira 'concluido'. A recepção só precisa marcar as exceções (falta, cancelamento)."""
    agora = datetime.now().strftime(FORMATO_BANCO)
    db.execute(
        "UPDATE agendamentos SET status = 'concluido' "
        "WHERE status = 'agendado' AND data_hora_fim <= ?",
        (agora,),
    )
    db.commit()


@bp.route("/")
def agenda():
    db = get_db()
    concluir_passados(db)

    dia = ler_data(request.args.get("data")) or date.today()
    area = request.args.get("area") if request.args.get("area") in AREAS else None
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

    ativos = [a for a in do_dia if a["status"] in ("agendado", "concluido")]
    resumo = {
        "total": len(ativos),
        "concluidos": sum(1 for a in ativos if a["status"] == "concluido"),
        "faturamento": sum(a["total_centavos"] or 0 for a in ativos),
    }

    # ----- Montagem da grade -----
    # Colunas: profissionais ativas + quem tem atendimento no dia (mesmo se desativada)
    ids_com_atendimento = {a["profissional_id"] for a in ativos}
    profissionais = [
        p for p in db.execute(
            "SELECT id, nome, area, ativo FROM profissionais ORDER BY area, nome"
        ).fetchall()
        if (p["ativo"] or p["id"] in ids_com_atendimento) and (area is None or p["area"] == area)
    ]
    coluna_de = {p["id"]: indice + 2 for indice, p in enumerate(profissionais)}  # coluna 1 = horários

    horario = horario_do_dia(dia)
    aberto = horario is not None
    # Dia fechado: monta a grade com o horário de segunda só para mostrar algo vazio
    abertura, fechamento = horario or horario_do_dia(dia - timedelta(days=dia.weekday()))
    total_linhas = int((fechamento - abertura).total_seconds() // 60 // ALTURA_LINHA_MIN)

    def linha(momento):
        """Em qual linha da grade um horário cai (linha 1 = cabeçalho)."""
        minutos = (momento - abertura).total_seconds() / 60
        return int(max(0, min(total_linhas, minutos // ALTURA_LINHA_MIN))) + 2

    def posicao(inicio, fim):
        return linha(inicio), max(linha(fim), linha(inicio) + 1)

    blocos = []
    for a in ativos:
        if a["profissional_id"] not in coluna_de:
            continue  # profissional escondida pelo filtro de área
        inicio = datetime.strptime(a["data_hora_inicio"], FORMATO_BANCO)
        fim = datetime.strptime(a["data_hora_fim"], FORMATO_BANCO)
        linha_inicio, linha_fim = posicao(inicio, fim)
        blocos.append({"a": a, "coluna": coluna_de[a["profissional_id"]],
                       "linha_inicio": linha_inicio, "linha_fim": linha_fim})

    # Bloqueios e almoço: blocos cinza. Sem profissional = ocupa todas as colunas.
    bloqueios_grade = []
    for b in bloqueios_do_dia(db, dia):
        if b["profissional_id"] is not None and b["profissional_id"] not in coluna_de:
            continue
        inicio = max(datetime.strptime(b["inicio"], FORMATO_BANCO), abertura)
        fim = min(datetime.strptime(b["fim"], FORMATO_BANCO), fechamento)
        if fim <= inicio:
            continue  # bloqueio fora do horário do salão nesse dia
        linha_inicio, linha_fim = posicao(inicio, fim)
        coluna = f"{coluna_de[b['profissional_id']]}" if b["profissional_id"] else "2 / -1"
        bloqueios_grade.append({"b": b, "coluna": coluna,
                                "linha_inicio": linha_inicio, "linha_fim": linha_fim})

    almoco = almoco_do_dia(dia) if aberto else None
    linhas_almoco = posicao(*almoco) if almoco else None

    # Faixas de horário (de INTERVALO_MINUTOS em INTERVALO_MINUTOS) para o rótulo e o clique
    agora = datetime.now()
    linhas_por_faixa = INTERVALO_MINUTOS // ALTURA_LINHA_MIN
    faixas = []
    momento = abertura
    while momento < fechamento:
        faixas.append({
            "hora": momento.strftime("%H:%M"),
            "linha": linha(momento),
            "livre_para_agendar": aberto and momento > agora,
        })
        momento += timedelta(minutes=INTERVALO_MINUTOS)

    linha_agora = None
    if dia == date.today() and abertura <= agora <= fechamento:
        linha_agora = (agora - abertura).total_seconds() / 60 / ALTURA_LINHA_MIN  # posição exata

    return render_template(
        "salao/agenda.html",
        dia=dia,
        hoje=date.today(),
        dia_anterior=dia - timedelta(days=1),
        dia_seguinte=dia + timedelta(days=1),
        area=area,
        areas=AREAS,
        novos=novos,
        resumo=resumo,
        profissionais=profissionais,
        blocos=blocos,
        faixas=faixas,
        linhas_por_faixa=linhas_por_faixa,
        total_linhas=total_linhas,
        linha_agora=linha_agora,
        aberto=aberto,
        bloqueios_grade=bloqueios_grade,
        linhas_almoco=linhas_almoco,
        fora_da_grade=[a for a in do_dia if a["status"] in ("cancelado", "faltou")],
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

    # Veio de um clique na grade? Então a profissional já vem escolhida:
    # mostra só os serviços da área dela.
    profissional_clicada = db.execute(
        "SELECT id, area FROM profissionais WHERE id = ? AND ativo = 1",
        (form.get("profissional") or 0,),
    ).fetchone()
    if profissional_clicada:
        servicos = [s for s in servicos if s["area"] == profissional_clicada["area"]]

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
    hora_pedida = form.get("hora", "")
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
        hora_pedida=hora_pedida,
        profissional_clicada=profissional_clicada,
        nome=nome,
        telefone=telefone,
        observacoes=observacoes,
        erro=erro,
    )


@bp.route("/agenda/<int:agendamento_id>/status", methods=["POST"])
def mudar_status(agendamento_id):
    novo_status = request.form.get("status")
    if novo_status in STATUS_MANUAIS:
        db = get_db()
        # Cancelar só o que ainda vai acontecer; falta pode ser marcada antes ou depois
        permitido = ("agendado",) if novo_status == "cancelado" else ("agendado", "concluido")
        db.execute(
            f"UPDATE agendamentos SET status = ? WHERE id = ? AND status IN ({', '.join('?' for _ in permitido)})",
            (novo_status, agendamento_id, *permitido),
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


# ---------- Bloqueios (folga, médico, férias, feriado) ----------

@bp.route("/bloqueios", methods=["GET", "POST"])
def bloqueios():
    db = get_db()
    profissionais = db.execute(
        "SELECT id, nome, area FROM profissionais WHERE ativo = 1 ORDER BY nome"
    ).fetchall()
    erro = None
    dados = {"dia_inteiro": "1"}

    if request.method == "POST":
        campos = ("profissional", "data_inicio", "data_fim", "hora_inicio", "hora_fim", "motivo")
        dados = {campo: request.form.get(campo, "").strip() for campo in campos}
        dados["dia_inteiro"] = request.form.get("dia_inteiro", "")

        data_inicio = ler_data(dados["data_inicio"])
        data_fim = ler_data(dados["data_fim"]) or data_inicio
        profissional = next((p for p in profissionais if str(p["id"]) == dados["profissional"]), None)

        inicio = fim = None
        if data_inicio and dados["dia_inteiro"]:
            inicio = datetime.combine(data_inicio, datetime.min.time())
            fim = datetime.combine(data_fim, datetime.min.time()) + timedelta(days=1)
        elif data_inicio:
            try:
                inicio = datetime.combine(data_inicio, datetime.strptime(dados["hora_inicio"], "%H:%M").time())
                fim = datetime.combine(data_fim, datetime.strptime(dados["hora_fim"], "%H:%M").time())
            except ValueError:
                pass

        if dados["profissional"] not in ("", "todas") and profissional is None:
            erro = "Escolha a profissional."
        elif not data_inicio:
            erro = "Informe a data."
        elif inicio is None:
            erro = "Informe o horário de início e de fim."
        elif fim <= inicio:
            erro = "O fim precisa ser depois do início."
        elif data_inicio < date.today():
            erro = "Não dá para bloquear um dia que já passou."
        elif not dados["motivo"]:
            erro = "Escreva o motivo (ex.: Médico, Folga, Feriado)."
        else:
            db.execute(
                "INSERT INTO bloqueios (profissional_id, inicio, fim, motivo) VALUES (?, ?, ?, ?)",
                (profissional["id"] if profissional else None,
                 inicio.strftime(FORMATO_BANCO), fim.strftime(FORMATO_BANCO), dados["motivo"]),
            )
            db.commit()

            # Avisa (sem cancelar) se já existem clientes marcadas nesse período
            filtro = "AND a.profissional_id = ?" if profissional else ""
            parametros = [fim.strftime(FORMATO_BANCO), inicio.strftime(FORMATO_BANCO)]
            if profissional:
                parametros.append(profissional["id"])
            conflitos = db.execute(
                f"""
                SELECT a.data_hora_inicio, c.nome AS cliente, c.telefone, p.nome AS profissional
                FROM agendamentos a
                JOIN clientes c ON c.id = a.cliente_id
                JOIN profissionais p ON p.id = a.profissional_id
                WHERE a.status = 'agendado' AND a.data_hora_inicio < ? AND a.data_hora_fim > ? {filtro}
                ORDER BY a.data_hora_inicio
                """,
                parametros,
            ).fetchall()
            for c in conflitos:
                momento = datetime.strptime(c["data_hora_inicio"], FORMATO_BANCO)
                flash(
                    f"{c['cliente']} ({telefone(c['telefone'])}) tem horário "
                    f"{momento.strftime('%d/%m às %H:%M')} com {c['profissional']}."
                )
            return redirect(url_for("salao.bloqueios"))

    futuros = db.execute(
        """
        SELECT b.id, b.inicio, b.fim, b.motivo, p.nome AS profissional
        FROM bloqueios b
        LEFT JOIN profissionais p ON p.id = b.profissional_id
        WHERE b.fim > ?
        ORDER BY b.inicio
        """,
        (datetime.now().strftime(FORMATO_BANCO),),
    ).fetchall()

    return render_template(
        "salao/bloqueios.html",
        profissionais=profissionais,
        futuros=futuros,
        erro=erro,
        dados=dados,
        hoje=date.today(),
        funcionamento=texto_funcionamento(),
        almoco=ALMOCO if DIAS_COM_ALMOCO else None,
    )


@bp.route("/bloqueios/<int:bloqueio_id>/remover", methods=["POST"])
def remover_bloqueio(bloqueio_id):
    db = get_db()
    db.execute("DELETE FROM bloqueios WHERE id = ?", (bloqueio_id,))
    db.commit()
    return redirect(request.referrer or url_for("salao.bloqueios"))
