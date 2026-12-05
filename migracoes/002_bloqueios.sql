-- 002: bloqueios pontuais (folga, médico, férias, feriado...).
-- profissional_id vazio (NULL) = vale para TODAS as profissionais (ex.: feriado).
CREATE TABLE bloqueios (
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

CREATE INDEX idx_bloqueios_periodo ON bloqueios (inicio, fim);
