"""ETL do dump público de CNPJ da Receita Federal.

Baixa os arquivos oficiais, filtra por UF e gera CSV para
scripts/importar_empresas.py.

Uso:
    # processa zips já baixados em ./dados/cnpj
    python scripts/etl_receita.py --dir ./dados/cnpj --uf CE --saida empresas_ce.csv

    # baixa automaticamente (competencia AAAA-MM)
    python scripts/etl_receita.py --baixar 2026-01 --uf CE --uf PR --saida empresas.csv

Formato de saída (cabeçalho obrigatório do importador):
cnpj,razao_social,nome_fantasia,cnae_principal,cnae_descricao,
uf,municipio,porte,situacao,telefone,email
"""

import argparse
import csv
import io
import os
import sqlite3
import sys
import zipfile
from pathlib import Path

BASE_DAV = (
    "https://arquivos.receitafederal.gov.br/public.php/dav/files/"
    "gn672Ad4CF8N6TK/Dados/Cadastros/CNPJ"
)

ESTABELECIMENTOS = [f"Estabelecimentos{i}.zip" for i in range(10)]
EMPRESAS = [f"Empresas{i}.zip" for i in range(10)]
CNAES = "Cnaes.zip"


def baixar(competencia: str, destino: Path):
    import httpx

    destino.mkdir(parents=True, exist_ok=True)
    arquivos = ESTABELECIMENTOS + EMPRESAS + [CNAES]

    with httpx.Client(timeout=600.0, follow_redirects=True) as cliente:
        for nome in arquivos:
            alvo = destino / nome
            if alvo.exists() and alvo.stat().st_size > 0:
                print(f"  {nome} já existe")
                continue

            url = f"{BASE_DAV}/{competencia}/{nome}"
            print(f"  baixando {nome}...")
            try:
                with cliente.stream("GET", url) as resposta:
                    resposta.raise_for_status()
                    with open(alvo, "wb") as saida:
                        for bloco in resposta.iter_bytes(1024 * 256):
                            saida.write(bloco)
            except Exception as erro:
                print(f"  FALHA {nome}: {erro}")
                if alvo.exists():
                    alvo.unlink()


def linha_zip(caminho: Path):
    """Itera linhas de um zip da Receita (latin-1, separador ';')."""
    with zipfile.ZipFile(caminho) as z:
        for nome in z.namelist():
            if not nome.lower().endswith(".csv"):
                continue
            with z.open(nome) as bruto:
                texto = io.TextIOWrapper(bruto, encoding="latin-1", newline="")
                for linha in texto:
                    yield linha.rstrip("\n").split(";")


