"""Extensões do Flask que mais de um arquivo usa.

Ficam aqui (e não no main.py) para o salao.py conseguir importar
sem criar uma importação circular.
"""
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

# Conta as tentativas pelo endereço (IP) de quem está acessando.
# "memory://" guarda a contagem na memória: serve para um servidor só.
limiter = Limiter(key_func=get_remote_address, storage_uri="memory://")