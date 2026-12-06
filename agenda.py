"""Regras da agenda: horários livres, encaixe de vários serviços e escolha de profissional.

Uma profissional está OCUPADA num horário se ali houver:
- um agendamento (agendado ou concluído),
- um bloqueio dela ou de "todas" (folga, médico, férias, feriado...),
- a pausa de almoço do salão.

Vários serviços na mesma visita:
- serviços da MESMA ÁREA (ex.: corte + escova) ficam com a MESMA profissional,
  um logo depois do outro. Isso forma um "bloco".
- os blocos de áreas diferentes vêm em sequência, na ordem em que a cliente escolheu.
- o ideal é tudo seguido; se não der, pode haver espera entre os blocos
  (até ESPERA_MAXIMA_MINUTOS).
"""
from datetime import date, datetime, timedelta

from config import (
    ALMOCO, DIAS_A_FRENTE, DIAS_COM_ALMOCO, ESPERA_MAXIMA_MINUTOS, HORARIOS, INTERVALO_MINUTOS,
)
from formatos import FORMATO_BANCO

# Status que ocupam o horário. Cancelado e faltou liberam a vaga.
STATUS_OCUPADO = ("agendado", "concluido")

PASSO_ESPERA = 15  # a espera entre serviços anda de 15 em 15 minutos


# ---------- Horário do salão ----------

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


# ---------- O que ocupa cada profissional ----------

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


# ---------- Encaixe dos serviços ----------

def montar_blocos(servicos):
    """Junta os serviços da mesma área num bloco (mesma profissional, um seguido do outro).
    Os blocos ficam na ordem em que cada área apareceu na escolha da cliente."""
    blocos = []
    for servico in servicos:
        bloco = next((b for b in blocos if b["area"] == servico["area"]), None)
        if bloco is None:
            bloco = {"area": servico["area"], "servicos": []}
            blocos.append(bloco)
        bloco["servicos"].append(servico)
    for bloco in blocos:
        bloco["duracao"] = sum(s["duracao_minutos"] for s in bloco["servicos"])
    return blocos


def _preparar_dia(db, blocos, dia, preferencias):
    """Carrega de uma vez só o que o encaixe precisa saber sobre o dia."""
    horario = horario_do_dia(dia)
    if horario is None:
        return None

    candidatas = {}
    for bloco in blocos:
        sql = "SELECT id, nome FROM profissionais WHERE ativo = 1 AND area = ?"
        parametros = [bloco["area"]]
        preferida = (preferencias or {}).get(bloco["area"])
        if preferida:
            sql += " AND id = ?"
            parametros.append(preferida)
        candidatas[bloco["area"]] = db.execute(sql + " ORDER BY nome", parametros).fetchall()

    ids = [p["id"] for lista in candidatas.values() for p in lista]
    return {
        "blocos": blocos,
        "abertura": horario[0],
        "fechamento": horario[1],
        "candidatas": candidatas,
        "ocupacoes": ocupacoes_do_dia(db, ids, dia),
        "contagem": contar_atendimentos(db, ids, dia),
    }


def _tentar_plano(dia_info, inicio, espera_maxima):
    """Tenta encaixar todos os blocos começando em `inicio`.
    Entre um bloco e outro aceita esperar até `espera_maxima` minutos (0 = tudo seguido).
    Devolve o plano ou None."""
    momento = inicio
    passos = []
    esperas = []

    for indice, bloco in enumerate(dia_info["blocos"]):
        duracao = timedelta(minutes=bloco["duracao"])
        limite = 0 if indice == 0 else espera_maxima  # o 1º bloco começa exatamente na hora escolhida
        encaixe = None

        for espera in range(0, limite + 1, PASSO_ESPERA):
            comeco = momento + timedelta(minutes=espera)
            if comeco + duracao > dia_info["fechamento"]:
                break
            livres = [
                p for p in dia_info["candidatas"][bloco["area"]]
                if esta_livre(dia_info["ocupacoes"][p["id"]], comeco, comeco + duracao)
            ]
            if livres:
                # Entre as livres, quem tem menos atendimentos no dia
                escolhida = min(livres, key=lambda p: (dia_info["contagem"][p["id"]], p["nome"]))
                encaixe = (comeco, escolhida, espera)
                break

        if encaixe is None:
            return None

        comeco, profissional, espera = encaixe
        if espera:
            esperas.append({"antes_de": bloco["servicos"][0]["nome"], "minutos": espera})
        passos.append({"bloco": bloco, "profissional": profissional,
                       "inicio": comeco, "fim": comeco + duracao})
        momento = comeco + duracao

    return {
        "hora": inicio.strftime("%H:%M"),
        "passos": passos,
        "esperas": esperas,
        "espera_total": sum(e["minutos"] for e in esperas),
        "fim": momento,
    }


