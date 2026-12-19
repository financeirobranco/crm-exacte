import json
import random  # mantido apenas para o script de seed legado
import os
from datetime import datetime, timedelta, timezone
import unicodedata


from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr
from sqlalchemy import func
from sqlalchemy.orm import Session

from . import auth, cnpj as servico_cnpj, models, planos, prospeccao
from .database import get_db

router = APIRouter(prefix="/api")

def _sem_acento(valor) -> str:
    if not valor:
        return ""
    texto = unicodedata.normalize("NFKD", str(valor))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return " ".join(texto.upper().split())


def _onde_esta(lead: models.Lead) -> str:
    if lead.pre_etapa:
        return {
            "recebido": "Pré-validação · Recebidos",
            "analise": "Pré-validação · Em análise",
            "aprovado": "Pré-validação · Aprovados",
        }.get(lead.pre_etapa.value, "Pré-validação")

    return {
        "novo": "Funil · Novo",
        "contato": "Funil · Contato",
        "qualificado": "Funil · Qualificado",
        "proposta": "Funil · Proposta",
        "negociacao": "Funil · Negociação",
        "ganho": "Funil · Ganho",
        "perdido": "Funil · Perdido",
    }.get(lead.etapa.value if lead.etapa else "", "Funil")


def buscar_leads_na_base(db, usuario, uf, cidade, cnae, limite=50):
    """Leads do próprio usuário que batem com os filtros da prospecção.

    A comparação de município é feita em Python porque a carteira é
    pequena e o nome vem acentuado da BrasilAPI, enquanto o filtro da
    tela pode vir sem acento (ou o contrário).
    """
    consulta = db.query(models.Lead).filter(
        models.Lead.usuario_id == usuario.id
    )

    if uf:
        consulta = consulta.filter(models.Lead.uf == uf.strip().upper())

    cnae_num = servico_cnpj.so_digitos(cnae) if cnae else ""
    if cnae_num:
        consulta = consulta.filter(
            models.Lead.cnae_principal.like(f"{cnae_num}%")
        )

    itens = consulta.order_by(models.Lead.criado_em.desc()).limit(300).all()

    if cidade:
        alvo = _sem_acento(cidade)
        itens = [l for l in itens if alvo in _sem_acento(l.municipio)]

    return [
        {**serializa_lead(l), "onde_esta": _onde_esta(l)}
        for l in itens[:limite]
    ]


# ---------------------------------------------------------------- utilidades

def usuario_atual(request: Request, db: Session) -> models.Usuario:
    uid = auth.ler_uid(request)
    if not uid:
        raise HTTPException(401, "Sessão expirada")
    usuario = db.get(models.Usuario, uid)
    if usuario is None:
        raise HTTPException(401, "Sessão inválida")
    return usuario


def exigir_admin(usuario: models.Usuario):
    if usuario.papel != models.Papel.ADMIN:
        raise HTTPException(403, "Apenas administradores")


def registrar(db, usuario, tipo, titulo, descricao=None, empresa=None):
    db.add(models.Atividade(
        usuario_id=usuario.id, tipo=tipo, titulo=titulo,
        descricao=descricao, empresa=empresa,
    ))


def serializa_lead(lead: models.Lead) -> dict:
    try:
        socios = json.loads(lead.socios) if lead.socios else []
    except (ValueError, TypeError):
        socios = []

    documento = lead.documento
    digitos = servico_cnpj.so_digitos(documento) if documento else ""

    if len(digitos) == 14:
        cnpj_formatado = servico_cnpj.formata_cnpj(digitos)
    else:
        cnpj_formatado = documento or None

    return {
        "id": lead.id,
        "nome": lead.nome,
        "razao_social": lead.razao_social or lead.nome,
        "nome_fantasia": lead.nome_fantasia,
        "empresa": lead.empresa,
        "documento": documento,
        "cnpj": documento,
        "cnpj_formatado": cnpj_formatado,
        "municipio": lead.municipio,
        "uf": lead.uf,
        "endereco": lead.endereco,
        "cep": lead.cep,
        "cnae_principal": lead.cnae_principal,
        "cnae_descricao": lead.cnae_descricao,
        "situacao_cadastral": lead.situacao_cadastral,
        "capital_social": lead.capital_social,
        "data_abertura": lead.data_abertura,
        "socios": socios,
        "origem": lead.origem,
        "pre_etapa": lead.pre_etapa.value if lead.pre_etapa else None,
        "etapa": lead.etapa.value if lead.etapa else None,
        "valor_estimado": lead.valor_estimado,
        "telefone": lead.telefone,
        "email": lead.email,
        "observacoes": lead.observacoes,
        "criado_em": lead.criado_em.isoformat() if lead.criado_em else None,
        "atualizado_em": (
            lead.atualizado_em.isoformat() if lead.atualizado_em else None
        ),
    }


