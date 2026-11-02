import enum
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
