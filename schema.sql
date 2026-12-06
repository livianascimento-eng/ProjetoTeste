-- schema.sql — Banco de dados do sistema do salão (SQLite)
-- Datas sempre no formato 'AAAA-MM-DD HH:MM:SS' (ex.: '2026-12-04 14:30:00').
-- Preços sempre em centavos (ex.: R$ 45,90 = 4590).
-- Telefones guardados só com números (ex.: '92991234567').
--
-- Este arquivo cria o banco JÁ ATUALIZADO. Toda vez que entrar uma migração
-- nova em migracoes/, ela também é copiada para cá e a versão no fim sobe.

PRAGMA foreign_keys = ON;

-- Quem agenda (criado automaticamente no primeiro agendamento)
CREATE TABLE IF NOT EXISTS clientes (
    id          INTEGER PRIMARY KEY,
    nome        TEXT    NOT NULL CHECK (length(trim(nome)) > 0),
    telefone    TEXT    NOT NULL UNIQUE,
    email       TEXT,   -- login do site (só quem criou conta tem e-mail e senha)
    observacoes TEXT,
    criado_em   TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    senha_hash  TEXT
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_clientes_email ON clientes (email) WHERE email IS NOT NULL;

-- Quem atende. Cada profissional cuida de UMA área (Cabelo, Unhas, ...)
CREATE TABLE IF NOT EXISTS profissionais (
    id        INTEGER PRIMARY KEY,
    nome      TEXT    NOT NULL CHECK (length(trim(nome)) > 0),
    area      TEXT    NOT NULL,
    telefone  TEXT,
    ativo     INTEGER NOT NULL DEFAULT 1 CHECK (ativo IN (0, 1))
);

-- Catálogo do salão. Cada serviço pertence a UMA área
CREATE TABLE IF NOT EXISTS servicos (
    id              INTEGER PRIMARY KEY,
    nome            TEXT    NOT NULL UNIQUE CHECK (length(trim(nome)) > 0),
    area            TEXT    NOT NULL,
    descricao       TEXT,
    preco_centavos  INTEGER NOT NULL CHECK (preco_centavos >= 0),
    duracao_minutos INTEGER NOT NULL CHECK (duracao_minutos > 0),
    ativo           INTEGER NOT NULL DEFAULT 1 CHECK (ativo IN (0, 1))
);

-- O coração do sistema
CREATE TABLE IF NOT EXISTS agendamentos (
    id               INTEGER PRIMARY KEY,
    cliente_id       INTEGER NOT NULL REFERENCES clientes(id)      ON DELETE RESTRICT,
    profissional_id  INTEGER NOT NULL REFERENCES profissionais(id) ON DELETE RESTRICT,
    data_hora_inicio TEXT    NOT NULL
        CHECK (data_hora_inicio GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9] [0-9][0-9]:[0-9][0-9]:[0-9][0-9]'),
    data_hora_fim    TEXT    NOT NULL
        CHECK (data_hora_fim    GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9] [0-9][0-9]:[0-9][0-9]:[0-9][0-9]'),
    status           TEXT    NOT NULL DEFAULT 'agendado'
        CHECK (status IN ('agendado', 'concluido', 'cancelado', 'faltou')),
    observacoes      TEXT,
    criado_em        TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    origem           TEXT    NOT NULL DEFAULT 'site'
        CHECK (origem IN ('site', 'recepcao')),
    visita_id        INTEGER,  -- liga os serviços marcados juntos (id do 1º agendamento)
    CHECK (data_hora_fim > data_hora_inicio)
);

-- Serviços de cada agendamento
CREATE TABLE IF NOT EXISTS agendamento_servicos (
    agendamento_id         INTEGER NOT NULL REFERENCES agendamentos(id) ON DELETE CASCADE,
    servico_id             INTEGER NOT NULL REFERENCES servicos(id)     ON DELETE RESTRICT,
    preco_cobrado_centavos INTEGER NOT NULL CHECK (preco_cobrado_centavos >= 0),
    PRIMARY KEY (agendamento_id, servico_id)
);

-- Índices: deixam rápidas as buscas mais comuns
CREATE INDEX IF NOT EXISTS idx_agendamentos_profissional_inicio
    ON agendamentos (profissional_id, data_hora_inicio);

CREATE INDEX IF NOT EXISTS idx_agendamentos_cliente
    ON agendamentos (cliente_id);

CREATE INDEX IF NOT EXISTS idx_agendamentos_visita
    ON agendamentos (visita_id);

-- Bloqueios pontuais (folga, médico, férias, feriado). profissional_id NULL = todas.
CREATE TABLE IF NOT EXISTS bloqueios (
    id              INTEGER PRIMARY KEY,
    profissional_id INTEGER REFERENCES profissionais(id) ON DELETE CASCADE,
    inicio          TEXT    NOT NULL
        CHECK (inicio GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9] [0-9][0-9]:[0-9][0-9]:[0-9][0-9]'),
    fim             TEXT    NOT NULL
        CHECK (fim    GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9] [0-9][0-9]:[0-9][0-9]:[0-9][0-9]'),
    motivo          TEXT    NOT NULL CHECK (length(trim(motivo)) > 0),
    criado_em       TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    CHECK (fim > inicio)
);

CREATE INDEX IF NOT EXISTS idx_bloqueios_periodo ON bloqueios (inicio, fim);

-- Versão do banco = número da última migração em migracoes/
PRAGMA user_version = 4;