# ---------------------------------------------------------------- autenticação

class RegistroIn(BaseModel):
    nome: str
    empresa: str | None = None
    email: EmailStr
    senha: str


class LoginIn(BaseModel):
    email: EmailStr
    senha: str


@router.post("/auth/registrar")
def registrar_conta(dados: RegistroIn, response: Response,
                    db: Session = Depends(get_db)):
    if len(dados.senha) < 6:
        raise HTTPException(400, "A senha precisa ter ao menos 6 caracteres")

    if db.query(models.Usuario).filter_by(email=dados.email.lower()).first():
        raise HTTPException(409, "Este e-mail já está cadastrado")

    primeiro = db.query(func.count(models.Usuario.id)).scalar() == 0

    usuario = models.Usuario(
        nome=dados.nome.strip(),
        empresa=(dados.empresa or "").strip() or None,
        email=dados.email.lower(),
        senha_hash=auth.hash_senha(dados.senha),
        papel=models.Papel.ADMIN if primeiro else models.Papel.USUARIO,
    )
    db.add(usuario)
    db.commit()
    db.refresh(usuario)

    response.set_cookie(
        auth.COOKIE_NOME, auth.gerar_token(usuario.id),
        httponly=True, samesite="lax", max_age=auth.MAX_IDADE_SEGUNDOS,
        secure=auth.COOKIE_SECURE,
    )
    return {"ok": True, "proximo": "/planos"}


@router.post("/auth/entrar")
def entrar(dados: LoginIn, response: Response, db: Session = Depends(get_db)):
    usuario = db.query(models.Usuario).filter_by(email=dados.email.lower()).first()
    if usuario is None or not auth.verificar_senha(dados.senha, usuario.senha_hash):
        raise HTTPException(401, "E-mail ou senha incorretos")

    response.set_cookie(
        auth.COOKIE_NOME, auth.gerar_token(usuario.id),
        httponly=True, samesite="lax", max_age=auth.MAX_IDADE_SEGUNDOS,
        secure=auth.COOKIE_SECURE,
    )

    return {"ok": True, "proximo": "/kanban" if usuario.plano else "/planos"}


@router.post("/auth/sair")
def sair(response: Response):
    response.delete_cookie(auth.COOKIE_NOME)
    return {"ok": True}


@router.get("/eu")
def eu(request: Request, db: Session = Depends(get_db)):
    usuario = usuario_atual(request, db)
    return {
        "id": usuario.id,
        "nome": usuario.nome,
        "empresa": usuario.empresa,
        "email": usuario.email,
        "telefone": usuario.telefone,
        "papel": usuario.papel.value,
        "plano": usuario.plano,
        "plano_nome": planos.PLANOS.get(usuario.plano or "", {}).get("nome"),
        "plano_fim": usuario.plano_fim.isoformat() if usuario.plano_fim else None,
        "iniciais": usuario.iniciais,
    }


class PerfilIn(BaseModel):
    nome: str
    empresa: str | None = None
    telefone: str | None = None


@router.put("/eu")
def atualizar_perfil(dados: PerfilIn, request: Request,
                     db: Session = Depends(get_db)):
    usuario = usuario_atual(request, db)
    usuario.nome = dados.nome.strip()
    usuario.empresa = (dados.empresa or "").strip() or None
    usuario.telefone = (dados.telefone or "").strip() or None
    db.commit()
    return {"ok": True, "iniciais": usuario.iniciais}


# ---------------------------------------------------------------- planos

class PlanoIn(BaseModel):
    plano: str
    metodo: str | None = "pix"


@router.get("/planos")
def listar_planos():
    return {"planos": planos.PLANOS, "trial_dias": planos.TRIAL_DIAS}


@router.post("/assinatura")
def criar_assinatura(dados: PlanoIn, request: Request,
                     db: Session = Depends(get_db)):
    usuario = usuario_atual(request, db)

    if dados.plano != "trial" and dados.plano not in planos.PLANOS:
        raise HTTPException(400, "Plano inválido")

    agora = datetime.now(timezone.utc)

    if dados.plano == "trial":
        fim = agora + timedelta(days=planos.TRIAL_DIAS)
        usuario.plano = "trial"
        usuario.plano_inicio = agora
        usuario.plano_fim = fim
        db.commit()
        return {"ok": True, "plano": "trial", "vencimento": fim.isoformat()}

    info = planos.PLANOS[dados.plano]
    fim = planos.proximo_vencimento(agora, dados.plano)

    usuario.plano = dados.plano
    usuario.plano_inicio = agora
    usuario.plano_fim = fim

    db.add(models.Assinatura(
        usuario_id=usuario.id,
        nome=usuario.nome,
        empresa=usuario.empresa,
        email=usuario.email,
        plano=dados.plano,
        valor=info["valor"],
        status=models.StatusAssinatura.ATIVO,
        inicio=agora,
        vencimento=fim,
        metodo=dados.metodo,
    ))
    registrar(db, usuario, "assinatura",
              f"Assinatura {info['nome']} ativada",
              f"R$ {info['valor']:.2f} via {dados.metodo}")
    db.commit()

    return {"ok": True, "plano": dados.plano, "vencimento": fim.isoformat()}


