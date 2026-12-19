"""Cria tabelas e aplica colunas novas. Idempotente."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import inspect, text

from app.database import Base, engine
from app import models  # noqa: F401


COLUNAS_LEADS = [
    ("documento", "VARCHAR(20)"),
    ("razao_social", "VARCHAR(200)"),
    ("nome_fantasia", "VARCHAR(200)"),
    ("situacao_cadastral", "VARCHAR(60)"),
    ("cnae_principal", "VARCHAR(20)"),
    ("cnae_descricao", "VARCHAR(200)"),
    ("municipio", "VARCHAR(120)"),
    ("uf", "VARCHAR(2)"),
    ("cep", "VARCHAR(10)"),
    ("endereco", "TEXT"),
    ("capital_social", "FLOAT"),
    ("data_abertura", "VARCHAR(20)"),
    ("socios", "TEXT"),
    ("dados_json", "TEXT"),
    ("pre_etapa", "VARCHAR(20)"),
    ("origem", "VARCHAR(40) DEFAULT 'captacao'"),
    ("valor_estimado", "FLOAT DEFAULT 0"),
    ("observacoes", "TEXT"),
]


def main():
    url = os.getenv("DATABASE_URL", "sqlite:///./crm.db")
    alvo = url.split("@")[-1] if "@" in url else url
    print(f"Banco: {alvo}")

    print("Criando tabelas ausentes...")
    Base.metadata.create_all(bind=engine)

    insp = inspect(engine)
    tabelas = insp.get_table_names()
    print(f"Tabelas: {', '.join(sorted(tabelas))}")

    if "leads" in tabelas:
        existentes = {c["name"] for c in insp.get_columns("leads")}
        adicionadas = 0

        with engine.begin() as conn:
            for nome, tipo in COLUNAS_LEADS:
                if nome in existentes:
                    continue
                conn.execute(text(f"ALTER TABLE leads ADD COLUMN {nome} {tipo}"))
                print(f"  + leads.{nome}")
                adicionadas += 1

            for nome, cols in [
                ("ix_leads_documento_usuario", "(usuario_id, documento)"),
                ("ix_leads_usuario_pre", "(usuario_id, pre_etapa)"),
                ("ix_leads_usuario_etapa", "(usuario_id, etapa)"),
            ]:
                try:
                    conn.execute(text(
                        f"CREATE UNIQUE INDEX IF NOT EXISTS {nome} "
                        f"ON leads {cols}"
                        if "documento" in cols else
                        f"CREATE INDEX IF NOT EXISTS {nome} ON leads {cols}"
                    ))
                except Exception as erro:
                    print(f"  index {nome}: {erro}")

        print(f"Colunas adicionadas em leads: {adicionadas}")

    if "empresas" in tabelas:
        with engine.begin() as conn:
            for nome, cols in [
                ("ix_empresas_uf_municipio", "(uf, municipio)"),
                ("ix_empresas_uf_cnae", "(uf, cnae_principal)"),
                ("ix_empresas_uf_situacao", "(uf, situacao)"),
            ]:
                try:
                    conn.execute(text(
                        f"CREATE INDEX IF NOT EXISTS {nome} ON empresas {cols}"
                    ))
                except Exception as erro:
                    print(f"  index {nome}: {erro}")

    print("Pronto.")

def preencher_municipio_norm():
    import unicodedata

    from app.database import SessionLocal
    from app.models import Empresa

    def norm(valor):
        if not valor:
            return ""
        texto = unicodedata.normalize("NFKD", str(valor))
        texto = "".join(c for c in texto if not unicodedata.combining(c))
        return " ".join(texto.upper().split())

    db = SessionLocal()
    total = 0

    while True:
        lote = (
            db.query(Empresa)
            .filter(Empresa.municipio_norm.is_(None))
            .limit(5000)
            .all()
        )
        if not lote:
            break
        for empresa in lote:
            empresa.municipio_norm = norm(empresa.municipio)
        db.commit()
        total += len(lote)
        print(f"  municipio_norm: {total} registros...")

    db.close()
    print(f"  municipio_norm preenchido: {total}")

if __name__ == "__main__":
    main()