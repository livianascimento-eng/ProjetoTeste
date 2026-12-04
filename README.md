# 💇 Sistema de Agendamento para Salão de Beleza

Sistema web para organizar a agenda de um salão: cadastro de clientes, serviços e profissionais, e agendamentos com **bloqueio automático de horários em conflito**.

Projeto pessoal desenvolvido para praticar desenvolvimento web completo, do banco de dados à interface, com versionamento em Git.

## ✨ Funcionalidades

- **Clientes:** cadastro e listagem
- **Serviços:** cadastro com preço e duração
- **Profissionais:** cadastro com especialidade
- **Agendamentos:**
  - escolha de cliente, profissional e um ou mais serviços
  - cálculo automático do horário de término (soma da duração dos serviços)
  - cálculo do valor total
  - **bloqueio de conflito:** não permite dois atendimentos sobrepostos para o mesmo profissional
  - controle de status: agendado, concluído, cancelado e faltou

## 🛠️ Tecnologias

- **Python 3** com **Flask**
- **SQLite** (banco relacional com chaves estrangeiras e restrições `CHECK`)
- **HTML e CSS** com templates **Jinja2**
- **Git** e **GitHub**

## 🧠 Decisões técnicas

- **Preços em centavos (inteiro):** evita erros de arredondamento de números decimais.
- **Preço congelado no agendamento:** o valor cobrado é salvo no momento do agendamento, então mudar o preço no catálogo não altera o histórico.
- **Regra de conflito:** dois horários se sobrepõem quando `inicio_novo < fim_existente` **e** `fim_novo > inicio_existente`. Agendamentos cancelados ou com falta liberam o horário.
- **Consultas parametrizadas (`?`):** protegem contra SQL Injection.
- **Cadastros desativados em vez de apagados:** preservam o histórico de atendimentos.

## ▶️ Como rodar o projeto

```bash
# 1. Clonar o repositório
git clone https://github.com/livianascimento-eng/ProjetoTeste.git
cd ProjetoTeste

# 2. Criar e ativar o ambiente virtual (Windows)
python -m venv .venv
.venv\Scripts\Activate.ps1

# 3. Instalar as dependências
pip install -r requirements.txt

# 4. Criar o banco de dados
python criar_banco.py

# 5. Iniciar o servidor
python main.py
```

Depois, acesse **http://127.0.0.1:5000** no navegador.

## 📁 Estrutura

```
├── main.py            # rotas e regras de negócio
├── db.py              # conexão com o banco
├── schema.sql         # criação das tabelas
├── criar_banco.py     # script que cria o banco a partir do schema
├── requirements.txt   # dependências
└── templates/         # páginas HTML (Jinja2)
    ├── base.html
    ├── agendamentos/
    ├── clientes/
    ├── profissionais/
    └── servicos/
```

## 🗺️ Próximos passos

- [ ] Interface com visual próprio
- [ ] Editar e desativar cadastros
- [ ] Filtrar a agenda por dia e por profissional
- [ ] Vincular quais serviços cada profissional realiza
- [ ] Publicar online

---

Desenvolvido por [Livia](https://github.com/livianascimento-eng).