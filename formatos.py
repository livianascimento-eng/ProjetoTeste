"""Funções que transformam dados para mostrar na tela (e o contrário)."""
import re
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation

from config import HORARIOS

FORMATO_BANCO = "%Y-%m-%d %H:%M:%S"
DIAS_CURTOS = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]
DIAS_LONGOS = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def reais(centavos):
    """4590 -> 'R$ 45,90'"""
    texto = f"{(centavos or 0) / 100:,.2f}"
    texto = texto.replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {texto}"


def para_datetime(valor):
    if isinstance(valor, str):
        return datetime.strptime(valor, FORMATO_BANCO)
    return valor


def data_hora(valor):
    """'2026-12-05 14:00:00' -> '05/12 · 14:00'"""
    return para_datetime(valor).strftime("%d/%m · %H:%M")


def hora(valor):
    """'2026-12-05 14:40:00' -> '14:40'"""
    return para_datetime(valor).strftime("%H:%M")


def duracao(minutos):
    """45 -> '45 min' ; 60 -> '1h' ; 105 -> '1h45'"""
    horas, resto = divmod(int(minutos), 60)
    if not horas:
        return f"{resto} min"
    return f"{horas}h{resto:02d}" if resto else f"{horas}h"


def periodo(inicio, fim):
    """Descreve um bloqueio de um jeito fácil de ler:
    dias inteiros  -> '09/12 (dia inteiro)'  ou  '15/01 a 30/01'
    mesmo dia      -> '07/12 · 15:00 às 17:00'
    outros casos   -> '07/12 15:00 até 08/12 10:00'"""
    inicio, fim = para_datetime(inicio), para_datetime(fim)
    if inicio.time() == fim.time() == datetime.min.time():
        ultimo_dia = (fim - timedelta(days=1)).date()
        if ultimo_dia == inicio.date():
            return f"{inicio:%d/%m} (dia inteiro)"
        return f"{inicio:%d/%m} a {ultimo_dia:%d/%m}"
    if inicio.date() == fim.date():
        return f"{inicio:%d/%m} · {inicio:%H:%M} às {fim:%H:%M}"
    return f"{inicio:%d/%m %H:%M} até {fim:%d/%m %H:%M}"


def minutos(quantidade):
    """Para somar minutos a um horário dentro dos templates: momento + 45 | minutos"""
    return timedelta(minutes=quantidade)


def data_texto(texto):
    """'2026-12-07' -> date(2026, 12, 7)"""
    return datetime.strptime(texto, "%Y-%m-%d").date()


def dia_curto(dia):
    """date(2026, 12, 5) -> 'sáb'"""
    return DIAS_CURTOS[dia.weekday()]


def dia_por_extenso(dia):
    """date(2026, 12, 5) -> 'sábado, 5 de dez'"""
    return f"{DIAS_LONGOS[dia.weekday()]}, {dia.day} de {MESES[dia.month - 1]}"


def telefone(numeros):
    """'92991234567' -> '(92) 99123-4567'"""
    numeros = numeros or ""
    if len(numeros) == 11:
        return f"({numeros[:2]}) {numeros[2:7]}-{numeros[7:]}"
    if len(numeros) == 10:
        return f"({numeros[:2]}) {numeros[2:6]}-{numeros[6:]}"
    return numeros


def so_numeros(texto):
    """'(92) 99123-4567' -> '92991234567'"""
    return re.sub(r"\D", "", texto or "")


def converter_preco(texto):
    """'45,90', '45.90' ou 'R$ 1.200,00' -> centavos. None se for inválido."""
    texto = (texto or "").replace("R$", "").strip()
    if "," in texto:
        texto = texto.replace(".", "").replace(",", ".")
    try:
        valor = Decimal(texto)
    except InvalidOperation:
        return None
    if not valor.is_finite() or valor < 0:
        return None
    return int(valor * 100)


def ler_data(texto):
    try:
        return datetime.strptime(texto, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def texto_funcionamento():
    """Monta algo como 'Seg a Sex 8h–18h · Sáb 8h–14h' a partir do config."""

    def h(t):
        return f"{t.hour}h" if t.minute == 0 else f"{t.hour}h{t.minute:02d}"

    # Junta dias seguidos que têm o mesmo horário: seg, ter, qua... -> "Seg a Sex"
    grupos = []
    for dia in range(7):
        horario = HORARIOS.get(dia)
        if horario is None:
            continue
        if grupos and grupos[-1]["horario"] == horario and grupos[-1]["ultimo"] == dia - 1:
            grupos[-1]["ultimo"] = dia
        else:
            grupos.append({"primeiro": dia, "ultimo": dia, "horario": horario})

    partes = []
    for g in grupos:
        nome = DIAS_CURTOS[g["primeiro"]].capitalize()
        if g["ultimo"] != g["primeiro"]:
            nome += f" a {DIAS_CURTOS[g['ultimo']].capitalize()}"
        abre, fecha = g["horario"]
        partes.append(f"{nome} {h(abre)}–{h(fecha)}")
    return " · ".join(partes)
