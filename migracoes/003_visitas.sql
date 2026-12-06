-- 003: liga os serviços marcados juntos (a mesma "visita" da cliente).
-- Cada serviço continua sendo um agendamento, com a sua profissional e o seu horário.
-- visita_id = id do primeiro agendamento da visita. Agendamentos antigos ficam com o próprio id.
ALTER TABLE agendamentos ADD COLUMN visita_id INTEGER;
UPDATE agendamentos SET visita_id = id WHERE visita_id IS NULL;
CREATE INDEX idx_agendamentos_visita ON agendamentos (visita_id);
