-- 001: guarda de onde veio cada agendamento.
-- 'site'     = a cliente marcou sozinha pelo site
-- 'recepcao' = a recepcionista marcou pelo sistema do salão
-- Os agendamentos que já existem ficam como 'site' (o DEFAULT).
ALTER TABLE agendamentos ADD COLUMN origem TEXT NOT NULL DEFAULT 'site'
    CHECK (origem IN ('site', 'recepcao'));
