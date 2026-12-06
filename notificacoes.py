"""Mensagens para a cliente: e-mail de confirmação do agendamento."""
from datetime import datetime
from html import escape

from flask import url_for

from config import NOME_SALAO
from emails import enviar_email
from formatos import FORMATO_BANCO, dia_por_extenso, reais


def enviar_confirmacao(db, visita_id):
    """Manda o e-mail de confirmação da visita, se a cliente tiver e-mail cadastrado."""
    servicos = db.execute(
        """
        SELECT a.data_hora_inicio, c.nome AS cliente, c.email, p.nome AS profissional,
               s.nome AS servico, ags.preco_cobrado_centavos AS preco
        FROM agendamentos a
        JOIN clientes c ON c.id = a.cliente_id
        JOIN profissionais p ON p.id = a.profissional_id
        JOIN agendamento_servicos ags ON ags.agendamento_id = a.id
        JOIN servicos s ON s.id = ags.servico_id
        WHERE a.visita_id = ? AND a.status = 'agendado'
        ORDER BY a.data_hora_inicio
        """,
        (visita_id,),
    ).fetchall()
    if not servicos or not servicos[0]["email"]:
        return False  # cliente da recepção, sem e-mail: a recepção confirma pelo WhatsApp

    primeiro_nome = servicos[0]["cliente"].split()[0]
    dia = dia_por_extenso(datetime.strptime(servicos[0]["data_hora_inicio"], FORMATO_BANCO).date())
    total = reais(sum(s["preco"] for s in servicos))
    link = url_for("conta.meus_agendamentos", _external=True)
    linhas = [
        (s["data_hora_inicio"][11:16], s["servico"], s["profissional"], reais(s["preco"]))
        for s in servicos
    ]

    texto = (
        f"Olá, {primeiro_nome}!\n\nSeu horário no {NOME_SALAO} está confirmado.\n\n{dia}\n"
        + "\n".join(f"{h} · {serv} com {prof} ({preco})" for h, serv, prof, preco in linhas)
        + f"\n\nTotal: {total} (pagamento no salão)\n\nPara ver ou cancelar: {link}\n"
    )

    itens = "".join(
        f"<tr><td style='padding:6px 12px 6px 0;color:#9e5f63;font-weight:bold'>{h}</td>"
        f"<td style='padding:6px 0'><b>{escape(serv)}</b> com {escape(prof)}</td>"
        f"<td style='padding:6px 0 6px 12px;color:#7a6568;text-align:right'>{preco}</td></tr>"
        for h, serv, prof, preco in linhas
    )
    html = f"""
    <div style="font-family:Arial,sans-serif;max-width:480px;margin:auto;color:#3a2a2d">
      <h2 style="color:#7d464a;font-family:Georgia,serif">{escape(NOME_SALAO)}</h2>
      <p>Olá, {escape(primeiro_nome)}! Seu horário está <b>confirmado</b> ✓</p>
      <p style="font-weight:bold">{dia}</p>
      <table style="border-collapse:collapse;width:100%">{itens}</table>
      <p style="background:#f7e8e5;padding:10px 12px;border-radius:8px">
        Total: <b>{total}</b> · pagamento no salão</p>
      <p><a href="{link}" style="color:#9e5f63;font-weight:bold">Ver ou cancelar meus agendamentos</a></p>
    </div>"""

    return enviar_email(servicos[0]["email"], f"Horário confirmado · {dia}", texto, html)
