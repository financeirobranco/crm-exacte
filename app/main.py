from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import func
from sqlalchemy.orm import Session

from . import auth, models, planos
from .api import router as api_router
from .database import Base, engine, get_db

BASE_DIR = Path(__file__).parent

app = FastAPI(title="Exacte CRM")
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")
app.include_router(api_router)


@app.on_event("startup")
def criar_tabelas():
    Base.metadata.create_all(bind=engine)


@app.get("/health")
def health():
    return {"status": "ok"}


def ctx(request: Request, db: Session):
    uid = auth.ler_uid(request)
    usuario = db.get(models.Usuario, uid) if uid else None

    pendentes = 0
    kanban_total = 0
    if usuario:
        pendentes = (
            db.query(func.count(models.Lead.id))
            .filter(models.Lead.usuario_id == usuario.id,
                    models.Lead.pre_etapa.isnot(None))
            .scalar()
        ) or 0
        kanban_total = (
            db.query(func.count(models.Lead.id))
            .filter(models.Lead.usuario_id == usuario.id,
                    models.Lead.pre_etapa.is_(None))
            .scalar()
        ) or 0

    return {
        "request": request,
        "usuario": usuario,
        "pendentes": pendentes,
        "kanban_total": kanban_total,
        "planos": planos.PLANOS,
        "trial_dias": planos.TRIAL_DIAS,
    }


def render(nome: str, request: Request, db: Session, **extra):
    dados = ctx(request, db)
    dados.update(extra)
    return templates.TemplateResponse(nome, dados)


def pagina_protegida(nome: str, request: Request, db: Session):
    dados = ctx(request, db)
    if not dados["usuario"]:
        return RedirectResponse("/entrar", status_code=303)
    if not dados["usuario"].plano:
        return RedirectResponse("/planos", status_code=303)
    return render(nome, request, db)


@app.get("/", response_class=HTMLResponse)
def raiz(request: Request, db: Session = Depends(get_db)):
    dados = ctx(request, db)
    if not dados["usuario"]:
        return RedirectResponse("/entrar", status_code=303)
    if not dados["usuario"].plano:
        return RedirectResponse("/planos", status_code=303)
    return RedirectResponse("/kanban", status_code=303)


@app.get("/entrar", response_class=HTMLResponse)
def pagina_entrar(request: Request, db: Session = Depends(get_db)):
    return render("entrar.html", request, db)


@app.get("/planos", response_class=HTMLResponse)
def pagina_planos(request: Request, db: Session = Depends(get_db)):
    dados = ctx(request, db)
    if not dados["usuario"]:
        return RedirectResponse("/entrar", status_code=303)
    return render("planos.html", request, db)


@app.get("/captacao", response_class=HTMLResponse)
def pagina_captacao(request: Request, db: Session = Depends(get_db)):
    return pagina_protegida("captacao.html", request, db)


@app.get("/prospeccao", response_class=HTMLResponse)
def pagina_prospeccao(request: Request, db: Session = Depends(get_db)):
    return pagina_protegida("prospeccao.html", request, db)


@app.get("/pre-validacao", response_class=HTMLResponse)
def pagina_pre_validacao(request: Request, db: Session = Depends(get_db)):
    return pagina_protegida("pre_validacao.html", request, db)


@app.get("/kanban", response_class=HTMLResponse)
def pagina_kanban(request: Request, db: Session = Depends(get_db)):
    return pagina_protegida("kanban.html", request, db)


@app.get("/atividades", response_class=HTMLResponse)
def pagina_atividades(request: Request, db: Session = Depends(get_db)):
    return pagina_protegida("atividades.html", request, db)


@app.get("/metas", response_class=HTMLResponse)
def pagina_metas(request: Request, db: Session = Depends(get_db)):
    return pagina_protegida("metas.html", request, db)


@app.get("/configuracoes", response_class=HTMLResponse)
def pagina_configuracoes(request: Request, db: Session = Depends(get_db)):
    return pagina_protegida("configuracoes.html", request, db)


@app.get("/admin", response_class=HTMLResponse)
def pagina_admin(request: Request, db: Session = Depends(get_db)):
    dados = ctx(request, db)
    if not dados["usuario"]:
        return RedirectResponse("/entrar", status_code=303)
    if dados["usuario"].papel != models.Papel.ADMIN:
        return RedirectResponse("/captacao", status_code=303)
    return render("admin.html", request, db)