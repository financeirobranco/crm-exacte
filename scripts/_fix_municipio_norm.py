"""Cria a coluna empresas.municipio_norm e preenche os registros.

Idempotente: pode rodar quantas vezes quiser.
"""

import os
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import inspect, text

from app.database import SessionLocal, engine


def norm(valor):
    if not valor:
        return ""
    texto = unicodedata.normalize("NFKD", str(valor))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return " ".join(texto.upper().split())


def main():
    insp = inspect(engine)
    if "empresas" not in insp.get_table_names():
        print("Tabela empresas nao existe. Rode scripts/migrar.py primeiro.")
        return

    colunas = {c["name"] for c in insp.get_columns("empresas")}

    if "municipio_norm" not in colunas:
        with engine.begin() as conn:
            conn.execute(text(
                "ALTER TABLE empresas ADD COLUMN municipio_norm VARCHAR(120)"
            ))
        print("+ empresas.municipio_norm criada")
    else:
        print("= empresas.municipio_norm ja existe")

    with engine.begin() as conn:
        try:
            conn.execute(text(
                "CREATE INDEX IF NOT EXISTS ix_empresas_municipio_norm "
                "ON empresas (municipio_norm)"
            ))
        except Exception as erro:
            print(f"  index: {erro}")

    from app.models import Empresa

    db = SessionLocal()
    total = 0

    try:
        while True:
            lote = (
                db.query(Empresa)
                .filter((Empresa.municipio_norm.is_(None))
                        | (Empresa.municipio_norm == ""))
                .limit(5000)
                .all()
            )
            if not lote:
                break
            for empresa in lote:
                empresa.municipio_norm = norm(empresa.municipio)
            db.commit()
            total += len(lote)
            print(f"  preenchidos: {total}")
    finally:
        db.close()

    print(f"Concluido. Registros atualizados: {total}")


if __name__ == "__main__":
    main()