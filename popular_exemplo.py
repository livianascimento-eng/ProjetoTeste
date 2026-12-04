"""Coloca serviços e profissionais de exemplo no banco, para testar e mostrar o sistema."""
import sqlite3

SERVICOS = [
    # nome, área, descrição, preço em centavos, duração em minutos
    ("Corte feminino", "Cabelo", "Lavagem inclusa", 8000, 60),
    ("Escova", "Cabelo", None, 6000, 45),
    ("Hidratação", "Cabelo", None, 9000, 60),
    ("Manicure", "Unhas", None, 3500, 45),
    ("Pedicure", "Unhas", None, 4000, 45),
    ("Alongamento em gel", "Unhas", None, 15000, 120),
    ("Depilação de pernas", "Depilação", "Cera quente", 7000, 45),
    ("Design de sobrancelha", "Sobrancelha", None, 4500, 30),
]

PROFISSIONAIS = [
    # nome, área
    ("Carla", "Cabelo"),
    ("Fernanda", "Cabelo"),
    ("Larissa", "Unhas"),
    ("Bia", "Unhas"),
    ("Joana", "Depilação"),
    ("Paula", "Sobrancelha"),
]

conexao = sqlite3.connect("salao.db")
conexao.executemany(
    "INSERT OR IGNORE INTO servicos (nome, area, descricao, preco_centavos, duracao_minutos) "
    "VALUES (?, ?, ?, ?, ?)",
    SERVICOS,
)
conexao.executemany("INSERT INTO profissionais (nome, area) VALUES (?, ?)", PROFISSIONAIS)
conexao.commit()
conexao.close()
print(f"Pronto! {len(SERVICOS)} serviços e {len(PROFISSIONAIS)} profissionais de exemplo cadastrados.")
