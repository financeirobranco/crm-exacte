"""Script para limpar todas as tabelas do banco configurado em DATABASE_URL."""

import os
import sys

from sqlalchemy import create_engine

# Importa os modelos para registrar os metadados no Base
from app.database import Base
from app import models  # noqa: F401


def main():
    url = os.getenv("DATABASE_URL", "").strip()

    if not url:
        print("ERRO: variavel DATABASE_URL nao definida.")
        print("Defina antes de rodar, por exemplo:")
        print("  $env:DATABASE_URL='postgresql://...'")
        sys.exit(1)

    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)

    host = url.split("@")[-1] if "@" in url else url
    print("Conectando em: " + host)
    print("ATENCAO: todas as tabelas do schema public serao apagadas.")

    confirmacao = input("Digite APAGAR para confirmar: ").strip()
    if confirmacao != "APAGAR":
        print("Cancelado.")
        return

    engine = create_engine(url)
    Base.metadata.drop_all(bind=engine)
    print("Tabelas removidas.")
    Base.metadata.create_all(bind=engine)
    print("Estrutura recriada vazia.")
    print("Pronto.")


if __name__ == "__main__":
    main()