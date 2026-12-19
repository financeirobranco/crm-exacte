"""Modelos do Exacte CRM."""

import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean, Column, DateTime, Enum, Float, ForeignKey, Integer,
    String, Text, UniqueConstraint,
)
from sqlalchemy.orm import validates

from .database import Base


def agora():
    return datetime.now(timezone.utc)


class Papel(str, enum.Enum):
    ADMIN = "admin"
    USUARIO = "usuario"


class EtapaFunil(str, enum.Enum):
    NOVO = "novo"
    CONTATO = "contato"
    QUALIFICADO = "qualificado"
    PROPOSTA = "proposta"
    NEGOCIACAO = "negociacao"
    GANHO = "ganho"
    PERDIDO = "perdido"


class PreEtapa(str, enum.Enum):
    RECEBIDO = "recebido"
    ANALISE = "analise"
    APROVADO = "aprovado"


class StatusAssinatura(str, enum.Enum):
    ATIVO = "ativo"
    PENDENTE = "pendente"
    CANCELADO = "cancelado"


class Usuario(Base):
    __tablename__ = "usuarios"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    nome = Column(String(120), nullable=False)
    empresa = Column(String(120), nullable=True)
    email = Column(String(160), nullable=False, unique=True, index=True)
    telefone = Column(String(40), nullable=True)
    senha_hash = Column(String(200), nullable=False)
    papel = Column(Enum(Papel), nullable=False, default=Papel.USUARIO, index=True)

    plano = Column(String(20), nullable=True, index=True)
    plano_inicio = Column(DateTime, nullable=True)
    plano_fim = Column(DateTime, nullable=True)

    criado_em = Column(DateTime, nullable=False, default=agora)
    atualizado_em = Column(DateTime, nullable=False, default=agora, onupdate=agora)

    @validates("email")
    def normaliza_email(self, _key, value):
        return value.strip().lower() if value else None

    @property
    def iniciais(self) -> str:
        partes = [p for p in (self.nome or "").split() if p]
        if not partes:
            return "?"
        if len(partes) == 1:
            return partes[0][:2].upper()
        return (partes[0][0] + partes[-1][0]).upper()


class Lead(Base):
    __tablename__ = "leads"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    usuario_id = Column(
        String(36),
        ForeignKey("usuarios.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    nome = Column(String(160), nullable=False)
    empresa = Column(String(200), nullable=True)
    email = Column(String(160), nullable=True, index=True)
    telefone = Column(String(40), nullable=True)
    documento = Column(String(20), nullable=True, index=True)

    razao_social = Column(String(200), nullable=True)
    nome_fantasia = Column(String(200), nullable=True)
    situacao_cadastral = Column(String(60), nullable=True)
    cnae_principal = Column(String(20), nullable=True, index=True)
    cnae_descricao = Column(String(200), nullable=True)
    municipio = Column(String(120), nullable=True, index=True)
    uf = Column(String(2), nullable=True, index=True)
    cep = Column(String(10), nullable=True)
    endereco = Column(Text, nullable=True)
    capital_social = Column(Float, nullable=True)
    data_abertura = Column(String(20), nullable=True)
    socios = Column(Text, nullable=True)
    dados_json = Column(Text, nullable=True)

    origem = Column(String(40), nullable=False, default="captacao", index=True)
    pre_etapa = Column(Enum(PreEtapa), nullable=True, index=True)
    etapa = Column(
        Enum(EtapaFunil), nullable=False, default=EtapaFunil.NOVO, index=True
    )
    valor_estimado = Column(Float, nullable=False, default=0.0)
    observacoes = Column(Text, nullable=True)

    criado_em = Column(DateTime, nullable=False, default=agora)
    atualizado_em = Column(DateTime, nullable=False, default=agora, onupdate=agora)

    @validates("email")
    def normaliza_email(self, _key, value):
        return value.strip().lower() if value else None


class Empresa(Base):
    """Catalogo local de empresas. Alimentado pelo ETL da Receita Federal."""

    __tablename__ = "empresas"

    id = Column(Integer, primary_key=True, autoincrement=True)
    cnpj = Column(String(14), nullable=False, unique=True, index=True)
    razao_social = Column(String(200), nullable=False, index=True)
    nome_fantasia = Column(String(200), nullable=True)
    cnae_principal = Column(String(10), nullable=True, index=True)
    cnae_descricao = Column(String(200), nullable=True)
    uf = Column(String(2), nullable=False, index=True)
    municipio = Column(String(120), nullable=False, index=True)
    municipio_norm = Column(String(120), nullable=True, index=True)
    porte = Column(String(30), nullable=True)
    situacao = Column(String(40), nullable=True)
    telefone = Column(String(40), nullable=True)
    email = Column(String(160), nullable=True)
    atualizado_em = Column(DateTime, nullable=False, default=agora)


class Atividade(Base):
    __tablename__ = "atividades"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    usuario_id = Column(
        String(36),
        ForeignKey("usuarios.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    tipo = Column(String(30), nullable=False, index=True)
    titulo = Column(String(200), nullable=False)
    descricao = Column(Text, nullable=True)
    empresa = Column(String(200), nullable=True)
    criado_em = Column(DateTime, nullable=False, default=agora, index=True)


class Assinatura(Base):
    __tablename__ = "assinaturas"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    usuario_id = Column(
        String(36),
        ForeignKey("usuarios.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )

    nome = Column(String(120), nullable=False)
    empresa = Column(String(120), nullable=True)
    email = Column(String(160), nullable=False)
    plano = Column(String(20), nullable=False, index=True)
    valor = Column(Float, nullable=False, default=0.0)
    status = Column(
        Enum(StatusAssinatura),
        nullable=False,
        default=StatusAssinatura.ATIVO,
        index=True,
    )
    inicio = Column(DateTime, nullable=False, default=agora)
    vencimento = Column(DateTime, nullable=True)
    metodo = Column(String(20), nullable=True)
    criado_em = Column(DateTime, nullable=False, default=agora)


class Meta(Base):
    __tablename__ = "metas"
    __table_args__ = (
        UniqueConstraint("usuario_id", "periodo", name="uq_meta_usuario_periodo"),
    )

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    usuario_id = Column(
        String(36),
        ForeignKey("usuarios.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    periodo = Column(String(7), nullable=False, index=True)

    meta_leads = Column(Integer, nullable=False, default=0)
    meta_valor = Column(Float, nullable=False, default=0.0)

    criado_em = Column(DateTime, nullable=False, default=agora)
    atualizado_em = Column(DateTime, nullable=False, default=agora, onupdate=agora)