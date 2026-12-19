import os
from pathlib import Path
import time
from pathlib import Path
from fastapi import Depends, FastAPI, Form, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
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


# ==================== PROSPECCAO ====================

import httpx
import threading
import uuid as _uuid

_PROSPECCOES = {}
_BRASILAPI_URL = "https://brasilapi.com.br/api/cnpj/v1/{cnpj}"


def _limpar_cnpj(valor: str) -> str:
    return "".join(c for c in valor if c.isdigit())


def _consultar_cnpj(cnpj: str) -> dict:
    with httpx.Client(timeout=20.0) as client:
        r = client.get(_BRASILAPI_URL.format(cnpj=cnpj))
        if r.status_code == 404:
            return {"erro": "CNPJ nao encontrado"}
        if r.status_code != 200:
            return {"erro": "HTTP " + str(r.status_code)}
        return r.json()


def _processar_prospeccao(job_id: str, cnpjs: list, filtros: dict, db_factory):
    job = _PROSPECCOES[job_id]
    job["total"] = len(cnpjs)

    for cnpj in cnpjs:
        job["processados"] += 1
        dados = _consultar_cnpj(cnpj)

        if "erro" in dados:
            job["erros"].append({"cnpj": cnpj, "motivo": dados["erro"]})
            continue

        if filtros.get("uf") and dados.get("uf", "").upper() != filtros["uf"].upper():
            job["pulados"] += 1
            continue

        if filtros.get("cidade"):
            mun = (dados.get("municipio") or "").upper()
            if filtros["cidade"].upper() not in mun:
                job["pulados"] += 1
                continue

        if filtros.get("cnae"):
            cnae = str(dados.get("cnae_fiscal") or "")
            if not cnae.startswith(filtros["cnae"]):
                job["pulados"] += 1
                continue

        db = db_factory()
        try:
            existe = db.query(models.Lead).filter(models.Lead.documento == cnpj).first()
            if existe:
                job["pulados"] += 1
                continue

            email = dados.get("email") or None
            tel = dados.get("ddd_telefone_1") or None
            lead = models.Lead(
                nome=dados.get("razao_social") or dados.get("nome_fantasia") or "Empresa " + cnpj,
                empresa=dados.get("nome_fantasia") or dados.get("razao_social"),
                documento=cnpj,
                email=email,
                telefone=tel,
                etapa="novo",
                origem="prospeccao",
                valor_estimado=0,
                observacoes="CNAE: " + str(dados.get("cnae_fiscal_descricao") or "-")
                            + " | Situacao: " + str(dados.get("descricao_situacao_cadastral") or "-")
                            + " | " + str(dados.get("municipio") or "") + "/" + str(dados.get("uf") or ""),
            )
            db.add(lead)
            db.commit()
            job["criados"] += 1
        except Exception as exc:
            db.rollback()
            job["erros"].append({"cnpj": cnpj, "motivo": str(exc)})
        finally:
            db.close()

        time.sleep(1.1)

    job["status"] = "concluido"


@app.post("/api/prospeccao")
def iniciar_prospeccao(payload: dict, db: Session = Depends(get_db)):
    brutos = payload.get("cnpjs") or []
    filtros = {
        "uf": (payload.get("uf") or "").strip().upper() or None,
        "cidade": (payload.get("cidade") or "").strip() or None,
        "cnae": (payload.get("cnae") or "").strip() or None,
    }

    cnpjs = []
    vistos = set()
    invalidos = []
    for b in brutos:
        c = _limpar_cnpj(str(b))
        if len(c) != 14:
            invalidos.append(str(b))
            continue
        if c in vistos:
            continue
        vistos.add(c)
        cnpjs.append(c)

    if not cnpjs:
        raise HTTPException(400, "Nenhum CNPJ valido informado")

    job_id = str(_uuid.uuid4())
    _PROSPECCOES[job_id] = {
        "status": "processando",
        "total": len(cnpjs),
        "processados": 0,
        "criados": 0,
        "pulados": 0,
        "erros": [],
        "invalidos": invalidos,
    }

    from app.database import SessionLocal
    t = threading.Thread(
        target=_processar_prospeccao,
        args=(job_id, cnpjs, filtros, SessionLocal),
        daemon=True,
    )
    t.start()

    return {"job_id": job_id, "total": len(cnpjs), "invalidos": invalidos}


@app.get("/api/prospeccao/{job_id}")
def status_prospeccao(job_id: str):
    job = _PROSPECCOES.get(job_id)
    if not job:
        raise HTTPException(404, "Job nao encontrado")
    return job


@app.get("/prospeccao", response_class=HTMLResponse)
def pagina_prospeccao():
    caminho = Path(__file__).parent / "static" / "prospeccao.html"
    return caminho.read_text(encoding="utf-8")

# ==================== FIM PROSPECCAO ====================