# ---------------------------------------------------------------- captação

class CnpjIn(BaseModel):
    cnpj: str


@router.post("/cnpj")
def consultar_cnpj(dados: CnpjIn, request: Request,
                   db: Session = Depends(get_db)):
    usuario_atual(request, db)

    numero = servico_cnpj.so_digitos(dados.cnpj)
    if len(numero) != 14:
        raise HTTPException(400, "CNPJ precisa ter 14 dígitos")
    if not servico_cnpj.valida_cnpj(numero):
        raise HTTPException(400, "CNPJ inválido. Confira os dígitos.")

    try:
        bruto = servico_cnpj.buscar(numero)
    except Exception as erro:
        raise HTTPException(502, f"Não foi possível consultar a Receita: {erro}")

    if bruto is None:
        raise HTTPException(404, "CNPJ não encontrado na base da Receita")

    return {"dados": servico_cnpj.normalizar(bruto), "bruto": bruto}


class EnviarCaptacaoIn(BaseModel):
    dados: dict
    bruto: dict | None = None
    email: str | None = None
    telefone: str | None = None
    valor_estimado: float = 0.0


@router.post("/captacao/enviar")
def enviar_captacao(dados: EnviarCaptacaoIn, request: Request,
                    db: Session = Depends(get_db)):
    usuario = usuario_atual(request, db)
    info = dados.dados
    cnpj_num = servico_cnpj.so_digitos(info.get("cnpj"))

    if len(cnpj_num) != 14:
        raise HTTPException(400, "CNPJ inválido")
    if not servico_cnpj.valida_cnpj(cnpj_num):
        raise HTTPException(400, "CNPJ reprovado na validação de dígitos")

    existente = (
        db.query(models.Lead)
        .filter(models.Lead.usuario_id == usuario.id,
                models.Lead.documento == cnpj_num)
        .first()
    )
    if existente:
        return {
            "ok": True,
            "lead_id": existente.id,
            "duplicado": True,
            "local": "pre-validacao" if existente.pre_etapa else "kanban",
            "etapa": (
                existente.pre_etapa.value if existente.pre_etapa
                else existente.etapa.value
            ),
        }

    email_final = ((dados.email or "").strip().lower()
                   or info.get("email"))
    telefone_final = ((dados.telefone or "").strip()
                      or (info.get("telefones") or [None])[0])

    try:
        valor_final = max(0.0, float(dados.valor_estimado or 0))
    except (TypeError, ValueError):
        valor_final = 0.0

    lead = models.Lead(
        usuario_id=usuario.id,
        nome=info.get("razao_social") or f"Empresa {cnpj_num}",
        empresa=info.get("nome_fantasia") or info.get("razao_social"),
        documento=cnpj_num,
        razao_social=info.get("razao_social"),
        nome_fantasia=info.get("nome_fantasia"),
        situacao_cadastral=info.get("situacao_cadastral"),
        cnae_principal=info.get("cnae_principal"),
        cnae_descricao=info.get("cnae_descricao"),
        municipio=info.get("municipio"),
        uf=info.get("uf"),
        cep=info.get("cep"),
        endereco=info.get("endereco"),
        capital_social=info.get("capital_social"),
        data_abertura=info.get("data_abertura"),
        socios=json.dumps(info.get("socios") or [], ensure_ascii=False),
        dados_json=json.dumps(dados.bruto or {}, ensure_ascii=False),
        email=email_final,
        telefone=telefone_final,
        valor_estimado=valor_final,
        origem="captacao",
        pre_etapa=models.PreEtapa.RECEBIDO,
        etapa=models.EtapaFunil.NOVO,
    )
    db.add(lead)
    registrar(db, usuario, "captacao", "Lead captado por CNPJ",
              servico_cnpj.formata_cnpj(cnpj_num), info.get("razao_social"))
    db.commit()
    db.refresh(lead)

    return {"ok": True, "lead_id": lead.id, "duplicado": False}


# ---------------------------------------------------------------- prospecção

class ProspeccaoIn(BaseModel):
    uf: str
    cidade: str | None = None
    cidade_ibge: str | None = None
    cnae: str | None = None
    porte: str | None = None
    quantidade: int = 10
    apenas_ativas: bool = True


