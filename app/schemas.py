from datetime import datetime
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
