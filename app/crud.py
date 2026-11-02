from datetime import datetime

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