@router.get("/prospeccao/diagnostico")
def diagnostico_prospeccao(request: Request, db: Session = Depends(get_db)):
    """Ajuda a validar a configuração das fontes em produção."""
    usuario_atual(request, db)

    total_local = db.query(func.count(models.Empresa.id)).scalar() or 0

    por_uf = (
        db.query(models.Empresa.uf, func.count(models.Empresa.id))
        .group_by(models.Empresa.uf)
        .order_by(func.count(models.Empresa.id).desc())
        .limit(10)
        .all()
    )

    return {
        "provedores_configurados": [
            p.strip() for p in
            (os.getenv("PROSPECCAO_PROVEDORES", "local,apify")).split(",")
            if p.strip()
        ],
        "apify_token_presente": bool(os.getenv("APIFY_TOKEN")),
        "apify_actor": os.getenv("APIFY_ACTOR", "epicscrapers/brazil-cnpj-scraper"),
        "base_local_total": total_local,
        "base_local_por_uf": [{"uf": uf, "total": t} for uf, t in por_uf],
    }


class VerificarIn(BaseModel):
    cnpjs: list[str]


@router.post("/prospeccao/verificar")
def verificar_cnpjs(dados: VerificarIn, request: Request,
                    db: Session = Depends(get_db)):
    usuario = usuario_atual(request, db)

    numeros = [servico_cnpj.so_digitos(c) for c in dados.cnpjs[:500]]
    numeros = [n for n in numeros if len(n) == 14]
    if not numeros:
        return {"existentes": []}

    encontrados = (
        db.query(models.Lead)
        .filter(models.Lead.usuario_id == usuario.id,
                models.Lead.documento.in_(numeros))
        .all()
    )

    return {
        "existentes": [
            {
                "lead_id": l.id,
                "cnpj": l.documento,
                "cnpj_formatado": servico_cnpj.formata_cnpj(l.documento),
                "razao_social": l.razao_social or l.nome,
                "local": "pre-validacao" if l.pre_etapa else "kanban",
                "etapa": (l.pre_etapa.value if l.pre_etapa else l.etapa.value),
                "desde": (l.criado_em.date().isoformat()
                          if l.criado_em else None),
                "valor_estimado": l.valor_estimado or 0,
            }
            for l in encontrados
        ]
    }


class EnviarProspeccaoIn(BaseModel):
    leads: list[dict]


@router.post("/prospeccao/enviar")
def enviar_prospeccao(dados: EnviarProspeccaoIn, request: Request,
                      db: Session = Depends(get_db)):
    usuario = usuario_atual(request, db)
    criados = 0
    duplicados = []
    invalidos = []

    for item in dados.leads:
        numero = servico_cnpj.so_digitos(item.get("cnpj"))

        # Filtro definitivo contra dado fictício
        if len(numero) != 14 or not servico_cnpj.valida_cnpj(numero):
            invalidos.append({
                "cnpj": numero or None,
                "razao_social": item.get("razao_social"),
                "motivo": "CNPJ reprovado na validação de dígitos",
            })
            continue

        existente = (
            db.query(models.Lead)
            .filter(models.Lead.usuario_id == usuario.id,
                    models.Lead.documento == numero)
            .first()
        )

        if existente:
            duplicados.append({
                "lead_id": existente.id,
                "cnpj": numero,
                "cnpj_formatado": servico_cnpj.formata_cnpj(numero),
                "razao_social": existente.razao_social or existente.nome,
                "local": "pre-validacao" if existente.pre_etapa else "kanban",
                "etapa": (
                    existente.pre_etapa.value if existente.pre_etapa
                    else existente.etapa.value
                ),
                "desde": (existente.criado_em.date().isoformat()
                          if existente.criado_em else None),
                "valor_estimado": existente.valor_estimado or 0,
            })
            continue

        db.add(models.Lead(
            usuario_id=usuario.id,
            nome=item.get("razao_social") or f"Empresa {numero}",
            empresa=item.get("razao_social"),
            documento=numero,
            razao_social=item.get("razao_social"),
            nome_fantasia=item.get("nome_fantasia"),
            cnae_principal=item.get("cnae_principal"),
            cnae_descricao=item.get("cnae_descricao"),
            municipio=item.get("municipio"),
            uf=item.get("uf"),
            situacao_cadastral=item.get("situacao"),
            telefone=item.get("telefone"),
            email=(item.get("email") or "").strip().lower() or None,
            origem="prospeccao",
            pre_etapa=models.PreEtapa.RECEBIDO,
            etapa=models.EtapaFunil.NOVO,
        ))
        criados += 1

    registrar(
        db, usuario, "prospeccao", "Leads enviados para pré-validação",
        f"{criados} criados, {len(duplicados)} duplicados, "
        f"{len(invalidos)} inválidos",
    )
    db.commit()

    return {
        "ok": True,
        "criados": criados,
        "duplicados": duplicados,
        "invalidos": invalidos,
    }


class ReimportarIn(BaseModel):
    lead_ids: list[str]


