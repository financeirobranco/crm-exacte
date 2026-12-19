"""Adiciona as colunas novas na tabela leads, sem apagar dados."""

import os

from sqlalchemy import create_engine, inspect, text


COLUNAS = [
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
]


def main():
    url = os.getenv("DATABASE_URL", "sqlite:///./crm.db")
    alvo = url.split("@")[-1] if "@" in url else url
    print("Banco:", alvo)

    engine = create_engine(url)
    insp = inspect(engine)

    if "leads" not in insp.get_table_names():
        print("Tabela 'leads' nao existe. Suba o app uma vez para o create_all criar.")
        return

    existentes = {c["name"] for c in insp.get_columns("leads")}
    adicionadas = 0

    with engine.begin() as conn:
        for nome, tipo in COLUNAS:
            if nome in existentes:
                print("ok    " + nome)
                continue
            conn.execute(text("ALTER TABLE leads ADD COLUMN " + nome + " " + tipo))
            print("add   " + nome)
            adicionadas += 1

        conn.execute(
            text("CREATE UNIQUE INDEX IF NOT EXISTS ix_leads_documento ON leads (documento)")
        )

    print("")
    print("Colunas adicionadas: " + str(adicionadas))
    print("Pronto.")


if __name__ == "__main__":
    main()