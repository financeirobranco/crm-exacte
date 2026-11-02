import os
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
