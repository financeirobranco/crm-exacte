"""
Bootstrap do backend — cria toda a estrutura Python do CRM.
Rode na raiz do projeto: python criar_python.py
"""

from pathlib import Path

ARQUIVOS = {
    "app/__init__.py": '"""Pacote da aplicação CRM."""\n',

    "app/database.py": '''import os

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()

if not DATABASE_URL:
    DATABASE_URL = "sqlite:///./crm.db"

# Railway entrega "postgres://"; SQLAlchemy exige "postgresql://"
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
''',

    "app/models.py": '''import enum
import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, Enum, Float, String, Text
from sqlalchemy.orm import validates

from .database import Base


class EtapaFunil(str, enum.Enum):
    NOVO = "novo"
    CONTATO = "contato"
    QUALIFICADO = "qualificado"
    PROPOSTA = "proposta"
    NEGOCIACAO = "negociacao"
    GANHO = "ganho"
    PERDIDO = "perdido"


class Lead(Base):
    __tablename__ = "leads"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    nome = Column(String(120), nullable=False)
    empresa = Column(String(120), nullable=True)
    email = Column(String(160), nullable=True, index=True)
    telefone = Column(String(40), nullable=True)
    origem = Column(String(60), nullable=False, default="site")
    etapa = Column(Enum(EtapaFunil), nullable=False, default=EtapaFunil.NOVO, index=True)
    valor_estimado = Column(Float, nullable=False, default=0.0)
    observacoes = Column(Text, nullable=True)
    utm_source = Column(String(80), nullable=True)
    utm_campaign = Column(String(80), nullable=True)
    ip_captura = Column(String(45), nullable=True)
    criado_em = Column(DateTime, nullable=False, default=datetime.utcnow)
    atualizado_em = Column(
        DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    @validates("email")
    def normaliza_email(self, _key, value):
        return value.strip().lower() if value else None
''',

    "app/schemas.py": '''from datetime import datetime
from typing import Optional

from pydantic import BaseModel, EmailStr, Field, field_validator

from .models import EtapaFunil


class LeadCaptura(BaseModel):
    """Payload do formulário público e da API de captação."""

    nome: str = Field(..., min_length=2, max_length=120)
    empresa: Optional[str] = Field(None, max_length=120)
    email: Optional[EmailStr] = None
    telefone: Optional[str] = Field(None, max_length=40)
    valor_estimado: float = Field(0.0, ge=0)
    observacoes: Optional[str] = Field(None, max_length=2000)
    utm_source: Optional[str] = Field(None, max_length=80)
    utm_campaign: Optional[str] = Field(None, max_length=80)

    @field_validator("nome", "empresa")
    @classmethod
    def limpa_texto(cls, v):
        return v.strip() if isinstance(v, str) else v

    @field_validator("telefone")
    @classmethod
    def valida_telefone(cls, v):
        if v is None:
            return v
        digitos = "".join(c for c in v if c.isdigit())
        if len(digitos) < 10:
            raise ValueError("Telefone deve ter ao menos 10 dígitos")
        return v.strip()


class LeadCreate(LeadCaptura):
    origem: str = Field("api", max_length=60)
    etapa: EtapaFunil = EtapaFunil.NOVO


class LeadUpdate(BaseModel):
    nome: Optional[str] = Field(None, min_length=2, max_length=120)
    empresa: Optional[str] = None
    email: Optional[EmailStr] = None
    telefone: Optional[str] = None
    etapa: Optional[EtapaFunil] = None
    valor_estimado: Optional[float] = Field(None, ge=0)
    observacoes: Optional[str] = None


class LeadOut(BaseModel):
    id: str
    nome: str
    empresa: Optional[str]
    email: Optional[str]
    telefone: Optional[str]
    origem: str
    etapa: EtapaFunil
    valor_estimado: float
    observacoes: Optional[str]
    criado_em: datetime
    atualizado_em: datetime

    model_config = {"from_attributes": True}


class DashboardResumo(BaseModel):
    total_leads: int
    valor_total_pipeline: float
    valor_ganho: float
    taxa_conversao: float
    por_etapa: dict[str, int]
''',

    "app/crud.py": '''from datetime import datetime

from sqlalchemy import func
from sqlalchemy.orm import Session

from . import models, schemas


def criar_lead(db: Session, dados: schemas.LeadCreate, ip: str | None = None) -> models.Lead:
    lead = models.Lead(
        **dados.model_dump(exclude={"utm_source", "utm_campaign"}),
        utm_source=dados.utm_source,
        utm_campaign=dados.utm_campaign,
        ip_captura=ip,
    )
    db.add(lead)
    db.commit()
    db.refresh(lead)
    return lead


def listar_leads(db: Session, etapa: models.EtapaFunil | None = None) -> list[models.Lead]:
    q = db.query(models.Lead)
    if etapa:
        q = q.filter(models.Lead.etapa == etapa)
    return q.order_by(models.Lead.atualizado_em.desc()).all()


def obter_lead(db: Session, lead_id: str) -> models.Lead | None:
    return db.get(models.Lead, lead_id)


def atualizar_lead(db: Session, lead: models.Lead, dados: schemas.LeadUpdate) -> models.Lead:
    for campo, valor in dados.model_dump(exclude_unset=True).items():
        setattr(lead, campo, valor)
    lead.atualizado_em = datetime.utcnow()
    db.commit()
    db.refresh(lead)
    return lead


def excluir_lead(db: Session, lead: models.Lead) -> None:
    db.delete(lead)
    db.commit()


def resumo(db: Session) -> dict:
    total = db.query(func.count(models.Lead.id)).scalar() or 0
    pipeline = (
        db.query(func.coalesce(func.sum(models.Lead.valor_estimado), 0))
        .filter(models.Lead.etapa.notin_([models.EtapaFunil.GANHO, models.EtapaFunil.PERDIDO]))
        .scalar()
        or 0
    )
    ganho = (
        db.query(func.coalesce(func.sum(models.Lead.valor_estimado), 0))
        .filter(models.Lead.etapa == models.EtapaFunil.GANHO)
        .scalar()
        or 0
    )
    fechados = (
        db.query(func.count(models.Lead.id))
        .filter(models.Lead.etapa.in_([models.EtapaFunil.GANHO, models.EtapaFunil.PERDIDO]))
        .scalar()
        or 0
    )
    ganhos = (
        db.query(func.count(models.Lead.id))
        .filter(models.Lead.etapa == models.EtapaFunil.GANHO)
        .scalar()
        or 0
    )

    por_etapa = {
        etapa.value: db.query(func.count(models.Lead.id))
        .filter(models.Lead.etapa == etapa)
        .scalar()
        or 0
        for etapa in models.EtapaFunil
    }

    return {
        "total_leads": total,
        "valor_total_pipeline": round(float(pipeline), 2),
        "valor_ganho": round(float(ganho), 2),
        "taxa_conversao": round((ganhos / fechados * 100) if fechados else 0.0, 1),
        "por_etapa": por_etapa,
    }
''',

    "app/auth.py": '''import os
import secrets

from fastapi import HTTPException, Request, status

SECRET = os.getenv("SECRET_KEY", secrets.token_urlsafe(32))
ADMIN_USER = os.getenv("ADMIN_USER", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin123")

COOKIE_NAME = "crm_session"


def autenticar(usuario: str, senha: str) -> bool:
    return secrets.compare_digest(usuario, ADMIN_USER) and secrets.compare_digest(
        senha, ADMIN_PASSWORD
    )


def sessao_valida(request: Request) -> bool:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return False
    return secrets.compare_digest(token, criar_token())


def exigir_login(request: Request) -> None:
    if not sessao_valida(request):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Não autenticado")


def criar_token() -> str:
    return f"{ADMIN_USER}:{SECRET}"
''',

    "app/main.py": '''import os
from pathlib import Path

from fastapi import Depends, FastAPI, Form, HTTPException, Request, Response
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from . import auth, crud, models, schemas
from .database import Base, engine, get_db

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="CRM",
    description="CRM com captação automática de leads e funil Kanban",
    version="1.0.0",
)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


# ---------- Páginas ----------
@app.get("/", include_in_schema=False)
def raiz(request: Request):
    if not auth.sessao_valida(request):
        return RedirectResponse("/login")
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/login", include_in_schema=False)
def pagina_login():
    return FileResponse(STATIC_DIR / "login.html")


@app.post("/login", include_in_schema=False)
def fazer_login(response: Response, usuario: str = Form(...), senha: str = Form(...)):
    if not auth.autenticar(usuario, senha):
        return RedirectResponse("/login?erro=1", status_code=303)
    resp = RedirectResponse("/", status_code=303)
    resp.set_cookie(
        auth.COOKIE_NAME,
        auth.criar_token(),
        httponly=True,
        samesite="lax",
        max_age=60 * 60 * 12,
        secure=os.getenv("AMBIENTE") == "producao",
    )
    return resp


@app.get("/logout", include_in_schema=False)
def logout():
    resp = RedirectResponse("/login", status_code=303)
    resp.delete_cookie(auth.COOKIE_NAME)
    return resp


@app.get("/captura", include_in_schema=False)
def pagina_captura():
    """Formulário público — pode ser incorporado no site institucional."""
    return FileResponse(STATIC_DIR / "captura.html")


# ---------- Captação pública (sem auth) ----------
@app.post("/api/captura", response_model=schemas.LeadOut, status_code=201, tags=["Captação"])
def captura_publica(
    dados: schemas.LeadCaptura, request: Request, db: Session = Depends(get_db)
):
    payload = schemas.LeadCreate(**dados.model_dump(), origem="site")
    ip = request.client.host if request.client else None
    return crud.criar_lead(db, payload, ip=ip)


# ---------- API autenticada ----------
def protegido(request: Request):
    auth.exigir_login(request)


@app.get("/api/leads", response_model=list[schemas.LeadOut], tags=["Leads"])
def listar(
    request: Request, etapa: models.EtapaFunil | None = None, db: Session = Depends(get_db)
):
    protegido(request)
    return crud.listar_leads(db, etapa)


@app.post("/api/leads", response_model=schemas.LeadOut, status_code=201, tags=["Leads"])
def criar(dados: schemas.LeadCreate, request: Request, db: Session = Depends(get_db)):
    protegido(request)
    ip = request.client.host if request.client else None
    return crud.criar_lead(db, dados, ip=ip)


@app.patch("/api/leads/{lead_id}", response_model=schemas.LeadOut, tags=["Leads"])
def atualizar(
    lead_id: str, dados: schemas.LeadUpdate, request: Request, db: Session = Depends(get_db)
):
    protegido(request)
    lead = crud.obter_lead(db, lead_id)
    if not lead:
        raise HTTPException(404, "Lead não encontrado")
    return crud.atualizar_lead(db, lead, dados)


@app.delete("/api/leads/{lead_id}", status_code=204, tags=["Leads"])
def excluir(lead_id: str, request: Request, db: Session = Depends(get_db)):
    protegido(request)
    lead = crud.obter_lead(db, lead_id)
    if not lead:
        raise HTTPException(404, "Lead não encontrado")
    crud.excluir_lead(db, lead)
    return Response(status_code=204)


@app.get("/api/dashboard", response_model=schemas.DashboardResumo, tags=["Dashboard"])
def dashboard(request: Request, db: Session = Depends(get_db)):
    protegido(request)
    return crud.resumo(db)


@app.get("/health", include_in_schema=False)
def health():
    return {"status": "ok"}
''',

    "requirements.txt": """fastapi==0.115.0
uvicorn[standard]==0.30.6
sqlalchemy==2.0.35
psycopg2-binary==2.9.9
pydantic[email]==2.9.2
python-dotenv==1.0.1
python-multipart==0.0.9
""",

    "Procfile": "web: uvicorn app.main:app --host 0.0.0.0 --port $PORT\n",

    "railway.json": """{
  "$schema": "https://railway.app/railway.schema.json",
  "build": { "builder": "NIXPACKS" },
  "deploy": {
    "startCommand": "uvicorn app.main:app --host 0.0.0.0 --port $PORT",
    "restartPolicyType": "ON_FAILURE",
    "restartPolicyMaxRetries": 5
  }
}
""",

    ".env.example": """# Deixe vazio para usar SQLite local; no Railway o plugin PostgreSQL injeta DATABASE_URL
DATABASE_URL=
SECRET_KEY=troque-esta-chave-em-producao
ADMIN_USER=admin
ADMIN_PASSWORD=admin123
AMBIENTE=desenvolvimento
""",

    ".gitignore": """__pycache__/
*.py[cod]
.env
*.db
*.sqlite3
.venv/
venv/
.DS_Store
.idea/
.vscode/
""",

        "README.md": "# CRM\n\nCRM em FastAPI com captacao automatica de leads e funil Kanban.\n\n## Rodar localmente\n\n1. python -m venv .venv\n2. source .venv/bin/activate (ou .venv/Scripts/activate no Windows)\n3. pip install -r requirements.txt\n4. cp .env.example .env\n5. uvicorn app.main:app --reload\n\nAcesse http://localhost:8000 - login padrao admin / admin123.\n\n## Deploy no Railway\n\n1. git init, git add ., git commit -m inicial\n2. Railway: New Project, Deploy from GitHub repo\n3. Add PostgreSQL\n4. Variables: SECRET_KEY, ADMIN_USER, ADMIN_PASSWORD, AMBIENTE=producao\n5. Generate Domain\n",
}


def criar_pasta(caminho: Path) -> None:
    caminho.mkdir(parents=True, exist_ok=True)


def main() -> None:
    raiz = Path.cwd()
    criados = []
    pulados = []

    for relativo, conteudo in ARQUIVOS.items():
        destino = raiz / relativo
        criar_pasta(destino.parent)
        if destino.exists():
            pulados.append(relativo)
        destino.write_text(conteudo, encoding="utf-8")
        criados.append(relativo)

    print(f"{len(criados)} arquivos escritos.")
    if pulados:
        print(f"{len(pulados)} ja existiam e foram sobrescritos:")
        for p in pulados:
            print(f"  - {p}")
    print("\nProximo passo: python criar_frontend.py")


if __name__ == "__main__":
    main()