@router.post("/prospeccao/reimportar")
def reimportar_leads(dados: ReimportarIn, request: Request,
                     db: Session = Depends(get_db)):
    """Reabre leads existentes na primeira coluna da pré-validação.

    Opção A: um CNPJ, um registro. O histórico original permanece intacto
    e a etapa anterior é gravada na atividade para permitir auditoria.
    """
    usuario = usuario_atual(request, db)
    reabertos = 0
    ignorados = 0

    for lead_id in dados.lead_ids:
        lead = db.get(models.Lead, lead_id)
        if lead is None or lead.usuario_id != usuario.id:
            ignorados += 1
            continue

        etapa_anterior = (
            lead.pre_etapa.value if lead.pre_etapa else lead.etapa.value
        )

        lead.pre_etapa = models.PreEtapa.RECEBIDO
        lead.etapa = models.EtapaFunil.NOVO
        lead.atualizado_em = datetime.now(timezone.utc)
        reabertos += 1

        registrar(
            db, usuario, "envio", "Lead reimportado da prospecção",
            f"Reaberto em Recebidos. Etapa anterior: {etapa_anterior}",
            lead.razao_social or lead.nome,
        )

    db.commit()
    return {"ok": True, "reabertos": reabertos, "ignorados": ignorados}


# ---------------------------------------------------------------- leads

@router.get("/pre-validacao")
def listar_pre_validacao(request: Request, db: Session = Depends(get_db)):
    usuario = usuario_atual(request, db)
    leads = (
        db.query(models.Lead)
        .filter(models.Lead.usuario_id == usuario.id,
                models.Lead.pre_etapa.isnot(None))
        .order_by(models.Lead.criado_em.desc())
        .all()
    )

    colunas = {"recebido": [], "analise": [], "aprovado": []}
    for lead in leads:
        colunas[lead.pre_etapa.value].append(serializa_lead(lead))
    return {"colunas": colunas}


@router.get("/kanban")
def listar_kanban(request: Request, db: Session = Depends(get_db)):
    usuario = usuario_atual(request, db)
    leads = (
        db.query(models.Lead)
        .filter(models.Lead.usuario_id == usuario.id,
                models.Lead.pre_etapa.is_(None))
        .order_by(models.Lead.atualizado_em.desc())
        .all()
    )

    colunas = {e.value: [] for e in models.EtapaFunil}
    for lead in leads:
        colunas[lead.etapa.value].append(serializa_lead(lead))

    total_abertas = sum(
        len(v) for k, v in colunas.items() if k not in ("ganho", "perdido")
    )
    valor_negociacao = sum(i["valor_estimado"] for i in colunas["negociacao"])
    ganhos = len(colunas["ganho"])
    perdidos = len(colunas["perdido"])
    denominador = ganhos + perdidos

    return {
        "colunas": colunas,
        "metricas": {
            "abertas": total_abertas,
            "valor_negociacao": valor_negociacao,
            "conversao": round((ganhos / denominador * 100), 1) if denominador else 0.0,
        },
    }


@router.get("/leads/{lead_id}")
def detalhe_lead(lead_id: str, request: Request, db: Session = Depends(get_db)):
    usuario = usuario_atual(request, db)
    lead = db.get(models.Lead, lead_id)
    if lead is None or lead.usuario_id != usuario.id:
        raise HTTPException(404, "Lead não encontrado")
    return serializa_lead(lead)


class LeadPatchIn(BaseModel):
    pre_etapa: str | None = None
    etapa: str | None = None
    valor_estimado: float | None = None
    observacoes: str | None = None

class LeadEdicaoIn(BaseModel):
    nome: str | None = None
    empresa: str | None = None
    email: str | None = None
    telefone: str | None = None
    documento: str | None = None

    razao_social: str | None = None
    nome_fantasia: str | None = None
    situacao_cadastral: str | None = None
    cnae_principal: str | None = None
    cnae_descricao: str | None = None

    cep: str | None = None
    endereco: str | None = None
    municipio: str | None = None
    uf: str | None = None

    capital_social: float | None = None
    data_abertura: str | None = None

    valor_estimado: float | None = None
    observacoes: str | None = None

