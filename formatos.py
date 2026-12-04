"""Funções que transformam dados para mostrar na tela (e o contrário)."""
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation

from config import ABERTURA, DIAS_FUNCIONAMENTO, FECHAMENTO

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
    """Monta algo como 'Seg a Sáb · 9h às 18h' a partir do config."""
    dias = sorted(DIAS_FUNCIONAMENTO)
    if dias == list(range(dias[0], dias[-1] + 1)):
        texto_dias = f"{DIAS_CURTOS[dias[0]].capitalize()} a {DIAS_CURTOS[dias[-1]].capitalize()}"
    else:
        texto_dias = ", ".join(DIAS_CURTOS[d].capitalize() for d in dias)

    def h(t):
        return f"{t.hour}h" if t.minute == 0 else f"{t.hour}h{t.minute:02d}"

    return f"{texto_dias} · {h(ABERTURA)} às {h(FECHAMENTO)}"
