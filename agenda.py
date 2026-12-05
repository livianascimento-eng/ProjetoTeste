"""Regras da agenda: horários livres e escolha automática de profissional.

Uma profissional está OCUPADA num horário se ali houver:
- um agendamento (agendado ou concluído),
- um bloqueio dela ou de "todas" (folga, médico, férias, feriado...),
- a pausa de almoço do salão.
"""
from datetime import date, datetime, timedelta

from config import ALMOCO, DIAS_A_FRENTE, DIAS_COM_ALMOCO, HORARIOS, INTERVALO_MINUTOS
from formatos import FORMATO_BANCO

# Status que ocupam o horário. Cancelado e faltou liberam a vaga.
STATUS_OCUPADO = ("agendado", "concluido")


def horario_do_dia(dia):
    """(abertura, fechamento) do salão nesse dia, ou None se estiver fechado."""
    horario = HORARIOS.get(dia.weekday())
    if horario is None:
        return None
    return datetime.combine(dia, horario[0]), datetime.combine(dia, horario[1])


def almoco_do_dia(dia):
    """(início, fim) do almoço nesse dia, ou None."""
    if dia.weekday() not in DIAS_COM_ALMOCO:
        return None
    return datetime.combine(dia, ALMOCO[0]), datetime.combine(dia, ALMOCO[1])


def dias_disponiveis(hoje=None):
    """Próximos dias em que o salão abre."""
    hoje = hoje or date.today()
    dias = (hoje + timedelta(days=n) for n in range(DIAS_A_FRENTE))
    return [d for d in dias if horario_do_dia(d)]


def profissionais_da_area(db, area, profissional_id=None):
    """Profissionais ativas de uma área (ou só a escolhida)."""
    sql = "SELECT id, nome FROM profissionais WHERE ativo = 1 AND area = ?"
    parametros = [area]
    if profissional_id:
        sql += " AND id = ?"
        parametros.append(profissional_id)
    return db.execute(sql + " ORDER BY nome", parametros).fetchall()


def bloqueios_do_dia(db, dia):
    """Bloqueios que encostam nesse dia (de qualquer profissional ou de todas)."""
    inicio_dia = datetime.combine(dia, datetime.min.time())
    fim_dia = inicio_dia + timedelta(days=1)
    return db.execute(
        """
        SELECT b.id, b.profissional_id, b.inicio, b.fim, b.motivo, p.nome AS profissional
        FROM bloqueios b
        LEFT JOIN profissionais p ON p.id = b.profissional_id
        WHERE b.inicio < ? AND b.fim > ?
        ORDER BY b.inicio
        """,
        (fim_dia.strftime(FORMATO_BANCO), inicio_dia.strftime(FORMATO_BANCO)),
    ).fetchall()


def ocupacoes_do_dia(db, ids_profissionais, dia):
    """Devolve {id_profissional: [(inicio, fim), ...]} com tudo o que ocupa o dia de cada uma."""
    ocupacoes = {pid: [] for pid in ids_profissionais}
    if not ids_profissionais:
        return ocupacoes

    inicio_dia = datetime.combine(dia, datetime.min.time())
    fim_dia = inicio_dia + timedelta(days=1)
    marcadores = ", ".join("?" for _ in ids_profissionais)  # vira "?, ?, ?"

    # 1) Agendamentos
    linhas = db.execute(
        f"""
        SELECT profissional_id, data_hora_inicio, data_hora_fim FROM agendamentos
        WHERE profissional_id IN ({marcadores})
          AND status IN ('agendado', 'concluido')
          AND data_hora_inicio < ?
          AND data_hora_fim > ?
        """,
        [*ids_profissionais, fim_dia.strftime(FORMATO_BANCO), inicio_dia.strftime(FORMATO_BANCO)],
    ).fetchall()
    for linha in linhas:
        ocupacoes[linha["profissional_id"]].append((
            datetime.strptime(linha["data_hora_inicio"], FORMATO_BANCO),
            datetime.strptime(linha["data_hora_fim"], FORMATO_BANCO),
        ))

    # 2) Bloqueios (profissional_id vazio = vale para todas)
    for bloqueio in bloqueios_do_dia(db, dia):
        periodo = (
            datetime.strptime(bloqueio["inicio"], FORMATO_BANCO),
            datetime.strptime(bloqueio["fim"], FORMATO_BANCO),
        )
        afetadas = ids_profissionais if bloqueio["profissional_id"] is None else [bloqueio["profissional_id"]]
        for pid in afetadas:
            if pid in ocupacoes:
                ocupacoes[pid].append(periodo)

    # 3) Almoço
    almoco = almoco_do_dia(dia)
    if almoco:
        for pid in ocupacoes:
            ocupacoes[pid].append(almoco)

    return ocupacoes


def esta_livre(horarios_ocupados, inicio, fim):
    """Regra de conflito: livre se não se sobrepõe a nenhum horário ocupado."""
    return all(not (ocup_ini < fim and ocup_fim > inicio) for ocup_ini, ocup_fim in horarios_ocupados)


def horarios_livres(db, servico, dia, profissional_id=None, agora=None):
    """Lista os horários do dia em que pelo menos uma profissional da área está livre."""
    agora = agora or datetime.now()
    horario = horario_do_dia(dia)
    if horario is None:
        return []
    abertura, fechamento = horario

    profissionais = profissionais_da_area(db, servico["area"], profissional_id)
    ocupacoes = ocupacoes_do_dia(db, [p["id"] for p in profissionais], dia)
    duracao = timedelta(minutes=servico["duracao_minutos"])

    horarios = []
    inicio = abertura
    while inicio + duracao <= fechamento:
        if inicio > agora:
            livres = [p for p in profissionais if esta_livre(ocupacoes[p["id"]], inicio, inicio + duracao)]
            if livres:
                horarios.append(inicio.strftime("%H:%M"))
        inicio += timedelta(minutes=INTERVALO_MINUTOS)
    return horarios


def contar_atendimentos(db, ids_profissionais, dia):
    """Quantos atendimentos cada profissional tem no dia (para dividir o trabalho)."""
    inicio_dia = datetime.combine(dia, datetime.min.time())
    fim_dia = inicio_dia + timedelta(days=1)
    contagem = {pid: 0 for pid in ids_profissionais}
    for linha in db.execute(
        "SELECT profissional_id, COUNT(*) AS total FROM agendamentos "
        "WHERE status IN ('agendado', 'concluido') AND data_hora_inicio >= ? AND data_hora_inicio < ? "
        "GROUP BY profissional_id",
        (inicio_dia.strftime(FORMATO_BANCO), fim_dia.strftime(FORMATO_BANCO)),
    ):
        if linha["profissional_id"] in contagem:
            contagem[linha["profissional_id"]] = linha["total"]
    return contagem


def escolher_profissional(db, servico, inicio, profissional_id=None):
    """Escolhe quem vai atender. Se houver preferência, usa ela (se estiver livre).
    Sem preferência: entre as livres, fica com quem tem menos atendimentos no dia.
    Devolve None se ninguém estiver livre."""
    fim = inicio + timedelta(minutes=servico["duracao_minutos"])
    profissionais = profissionais_da_area(db, servico["area"], profissional_id)
    ids = [p["id"] for p in profissionais]
    ocupacoes = ocupacoes_do_dia(db, ids, inicio.date())

    livres = [p for p in profissionais if esta_livre(ocupacoes[p["id"]], inicio, fim)]
    if not livres:
        return None
    contagem = contar_atendimentos(db, ids, inicio.date())
    return min(livres, key=lambda p: (contagem[p["id"]], p["nome"]))
