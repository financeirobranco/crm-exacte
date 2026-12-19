"""Importa o CSV do ETL para a tabela `empresas`.

Uso:
    python scripts/importar_empresas.py empresas.csv
"""

import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as lite_insert

from app.database import SessionLocal, engine
from app.models import Empresa


def main():
    if len(sys.argv) < 2:
        print("Uso: python scripts/importar_empresas.py arquivo.csv")
        return

    caminho = sys.argv[1]
    if not os.path.exists(caminho):
        print(f"Arquivo não encontrado: {caminho}")
        return

    dialeto = engine.dialect.name
    inserir = pg_insert if dialeto == "postgresql" else lite_insert

    db = SessionLocal()
    lote = []
    inseridos = 0
    ignorados = 0

    def descarrega():
        nonlocal lote, inseridos
        if not lote:
            return
        stmt = inserir(Empresa).values(lote)
        stmt = stmt.on_conflict_do_update(
            index_elements=[Empresa.cnpj],
            set_={
                "razao_social": stmt.excluded.razao_social,
                "nome_fantasia": stmt.excluded.nome_fantasia,
                "cnae_principal": stmt.excluded.cnae_principal,
                "cnae_descricao": stmt.excluded.cnae_descricao,
                "uf": stmt.excluded.uf,
                "municipio": stmt.excluded.municipio,
                "porte": stmt.excluded.porte,
                "situacao": stmt.excluded.situacao,
                "telefone": stmt.excluded.telefone,
                "email": stmt.excluded.email,
            },
        )
        db.execute(stmt)
        db.commit()
        inseridos += len(lote)
        print(f"  {inseridos} linhas processadas...")
        lote = []

    with open(caminho, newline="", encoding="utf-8-sig") as arquivo:
        for linha in csv.DictReader(arquivo):
            cnpj = "".join(filter(str.isdigit, linha.get("cnpj", "")))
            if len(cnpj) != 14:
                ignorados += 1
                continue

            uf = (linha.get("uf") or "").strip().upper()[:2]
            municipio = (linha.get("municipio") or "").strip()
            if not uf or not municipio:
                ignorados += 1
                continue

            lote.append({
                "cnpj": cnpj,
                "razao_social": (linha.get("razao_social") or "").strip()[:200],
                "nome_fantasia": (linha.get("nome_fantasia") or "").strip()[:200] or None,
                "cnae_principal": (linha.get("cnae_principal") or "").strip()[:10] or None,
                "cnae_descricao": (linha.get("cnae_descricao") or "").strip()[:200] or None,
                "uf": uf,
                "municipio": municipio[:120],
                "porte": (linha.get("porte") or "").strip()[:30] or None,
                "situacao": (linha.get("situacao") or "").strip()[:40] or None,
                "telefone": (linha.get("telefone") or "").strip()[:40] or None,
                "email": (linha.get("email") or "").strip().lower()[:160] or None,
            })

            if len(lote) >= 2000:
                descarrega()

    descarrega()
    db.close()
    print(f"Inseridos/atualizados: {inseridos} | Ignorados: {ignorados}")


if __name__ == "__main__":
    main()