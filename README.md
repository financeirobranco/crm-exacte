# CRM

CRM em FastAPI com captacao automatica de leads e funil Kanban.

## Rodar localmente

1. python -m venv .venv
2. source .venv/bin/activate (ou .venv/Scripts/activate no Windows)
3. pip install -r requirements.txt
4. cp .env.example .env
5. uvicorn app.main:app --reload

Acesse http://localhost:8000 - login padrao admin / admin123.

## Deploy no Railway

1. git init, git add ., git commit -m inicial
2. Railway: New Project, Deploy from GitHub repo
3. Add PostgreSQL
4. Variables: SECRET_KEY, ADMIN_USER, ADMIN_PASSWORD, AMBIENTE=producao
5. Generate Domain
