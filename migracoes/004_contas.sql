-- 004: conta da cliente (login por e-mail).
-- A coluna "email" já existia desde o começo; agora ela vira o login.
-- Clientes que só vieram pela recepção continuam sem e-mail e sem senha.
ALTER TABLE clientes ADD COLUMN senha_hash TEXT;
-- Dois cadastros não podem ter o mesmo e-mail (quem não tem e-mail fica de fora da regra)
CREATE UNIQUE INDEX idx_clientes_email ON clientes (email) WHERE email IS NOT NULL;