@router.patch("/leads/{lead_id}")
def editar_lead(lead_id: str, dados: LeadEdicaoIn, request: Request,
                db: Session = Depends(get_db)):
    usuario = usuario_atual(request, db)

    lead = db.query(models.Lead).filter(models.Lead.id == lead_id).first()
    if not lead:
        raise HTTPException(404, "Lead não encontrado")

    if lead.usuario_id != usuario.id and usuario.papel != models.Papel.ADMIN:
        raise HTTPException(403, "Você não tem permissão para editar este lead")

    enviados = (
        dados.model_dump(exclude_unset=True)
        if hasattr(dados, "model_dump")
        else dados.dict(exclude_unset=True)
    )

    alteracoes = []

    for campo, valor_bruto in enviados.items():
        if campo not in CAMPOS_EDITAVEIS:
            continue

        valor = valor_bruto
        if isinstance(valor, str):
            valor = valor.strip()
        if valor == "":
            valor = None

        # -------- validações por campo --------
        if campo == "nome":
            if not valor:
                raise HTTPException(400, "O nome do contato não pode ficar vazio")

        if campo == "email" and valor:
            if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", valor):
                raise HTTPException(400, "E-mail inválido")
            valor = valor.lower()

        if campo == "uf" and valor:
            valor = valor.upper()
            if len(valor) != 2 or not valor.isalpha():
                raise HTTPException(400, "UF deve ter duas letras")

        if campo == "documento":
            numero = servico_cnpj.so_digitos(valor) if valor else None
            if numero:
                if len(numero) == 14 and not servico_cnpj.valida_cnpj(numero):
                    raise HTTPException(
                        400, "CNPJ inválido: o dígito verificador não confere"
                    )
                if len(numero) not in (11, 14):
                    raise HTTPException(
                        400, "Documento deve ter 11 (CPF) ou 14 (CNPJ) dígitos"
                    )

                outro = (
                    db.query(models.Lead)
                    .filter(
                        models.Lead.usuario_id == usuario.id,
                        models.Lead.documento == numero,
                        models.Lead.id != lead.id,
                    )
                    .first()
                )
                if outro:
                    raise HTTPException(
                        409,
                        f"Já existe outro lead com este documento: "
                        f"{outro.razao_social or outro.nome}",
                    )
            valor = numero

        if campo == "cnae_principal" and valor:
            valor = servico_cnpj.so_digitos(valor) or None

        if campo == "valor_estimado":
            if valor is None:
                valor = 0.0
            if valor < 0:
                raise HTTPException(400, "Valor estimado não pode ser negativo")

        if campo == "capital_social" and valor is not None and valor < 0:
            raise HTTPException(400, "Capital social não pode ser negativo")

        # -------- compara e grava --------
        atual = getattr(lead, campo)

        if campo == "valor_estimado":
            if abs(float(atual or 0) - float(valor or 0)) < 0.005:
                continue
        else:
            if (atual or None) == (valor or None):
                continue

        setattr(lead, campo, valor)
        alteracoes.append(ROTULOS_CAMPO.get(campo, campo))

    if not alteracoes:
        return {
            "alterado": False,
            "campos": [],
            "lead": serializa_lead(lead),
        }

    lead.atualizado_em = models.agora()

    registrar(
        db, usuario, "edicao",
        f"Lead editado: {lead.razao_social or lead.nome}",
        "Campos alterados: " + ", ".join(alteracoes),
    )
    db.commit()
    db.refresh(lead)

    return {
        "alterado": True,
        "campos": alteracoes,
        "lead": serializa_lead(lead),
    }


@router.post("/leads/{lead_id}/enviar-ao-kanban")
def enviar_ao_kanban(lead_id: str, request: Request,
                     db: Session = Depends(get_db)):
    usuario = usuario_atual(request, db)
    lead = db.get(models.Lead, lead_id)
    if lead is None or lead.usuario_id != usuario.id:
        raise HTTPException(404, "Lead não encontrado")

    lead.pre_etapa = None
    lead.etapa = models.EtapaFunil.NOVO
    registrar(db, usuario, "envio", "Lead aprovado enviado ao kanban",
              lead.razao_social or lead.nome, lead.razao_social)
    db.commit()
    return {"ok": True}


class LeadManualIn(BaseModel):
    empresa: str
    contato: str | None = None
    telefone: str | None = None
    email: str | None = None
    valor_estimado: float = 0.0
    etapa: str = "novo"


@router.post("/leads")
def criar_lead_manual(dados: LeadManualIn, request: Request,
                      db: Session = Depends(get_db)):
    usuario = usuario_atual(request, db)

    lead = models.Lead(
        usuario_id=usuario.id,
        nome=dados.contato or dados.empresa,
        empresa=dados.empresa,
        razao_social=dados.empresa,
        telefone=dados.telefone,
        email=(dados.email or "").strip().lower() or None,
        valor_estimado=max(0.0, dados.valor_estimado),
        etapa=models.EtapaFunil(dados.etapa),
        origem="manual",
        pre_etapa=None,
    )
    db.add(lead)
    registrar(db, usuario, "captacao", "Lead criado manualmente",
              dados.empresa, dados.empresa)
    db.commit()
    db.refresh(lead)
    return {"ok": True, "lead": serializa_lead(lead)}


# ---------------------------------------------------------------- atividades

@router.get("/atividades")
def listar_atividades(request: Request, tipo: str | None = None,
                      db: Session = Depends(get_db)):
    usuario = usuario_atual(request, db)
    consulta = db.query(models.Atividade).filter_by(usuario_id=usuario.id)
    if tipo and tipo != "todas":
        consulta = consulta.filter(models.Atividade.tipo == tipo)

    itens = consulta.order_by(models.Atividade.criado_em.desc()).limit(300).all()
    return {
        "atividades": [
            {
                "id": a.id,
                "tipo": a.tipo,
                "titulo": a.titulo,
                "descricao": a.descricao,
                "empresa": a.empresa,
                "criado_em": a.criado_em.isoformat(),
            }
            for a in itens
        ]
    }


