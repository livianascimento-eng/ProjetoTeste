"""Regras da agenda: horários livres e escolha automática de profissional."""
from datetime import date, datetime, timedelta

from config import ABERTURA, DIAS_A_FRENTE, DIAS_FUNCIONAMENTO, FECHAMENTO, INTERVALO_MINUTOS
from formatos import FORMATO_BANCO

# Status que ocupam o horário. Cancelado e faltou liberam a vaga.
STATUS_OCUPADO = ("agendado", "concluido")


def dias_disponiveis(hoje=None):
    """Próximos dias em que o salão abre."""
    hoje = hoje or date.today()
    dias = (hoje + timedelta(days=n) for n in range(DIAS_A_FRENTE))
    return [d for d in dias if d.weekday() in DIAS_FUNCIONAMENTO]


def profissionais_da_area(db, area, profissional_id=None):
    """Profissionais ativas de uma área (ou só a escolhida pela cliente)."""
    sql = "SELECT id, nome FROM profissionais WHERE ativo = 1 AND area = ?"
    parametros = [area]
    if profissional_id:
        sql += " AND id = ?"
        parametros.append(profissional_id)
    return db.execute(sql + " ORDER BY nome", parametros).fetchall()


def ocupacoes_do_dia(db, ids_profissionais, dia):
    """Devolve {id_profissional: [(inicio, fim), ...]} com os horários ocupados no dia."""
    ocupacoes = {pid: [] for pid in ids_profissionais}
    if not ids_profissionais:
        return ocupacoes

    inicio_dia = datetime.combine(dia, datetime.min.time())
    fim_dia = inicio_dia + timedelta(days=1)
    marcadores = ", ".join("?" for _ in ids_profissionais)  # vira "?, ?, ?"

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
    return ocupacoes


def esta_livre(horarios_ocupados, inicio, fim):
    """Regra de conflito: livre se não se sobrepõe a nenhum horário ocupado."""
    return all(not (ocup_ini < fim and ocup_fim > inicio) for ocup_ini, ocup_fim in horarios_ocupados)


def horarios_livres(db, servico, dia, profissional_id=None, agora=None):
    """Lista os horários do dia em que pelo menos uma profissional da área está livre."""
    agora = agora or datetime.now()
    if dia.weekday() not in DIAS_FUNCIONAMENTO:
        return []

    profissionais = profissionais_da_area(db, servico["area"], profissional_id)
    ocupacoes = ocupacoes_do_dia(db, [p["id"] for p in profissionais], dia)
    duracao = timedelta(minutes=servico["duracao_minutos"])

    horarios = []
    inicio = datetime.combine(dia, ABERTURA)
    limite = datetime.combine(dia, FECHAMENTO)
    while inicio + duracao <= limite:
        if inicio > agora:
            livres = [p for p in profissionais if esta_livre(ocupacoes[p["id"]], inicio, inicio + duracao)]
            if livres:
                horarios.append(inicio.strftime("%H:%M"))
        inicio += timedelta(minutes=INTERVALO_MINUTOS)
    return horarios


def escolher_profissional(db, servico, inicio, profissional_id=None):
    """Escolhe quem vai atender. Se a cliente tem preferência, usa ela (se estiver livre).
    Sem preferência: entre as livres, fica com quem tem menos atendimentos no dia.
    Devolve None se ninguém estiver livre."""
    fim = inicio + timedelta(minutes=servico["duracao_minutos"])
    profissionais = profissionais_da_area(db, servico["area"], profissional_id)
    ocupacoes = ocupacoes_do_dia(db, [p["id"] for p in profissionais], inicio.date())

    livres = [p for p in profissionais if esta_livre(ocupacoes[p["id"]], inicio, fim)]
    if not livres:
        return None
    return min(livres, key=lambda p: (len(ocupacoes[p["id"]]), p["nome"]))
