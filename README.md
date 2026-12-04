# 💇 Sistema de Agendamento para Salão de Beleza

Sistema de agendamento online para salão de beleza, dividido em **duas partes**:

- **Site da cliente:** em 4 passos (seus dados → serviço → horário → confirmar), a cliente vê **só os horários realmente livres** e agenda com um clique.
- **Sistema do salão (com senha):** a equipe vê a agenda do dia, os agendamentos que **chegaram pelo site**, as clientes, os serviços e as profissionais.

O sistema **escolhe sozinho a profissional** da área certa, ou respeita a preferência da cliente, se ela tiver uma.

Projeto pessoal desenvolvido para praticar desenvolvimento web completo, do banco de dados à interface, com versionamento em Git.

## ✨ Funcionalidades

### Site da cliente
- Passo a passo com barra de progresso, pensado primeiro para o celular
- Começa só com **nome e WhatsApp**: o cadastro da cliente é criado sozinho e reconhecido pelo telefone nas próximas vezes
- Serviços separados por área (Cabelo, Unhas, Depilação...)
- Escolha do dia nos próximos 14 dias de funcionamento
- **Grade de horários livres**, calculada na hora
- Preferência de profissional opcional ("Sem preferência" por padrão)

### Sistema do salão (com senha)
- Agenda por dia, com navegação entre os dias
- Indicadores do dia: atendimentos, concluídos e faturamento previsto
- Lista dos agendamentos que **chegaram pelo site** nas últimas 24 horas
- Status de cada atendimento: agendado, concluído, cancelado e faltou
- Clientes, serviços (área, preço e duração) e profissionais (área)

## 🧠 Como funciona a agenda

- Cada **profissional atende uma área** e cada **serviço pertence a uma área**. Assim, quem faz unha nunca recebe um corte de cabelo.
- Os horários são gerados de 30 em 30 minutos dentro do funcionamento do salão (configurável em `config.py`).
- Um horário aparece se **pelo menos uma** profissional da área está livre durante **toda** a duração do serviço.
- **Regra de conflito:** dois atendimentos se sobrepõem quando `inicio_novo < fim_existente` **e** `fim_novo > inicio_existente`. Cancelados e faltas liberam o horário.
- **Escolha automática:** entre as profissionais livres, o sistema escolhe quem tem **menos atendimentos no dia**, para dividir o trabalho.
- Ao confirmar, o horário é **verificado de novo**, para o caso de outra cliente ter pegado a mesma vaga.

## 🛠️ Tecnologias

- **Python 3** com **Flask**
- **SQLite** (chaves estrangeiras, `UNIQUE` e restrições `CHECK`)
- **HTML e CSS** com templates **Jinja2**, sem frameworks de CSS
- **Git** e **GitHub**

## 🔒 Outras decisões técnicas

- **Preços em centavos (inteiro):** sem erros de arredondamento.
- **Preço congelado no agendamento:** mudar o catálogo não altera o histórico.
- **Consultas parametrizadas (`?`):** proteção contra SQL Injection.
- **Templates com escape automático:** proteção contra XSS.
- **Blueprints do Flask:** site da cliente e sistema do salão separados em módulos, usando o mesmo banco.
- **Escolhas guardadas na sessão:** cada passo do agendamento lembra o anterior sem precisar de login da cliente.

## ▶️ Como rodar o projeto

```bash
git clone https://github.com/livianascimento-eng/ProjetoTeste.git
cd ProjetoTeste

python -m venv .venv
.venv\Scripts\Activate.ps1        # Windows

pip install -r requirements.txt

python criar_banco.py             # cria o banco
python popular_exemplo.py         # (opcional) serviços e profissionais de exemplo

python main.py
```

- Site da cliente: **http://127.0.0.1:5000**
- Sistema do salão: **http://127.0.0.1:5000/salao** (senha padrão: `rose123`, definida em `config.py` ou na variável de ambiente `SENHA_SALAO`)

## 📁 Estrutura

```
├── main.py              # cria o app e junta as duas partes
├── cliente.py           # site da cliente (passo a passo de agendamento)
├── salao.py             # sistema do salão (login, agenda, cadastros)
├── agenda.py            # regras da agenda: horários livres e escolha de profissional
├── formatos.py          # formatação de dinheiro, datas e telefone
├── config.py            # nome do salão, áreas, horário de funcionamento e senha
├── db.py                # conexão com o banco
├── schema.sql           # criação das tabelas
├── criar_banco.py       # cria o banco a partir do schema
├── popular_exemplo.py   # dados de exemplo
├── static/style.css     # visual
└── templates/
    ├── cliente/         # telas do site da cliente
    └── salao/           # telas do sistema do salão
```

## 🗺️ Próximos passos

- [ ] Contas individuais para a equipe (hoje é uma senha única)
- [ ] Editar e desativar serviços e profissionais
- [ ] Cliente cancelar o próprio agendamento
- [ ] Folgas e horários individuais das profissionais
- [ ] Lembrete por WhatsApp
- [ ] Publicar online

---

Desenvolvido por [Livia](https://github.com/livianascimento-eng).