# ---------------------------------------------------------------- metas

class MetaIn(BaseModel):
    periodo: str
    meta_leads: int = 0
    meta_valor: float = 0.0


def _intervalo(periodo: str):
    try:
        ano, mes = [int(p) for p in periodo.split("-")]
        datetime(ano, mes, 1)
    except (ValueError, TypeError):
        raise HTTPException(400, "Período inválido. Use o formato AAAA-MM")

    ultimo_dia = (
        datetime(ano + (mes // 12), (mes % 12) + 1, 1) - timedelta(days=1)
    ).day
    return datetime(ano, mes, 1), datetime(ano, mes, ultimo_dia, 23, 59, 59)


def _captados_no_periodo(db, usuario_id, inicio, fim) -> int:
    return (
        db.query(func.count(models.Lead.id))
        .filter(models.Lead.usuario_id == usuario_id,
                models.Lead.criado_em >= inicio,
                models.Lead.criado_em <= fim)
        .scalar()
    ) or 0


@router.get("/metas")
def obter_meta(request: Request, periodo: str | None = None,
               db: Session = Depends(get_db)):
    usuario = usuario_atual(request, db)
    periodo = periodo or datetime.now().strftime("%Y-%m")
    inicio, fim = _intervalo(periodo)

    meta = db.query(models.Meta).filter_by(
        usuario_id=usuario.id, periodo=periodo).first()

    captados = _captados_no_periodo(db, usuario.id, inicio, fim)

    ganhos = (
        db.query(models.Lead)
        .filter(models.Lead.usuario_id == usuario.id,
                models.Lead.etapa == models.EtapaFunil.GANHO,
                models.Lead.atualizado_em >= inicio,
                models.Lead.atualizado_em <= fim)
        .all()
    )
    valor_ganho = sum((l.valor_estimado or 0) for l in ganhos)

    meta_leads = meta.meta_leads if meta else 0
    meta_valor = meta.meta_valor if meta else 0.0

    historico = []
    hoje = datetime.now()
    for i in range(5, -1, -1):
        total = hoje.month - 1 - i
        ano = hoje.year + (total // 12)
        mes = (total % 12) + 1
        p = f"{ano:04d}-{mes:02d}"
        ini, fimm = _intervalo(p)
        linha = db.query(models.Meta).filter_by(
            usuario_id=usuario.id, periodo=p).first()
        historico.append({
            "periodo": p,
            "captados": _captados_no_periodo(db, usuario.id, ini, fimm),
            "meta_leads": linha.meta_leads if linha else 0,
        })

    return {
        "periodo": periodo,
        "meta_leads": meta_leads,
        "meta_valor": round(meta_valor, 2),
        "captados": captados,
        "valor_ganho": round(valor_ganho, 2),
        "progresso_leads": round(captados / meta_leads * 100, 1) if meta_leads else 0.0,
        "progresso_valor": round(valor_ganho / meta_valor * 100, 1) if meta_valor else 0.0,
        "historico": historico,
    }


@router.post("/metas")
def salvar_meta(dados: MetaIn, request: Request, db: Session = Depends(get_db)):
    usuario = usuario_atual(request, db)
    _intervalo(dados.periodo)

    meta = db.query(models.Meta).filter_by(
        usuario_id=usuario.id, periodo=dados.periodo).first()
    if meta is None:
        meta = models.Meta(usuario_id=usuario.id, periodo=dados.periodo)
        db.add(meta)

    meta.meta_leads = max(0, dados.meta_leads)
    meta.meta_valor = max(0.0, dados.meta_valor)
    db.commit()

    return {"ok": True}


# ---------------------------------------------------------------- admin

@router.get("/admin/metricas")
def metricas_admin(request: Request, db: Session = Depends(get_db)):
    usuario = usuario_atual(request, db)
    exigir_admin(usuario)

    assinaturas = db.query(models.Assinatura).all()
    ativas = [a for a in assinaturas
              if a.status == models.StatusAssinatura.ATIVO]

    mrr = sum(planos.valor_mensalizado(a.plano) for a in ativas)
    ticket = (sum(a.valor for a in ativas) / len(ativas)) if ativas else 0.0

    agora = datetime.now(timezone.utc)
    novos = len([
        a for a in ativas
        if a.inicio and a.inicio.year == agora.year
        and a.inicio.month == agora.month
    ])

    return {
        "mrr": round(mrr, 2),
        "assinantes_ativos": len(ativas),
        "novos_no_mes": novos,
        "ticket_medio": round(ticket, 2),
    }


@router.get("/admin/assinantes")
def listar_assinantes(request: Request, db: Session = Depends(get_db)):
    usuario = usuario_atual(request, db)
    exigir_admin(usuario)

    itens = db.query(models.Assinatura).order_by(
        models.Assinatura.criado_em.desc()).all()

    return {
        "assinantes": [
            {
                "id": a.id,
                "nome": a.nome,
                "empresa": a.empresa,
                "email": a.email,
                "plano": a.plano,
                "plano_nome": planos.PLANOS.get(a.plano, {}).get("nome", a.plano),
                "valor": a.valor,
                "status": a.status.value,
                "inicio": a.inicio.isoformat() if a.inicio else None,
                "vencimento": a.vencimento.isoformat() if a.vencimento else None,
            }
            for a in itens
        ]
    }


class AssinanteIn(BaseModel):
    nome: str
    empresa: str | None = None
    email: EmailStr
    plano: str


@router.post("/admin/assinantes")
def criar_assinante(dados: AssinanteIn, request: Request,
                    db: Session = Depends(get_db)):
    usuario = usuario_atual(request, db)
    exigir_admin(usuario)

    if dados.plano not in planos.PLANOS:
        raise HTTPException(400, "Plano inválido")

    agora = datetime.now(timezone.utc)
    assinatura = models.Assinatura(
        nome=dados.nome,
        empresa=dados.empresa,
        email=dados.email.lower(),
        plano=dados.plano,
        valor=planos.PLANOS[dados.plano]["valor"],
        status=models.StatusAssinatura.PENDENTE,
        inicio=agora,
        vencimento=planos.proximo_vencimento(agora, dados.plano),
    )
    db.add(assinatura)
    db.commit()
    db.refresh(assinatura)
    return {"ok": True, "id": assinatura.id}


class AssinantePatchIn(BaseModel):
    plano: str | None = None
    status: str | None = None


@router.patch("/admin/assinantes/{assinatura_id}")
def atualizar_assinante(assinatura_id: str, dados: AssinantePatchIn,
                        request: Request, db: Session = Depends(get_db)):
    usuario = usuario_atual(request, db)
    exigir_admin(usuario)

    assinatura = db.get(models.Assinatura, assinatura_id)
    if assinatura is None:
        raise HTTPException(404, "Assinatura não encontrada")

    if dados.plano and dados.plano in planos.PLANOS:
        assinatura.plano = dados.plano
        assinatura.valor = planos.PLANOS[dados.plano]["valor"]
        assinatura.vencimento = planos.proximo_vencimento(
            assinatura.inicio, dados.plano)

    if dados.status:
        assinatura.status = models.StatusAssinatura(dados.status)

    db.commit()
    return {"ok": True}


@router.delete("/admin/assinantes/{assinatura_id}")
def remover_assinante(assinatura_id: str, request: Request,
                      db: Session = Depends(get_db)):
    usuario = usuario_atual(request, db)
    exigir_admin(usuario)

    assinatura = db.get(models.Assinatura, assinatura_id)
    if assinatura is None:
        raise HTTPException(404, "Assinatura não encontrada")

    db.delete(assinatura)
    db.commit()
    return {"ok": True}

    
@router.post("/prospeccao/gerar")
def gerar_prospeccao(dados: ProspeccaoIn, request: Request,
                     db: Session = Depends(get_db)):
    usuario = usuario_atual(request, db)

    uf = (dados.uf or "").strip().upper()
    if len(uf) != 2:
        raise HTTPException(400, "UF inválida")

    filtros = prospeccao.Filtros(
        uf=uf,
        cidade=dados.cidade,
        cidade_ibge=dados.cidade_ibge,
        cnae=dados.cnae,
        porte=dados.porte,
        quantidade=dados.quantidade,
        apenas_ativas=dados.apenas_ativas,
    )

    try:
        resultado = prospeccao.buscar(db, filtros)
    except prospeccao.ErroProspeccao as erro:
        raise HTTPException(502, str(erro))

    for empresa in resultado.empresas:
        empresa["cnpj_formatado"] = servico_cnpj.formata_cnpj(empresa["cnpj"])

    da_base = buscar_leads_na_base(db, usuario, uf, dados.cidade, dados.cnae)

    registrar(
        db, usuario, "prospeccao",
        f"Lista gerada em {dados.cidade or uf}/{uf}",
        f"{len(resultado.empresas)} no catálogo, {len(da_base)} já na base · "
        f"fonte: {resultado.fonte or 'nenhuma'}",
    )
    db.commit()

    return {
        "empresas": resultado.empresas,
        "da_base": da_base,
        "fonte": resultado.fonte,
        "aviso": resultado.aviso,
        "total_catalogo": resultado.total_catalogo,
        "ufs_carregadas": resultado.ufs_carregadas,
        "demonstracao": False,
    }