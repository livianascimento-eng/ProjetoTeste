"""Site de agendamento da cliente (precisa estar logada), em 3 passos:
1. Serviços  ->  2. Dia e horário  ->  3. Confirmar

O que a cliente escolhe vai sendo guardado na "session" (um cookie seguro do
navegador), para lembrar as escolhas de uma página para a outra.
"""
from flask import Blueprint, redirect, render_template, request, session, url_for

from agenda import (
    criar_visita, dias_disponiveis, montar_blocos, opcoes_do_dia,
    plano_para, primeiro_dia_seguido,
)
from config import AREAS
from conta import cliente_logada
from db import get_db
from formatos import ler_data
from notificacoes import enviar_confirmacao

bp = Blueprint("cliente", __name__)


@bp.before_request
def exigir_conta():
    """Para agendar, a cliente precisa estar logada."""
    if not cliente_logada():
        return redirect(url_for("conta.entrar"))


# ---------- Funções auxiliares ----------

def rascunho():
    """O que a cliente já escolheu até agora."""
    return session.get("agendamento", {})


def guardar(**campos):
    dados = rascunho()
    dados.update(campos)
    session["agendamento"] = dados


def servicos_escolhidos():
    """Os serviços escolhidos, na ordem em que a cliente clicou."""
    ids = rascunho().get("servico_ids", [])
    if not ids:
        return []
    marcadores = ", ".join("?" for _ in ids)
    linhas = get_db().execute(
        f"SELECT id, nome, area, preco_centavos, duracao_minutos FROM servicos "
        f"WHERE ativo = 1 AND id IN ({marcadores})",
        ids,
    ).fetchall()
    por_id = {s["id"]: s for s in linhas}
    return [por_id[i] for i in ids if i in por_id]


def resumo(servicos):
    return {
        "quantidade": len(servicos),
        "duracao": sum(s["duracao_minutos"] for s in servicos),
        "preco": sum(s["preco_centavos"] for s in servicos),
    }


def preferencias():
    """{área: id da profissional preferida}. Área sem preferência não aparece."""
    return {area: int(pid) for area, pid in rascunho().get("preferencias", {}).items() if pid}


# ---------- Página inicial ----------

@bp.route("/")
def inicio():
    return redirect(url_for("cliente.servico"))


# ---------- Passo 1: serviços (pode escolher vários) ----------

@bp.route("/servico")
def servico():
    todos = get_db().execute(
        "SELECT id, nome, area, descricao, preco_centavos, duracao_minutos "
        "FROM servicos WHERE ativo = 1 ORDER BY nome"
    ).fetchall()
    areas = [a for a in AREAS if any(s["area"] == a for s in todos)]

    escolhidos = servicos_escolhidos()
    area = request.args.get("area")
    if area not in areas:
        area = escolhidos[-1]["area"] if escolhidos else (areas[0] if areas else None)

    return render_template(
        "cliente/servico.html",
        areas=areas,
        area=area,
        servicos=[s for s in todos if s["area"] == area],
        escolhidos=escolhidos,
        ids_escolhidos=[s["id"] for s in escolhidos],
        resumo=resumo(escolhidos),
        primeiro_nome=cliente_logada()["nome"].split()[0],
        passo=1,
    )


@bp.route("/servico/<int:servico_id>")
def alternar_servico(servico_id):
    """Clicou num serviço: se não estava escolhido, entra no fim da lista; se estava, sai."""
    ids = rascunho().get("servico_ids", [])
    if servico_id in ids:
        ids.remove(servico_id)
    else:
        ids.append(servico_id)
    guardar(servico_ids=ids, hora=None)
    return redirect(url_for("cliente.servico", area=request.args.get("area")))


# ---------- Passo 2: dia, profissional e horário ----------