def montar_estagio(dir_dados: Path, ufs: set, banco: Path):
    if banco.exists():
        banco.unlink()

    con = sqlite3.connect(banco)
    con.execute("PRAGMA journal_mode=OFF")
    con.execute("PRAGMA synchronous=OFF")
    con.execute("""
        CREATE TABLE estab (
            cnpj_basico TEXT, cnpj TEXT, nome_fantasia TEXT,
            situacao TEXT, cnae TEXT, uf TEXT, municipio TEXT,
            telefone TEXT, email TEXT, data_inicio TEXT
        )
    """)
    con.execute("""
        CREATE TABLE empresa (
            cnpj_basico TEXT PRIMARY KEY, razao_social TEXT,
            porte TEXT, capital REAL
        )
    """)
    con.execute("CREATE TABLE cnae (codigo TEXT PRIMARY KEY, descricao TEXT)")

    # 1. CNAEs
    caminho_cnae = dir_dados / CNAES
    if caminho_cnae.exists():
        for campos in linha_zip(caminho_cnae):
            if len(campos) >= 2:
                con.execute("INSERT OR IGNORE INTO cnae VALUES (?, ?)",
                            (campos[0].strip(), campos[1].strip()))
        print(f"  CNAEs: {con.execute('SELECT COUNT(*) FROM cnae').fetchone()[0]}")

    # 2. Estabelecimentos filtrados por UF
    total_estab = 0
    for nome in ESTABELECIMENTOS:
        caminho = dir_dados / nome
        if not caminho.exists():
            continue
        print(f"  processando {nome}...")
        lote = []
        for campos in linha_zip(caminho):
            if len(campos) < 28:
                continue
            uf = campos[19].strip().upper()
            if uf not in ufs:
                continue

            cnpj_basico = campos[0].strip()
            cnpj = cnpj_basico + campos[1].strip() + campos[2].strip()
            lote.append((
                cnpj_basico,
                cnpj,
                campos[4].strip() or None,                 # nome_fantasia
                campos[5].strip() or None,                 # situacao
                campos[11].strip() or None,                # cnae principal
                uf,
                campos[17].strip() or None,                # municipio
                (campos[21] or "").strip() or None,        # ddd+telefone1
                (campos[27] or "").strip().lower() or None,  # email
                campos[10].strip() or None,                # data inicio
            ))

            if len(lote) >= 5000:
                con.executemany("INSERT INTO estab VALUES (?,?,?,?,?,?,?,?,?,?)", lote)
                total_estab += len(lote)
                lote = []

        if lote:
            con.executemany("INSERT INTO estab VALUES (?,?,?,?,?,?,?,?,?,?)", lote)
            total_estab += len(lote)

    print(f"  estabelecimentos no filtro: {total_estab}")

    # 3. Empresas (só as que apareceram no filtro)
    print("  coletando cnpj_basico distintos...")
    bases = {r[0] for r in con.execute("SELECT DISTINCT cnpj_basico FROM estab")}
    print(f"  empresas a buscar: {len(bases)}")

    for nome in EMPRESAS:
        caminho = dir_dados / nome
        if not caminho.exists():
            continue
        print(f"  processando {nome}...")
        lote = []
        for campos in linha_zip(caminho):
            if len(campos) < 7:
                continue
            base = campos[0].strip()
            if base not in bases:
                continue
            try:
                capital = float((campos[4] or "0").replace(",", "."))
            except ValueError:
                capital = 0.0
            lote.append((base, campos[1].strip(), campos[5].strip() or None, capital))

            if len(lote) >= 5000:
                con.executemany(
                    "INSERT OR REPLACE INTO empresa VALUES (?,?,?,?)", lote)
                lote = []
        if lote:
            con.executemany("INSERT OR REPLACE INTO empresa VALUES (?,?,?,?)", lote)

    con.execute("CREATE INDEX ix_estab_base ON estab(cnpj_basico)")
    con.commit()
    print(f"  empresas carregadas: {con.execute('SELECT COUNT(*) FROM empresa').fetchone()[0]}")
    return con


def exportar(con, saida: Path):
    consulta = """
        SELECT e.cnpj, m.razao_social, e.nome_fantasia, e.cnae,
               c.descricao, e.uf, e.municipio, m.porte, e.situacao,
               e.telefone, e.email
        FROM estab e
        JOIN empresa m ON m.cnpj_basico = e.cnpj_basico
        LEFT JOIN cnae c ON c.codigo = e.cnae
    """

    total = 0
    with open(saida, "w", newline="", encoding="utf-8") as arquivo:
        escritor = csv.writer(arquivo)
        escritor.writerow([
            "cnpj", "razao_social", "nome_fantasia", "cnae_principal",
            "cnae_descricao", "uf", "municipio", "porte", "situacao",
            "telefone", "email",
        ])
        for linha in con.execute(consulta):
            if not linha[3] or not linha[1]:
                continue
            escritor.writerow(linha)
            total += 1
            if total % 50000 == 0:
                print(f"  {total} linhas...")

    print(f"  CSV gerado: {saida} ({total} linhas)")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--dir", default="./dados/cnpj")
    p.add_argument("--baixar", help="Competência AAAA-MM para download")
    p.add_argument("--uf", action="append", required=True)
    p.add_argument("--saida", default="empresas.csv")
    p.add_argument("--estagio", default="./dados/estagio.db")
    args = p.parse_args()

    dir_dados = Path(args.dir)
    ufs = {u.strip().upper() for u in args.uf}

    if args.baixar:
        print(f"Baixando competência {args.baixar}...")
        baixar(args.baixar, dir_dados)

    if not dir_dados.exists():
        print(f"Diretório não encontrado: {dir_dados}")
        sys.exit(1)

    print(f"Processando UFs: {', '.join(sorted(ufs))}")
    con = montar_estagio(dir_dados, ufs, Path(args.estagio))
    exportar(con, Path(args.saida))
    con.close()
    print("Concluído.")


if __name__ == "__main__":
    main()