def opcoes_do_dia(db, servicos, dia, preferencias=None, agora=None):
    """Horários de início possíveis no dia.
    Devolve (seguidos, com_espera): planos com tudo seguido e planos com espera.
    Os com espera só aparecem para horários em que não dá para fazer tudo seguido."""
    agora = agora or datetime.now()
    blocos = montar_blocos(servicos)
    dia_info = _preparar_dia(db, blocos, dia, preferencias) if blocos else None
    if dia_info is None:
        return [], []

    seguidos, com_espera = [], []
    inicio = dia_info["abertura"]
    while inicio < dia_info["fechamento"]:
        if inicio > agora:
            plano = _tentar_plano(dia_info, inicio, 0)
            if plano:
                seguidos.append(plano)
            else:
                plano = _tentar_plano(dia_info, inicio, ESPERA_MAXIMA_MINUTOS)
                if plano:
                    com_espera.append(plano)
        inicio += timedelta(minutes=INTERVALO_MINUTOS)
    return seguidos, com_espera


def plano_para(db, servicos, dia, hora, preferencias=None, agora=None):
    """O plano para um horário de início específico (seguido se der, senão com espera)."""
    seguidos, com_espera = opcoes_do_dia(db, servicos, dia, preferencias, agora)
    return next((p for p in seguidos + com_espera if p["hora"] == hora), None)


def primeiro_dia_seguido(db, servicos, preferencias=None, depois_de=None):
    """Primeiro dia (depois de `depois_de`) em que dá para fazer tudo seguido."""
    for dia in dias_disponiveis():
        if depois_de and dia <= depois_de:
            continue
        seguidos, _ = opcoes_do_dia(db, servicos, dia, preferencias)
        if seguidos:
            return dia
    return None


# ---------- Gravação ----------

def cliente_por_telefone(db, nome, telefone):
    """Mesma cliente = mesmo telefone. Se ainda não existir, cadastra."""
    cliente = db.execute("SELECT id FROM clientes WHERE telefone = ?", (telefone,)).fetchone()
    if cliente:
        return cliente["id"]
    return db.execute(
        "INSERT INTO clientes (nome, telefone) VALUES (?, ?)", (nome, telefone)
    ).lastrowid


def criar_visita(db, cliente_id, plano, origem, observacoes=None):
    """Grava cada serviço do plano como um agendamento, todos ligados pela mesma visita.
    Devolve o visita_id (id do primeiro agendamento)."""
    visita_id = None
    for passo in plano["passos"]:
        momento = passo["inicio"]
        for servico in passo["bloco"]["servicos"]:
            fim = momento + timedelta(minutes=servico["duracao_minutos"])
            agendamento_id = db.execute(
                "INSERT INTO agendamentos (cliente_id, profissional_id, data_hora_inicio, "
                "data_hora_fim, observacoes, origem, visita_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    cliente_id,
                    passo["profissional"]["id"],
                    momento.strftime(FORMATO_BANCO),
                    fim.strftime(FORMATO_BANCO),
                    observacoes if visita_id is None else None,
                    origem,
                    visita_id,
                ),
            ).lastrowid
            if visita_id is None:
                visita_id = agendamento_id
                db.execute("UPDATE agendamentos SET visita_id = ? WHERE id = ?", (visita_id, visita_id))
            db.execute(
                "INSERT INTO agendamento_servicos "
                "(agendamento_id, servico_id, preco_cobrado_centavos) VALUES (?, ?, ?)",
                (agendamento_id, servico["id"], servico["preco_centavos"]),
            )
            momento = fim
    db.commit()
    return visita_id


def espera_ao_cancelar(db, agendamento_id):
    """Quantos minutos de espera a cliente passaria a ter se esse serviço fosse cancelado.
    Só acontece quando o serviço está no MEIO da visita (vai ser usado na etapa 5)."""
    agendamento = db.execute(
        "SELECT visita_id FROM agendamentos WHERE id = ?", (agendamento_id,)
    ).fetchone()
    if agendamento is None:
        return 0
    servicos = db.execute(
        "SELECT id, data_hora_inicio, data_hora_fim FROM agendamentos "
        "WHERE visita_id = ? AND status IN ('agendado', 'concluido') ORDER BY data_hora_inicio",
        (agendamento["visita_id"],),
    ).fetchall()
    ids = [s["id"] for s in servicos]
    if agendamento_id not in ids:
        return 0
    posicao = ids.index(agendamento_id)
    if posicao == 0 or posicao == len(ids) - 1:
        return 0  # primeiro ou último: não cria espera
    fim_anterior = datetime.strptime(servicos[posicao - 1]["data_hora_fim"], FORMATO_BANCO)
    inicio_seguinte = datetime.strptime(servicos[posicao + 1]["data_hora_inicio"], FORMATO_BANCO)
    return int((inicio_seguinte - fim_anterior).total_seconds() // 60)