@bp.route("/horario")
def horario():
    servicos = servicos_escolhidos()
    if not servicos:
        return redirect(url_for("cliente.servico"))

    db = get_db()
    dias = dias_disponiveis()
    dia = ler_data(request.args.get("data")) or ler_data(rascunho().get("data"))
    if dia not in dias:
        dia = dias[0] if dias else None
    guardar(data=dia.isoformat() if dia else None)

    # Preferência de profissional, por área
    blocos = montar_blocos(servicos)
    prefs = rascunho().get("preferencias", {})
    if "area" in request.args:
        prefs[request.args["area"]] = request.args.get("profissional") or None
        guardar(preferencias=prefs)

    escolhas = []
    for bloco in blocos:
        profissionais = db.execute(
            "SELECT id, nome FROM profissionais WHERE ativo = 1 AND area = ? ORDER BY nome",
            (bloco["area"],),
        ).fetchall()
        escolhas.append({
            "area": bloco["area"],
            "profissionais": profissionais,
            "preferida": str(prefs.get(bloco["area"]) or ""),
        })

    seguidos, com_espera = opcoes_do_dia(db, servicos, dia, preferencias()) if dia else ([], [])
    sugestao = None
    if dia and not seguidos:
        sugestao = primeiro_dia_seguido(db, servicos, preferencias(), depois_de=dia)

    return render_template(
        "cliente/horario.html",
        servicos=servicos,
        resumo=resumo(servicos),
        dias=dias,
        dia=dia,
        escolhas=escolhas,
        sem_profissional=[e["area"] for e in escolhas if not e["profissionais"]],
        seguidos=seguidos,
        com_espera=com_espera,
        sugestao=sugestao,
        passo=2,
    )


# ---------- Passo 3: confirmar ----------

@bp.route("/confirmar", methods=["GET", "POST"])
def confirmar():
    servicos = servicos_escolhidos()
    if not servicos:
        return redirect(url_for("cliente.servico"))

    db = get_db()
    cliente = cliente_logada()

    # Vindo da tela de horários, o dia e a hora chegam pela URL
    if request.method == "GET" and request.args.get("hora"):
        guardar(data=request.args.get("data"), hora=request.args.get("hora"))

    dados = rascunho()
    dia = ler_data(dados.get("data"))
    plano = plano_para(db, servicos, dia, dados.get("hora"), preferencias()) if dia else None

    # Confere se o horário continua possível (outra cliente pode ter pegado)
    if plano is None:
        return render_template("cliente/horario_ocupado.html", passo=2)

    if request.method == "GET":
        # Lembra quanta espera a cliente viu, para não confirmar algo pior do que ela aceitou
        guardar(espera_vista=plano["espera_total"])
        return render_template(
            "cliente/confirmar.html", plano=plano, dia=dia, resumo=resumo(servicos),
            nome=cliente["nome"], passo=3,
        )

    if plano["espera_total"] > dados.get("espera_vista", 0):
        return render_template("cliente/horario_ocupado.html", passo=2)

    visita_id = criar_visita(db, cliente["id"], plano, origem="site")
    enviar_confirmacao(db, visita_id)  # se o e-mail falhar, o agendamento continua salvo

    session["agendamento"] = {}  # limpa as escolhas para o próximo agendamento
    session["ultima_visita"] = visita_id
    return redirect(url_for("cliente.pronto"))


@bp.route("/pronto")
def pronto():
    visita_id = session.get("ultima_visita")
    servicos = get_db().execute(
        """
        SELECT a.data_hora_inicio, a.data_hora_fim, c.nome AS cliente, p.nome AS profissional,
               s.nome AS servico, ags.preco_cobrado_centavos AS preco
        FROM agendamentos a
        JOIN clientes c ON c.id = a.cliente_id
        JOIN profissionais p ON p.id = a.profissional_id
        JOIN agendamento_servicos ags ON ags.agendamento_id = a.id
        JOIN servicos s ON s.id = ags.servico_id
        WHERE a.visita_id = ? AND a.cliente_id = ?
        ORDER BY a.data_hora_inicio
        """,
        (visita_id, cliente_logada()["id"]),
    ).fetchall()
    if not servicos:
        return redirect(url_for("cliente.inicio"))
    return render_template("cliente/pronto.html", servicos=servicos)
