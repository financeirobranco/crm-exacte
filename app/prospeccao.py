"""Fontes reais de dados para prospeccao.

Provedores:
- minhareceita : API publica gratuita, sem chave, espelho do dump da Receita
- local        : tabela `empresas`, alimentada por scripts/etl_receita.py
- apify        : API do Apify, sob demanda (requer token)

Regra absoluta: nenhum dado e inventado. Sem resultado, retorna lista
vazia com o motivo em `aviso`.
"""

import os
import re
import time
import unicodedata
from dataclasses import dataclass, field

import httpx
from sqlalchemy import or_


class ErroProspeccao(Exception):
    """Falha ao consultar um provedor externo."""


@dataclass
class Filtros:
    uf: str
    cidade: str | None = None
    cidade_ibge: str | None = None
    cnae: str | None = None
    porte: str | None = None
    quantidade: int = 10
    apenas_ativas: bool = True


@dataclass
class Resultado:
    empresas: list = field(default_factory=list)
    fonte: str | None = None
    aviso: str | None = None
    total_catalogo: int = 0
    ufs_carregadas: list = field(default_factory=list)


def so_digitos(valor) -> str:
    return re.sub(r"\D", "", str(valor or ""))


def normaliza_texto(valor) -> str:
    """Remove acento, caixa e espaco duplo."""
    if not valor:
        return ""
    texto = unicodedata.normalize("NFKD", str(valor))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return " ".join(texto.upper().split())


def valida_cnpj(cnpj: str) -> bool:
    """Digitos verificadores do CNPJ."""
    if len(cnpj) != 14 or len(set(cnpj)) == 1:
        return False

    pesos_1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    pesos_2 = [6] + pesos_1

    def digito(base, pesos):
        soma = sum(int(d) * p for d, p in zip(base, pesos))
        resto = soma % 11
        return 0 if resto < 2 else 11 - resto

    d1 = digito(cnpj[:12], pesos_1)
    d2 = digito(cnpj[:12] + str(d1), pesos_2)
    return cnpj[-2:] == f"{d1}{d2}"


# ------------------------------------------------------- codigo IBGE

_cache_ibge: dict = {}


def codigo_ibge(uf: str, cidade: str) -> str | None:
    """Resolve o codigo IBGE de 7 digitos a partir do nome da cidade.

    O minhaReceita exige codigo de municipio, nao nome. Quando o
    frontend nao manda o codigo, resolvemos aqui pelo IBGE.
    """
    uf = (uf or "").strip().upper()
    alvo = normaliza_texto(cidade)
    if not uf or not alvo:
        return None

    if uf not in _cache_ibge:
        try:
            with httpx.Client(timeout=25.0) as cliente:
                resposta = cliente.get(
                    "https://servicodados.ibge.gov.br/api/v1/"
                    f"localidades/estados/{uf}/municipios"
                )
                resposta.raise_for_status()
                _cache_ibge[uf] = resposta.json()
        except Exception:
            return None

    for municipio in _cache_ibge.get(uf) or []:
        if normaliza_texto(municipio.get("nome")) == alvo:
            return str(municipio.get("id"))

    return None


# ------------------------------------------------------- minhaReceita

def _normalizar_minhareceita(item: dict) -> dict | None:
    if not isinstance(item, dict):
        return None

    cnpj = so_digitos(item.get("cnpj"))
    if len(cnpj) != 14 or not valida_cnpj(cnpj):
        return None

    telefone = (
        (item.get("ddd_telefone_1") or "").strip()
        or (item.get("ddd_telefone_2") or "").strip()
        or None
    )

    cnae = item.get("cnae_fiscal")

    return {
        "cnpj": cnpj,
        "razao_social": item.get("razao_social"),
        "nome_fantasia": item.get("nome_fantasia"),
        "municipio": item.get("municipio"),
        "uf": (item.get("uf") or "").strip().upper()[:2] or None,
        "cnae_principal": str(cnae) if cnae else None,
        "cnae_descricao": item.get("cnae_fiscal_descricao"),
        "porte": item.get("porte"),
        "situacao": item.get("descricao_situacao_cadastral"),
        "telefone": telefone,
        "email": (item.get("email") or "").strip().lower() or None,
    }


def consultar_minhareceita(filtros: Filtros) -> Resultado:
    base = os.getenv("MINHARECEITA_URL", "https://minhareceita.org").rstrip("/")

    uf = (filtros.uf or "").strip().upper()
    if len(uf) != 2:
        return Resultado(empresas=[], aviso="UF invalida.")

    limite = max(1, min(filtros.quantidade, 1024))
    params = {"uf": uf.lower(), "limit": limite}

    cnae = so_digitos(filtros.cnae)
    if cnae:
        params["cnae"] = cnae

    if filtros.cidade_ibge:
        params["municipio"] = so_digitos(filtros.cidade_ibge)
    elif filtros.cidade:
        codigo = codigo_ibge(uf, filtros.cidade)
        if not codigo:
            return Resultado(
                empresas=[],
                aviso=(
                    f"Nao consegui o codigo IBGE de {filtros.cidade}/{uf}. "
                    "Selecione a cidade na lista em vez de digitar."
                ),
            )
        params["municipio"] = codigo

    headers = {"User-Agent": "ExacteCRM/1.0", "Accept": "application/json"}

    try:
        with httpx.Client(timeout=60.0, headers=headers) as cliente:
            dados = None
            job = None

            for _ in range(15):
                if job:
                    resposta = cliente.get(f"{base}/", params={"job": job})
                else:
                    resposta = cliente.get(f"{base}/", params=params)

                if resposta.status_code == 400:
                    raise ErroProspeccao(
                        "Parametros recusados pela API (filtro, limit ou "
                        f"cursor invalido). Enviado: {params}"
                    )

                if resposta.status_code == 409:
                    raise ErroProspeccao(
                        "Os dados foram atualizados durante a busca. "
                        "Tente novamente."
                    )

                if resposta.status_code == 410:
                    raise ErroProspeccao(
                        "O resultado da busca expirou. Tente novamente."
                    )

                if resposta.status_code == 202:
                    corpo = resposta.json() or {}
                    job = corpo.get("job") or job
                    if not job:
                        raise ErroProspeccao(
                            "A API enfileirou a busca mas nao devolveu token."
                        )
                    espera = resposta.headers.get("Retry-After", "2")
                    try:
                        espera = float(espera)
                    except (TypeError, ValueError):
                        espera = 2.0
                    time.sleep(min(max(espera, 1.0), 5.0))
                    continue

                if resposta.status_code >= 400:
                    raise ErroProspeccao(
                        f"minhaReceita respondeu {resposta.status_code}: "
                        f"{resposta.text[:200]}"
                    )

                dados = resposta.json() or {}
                break

            if dados is None:
                raise ErroProspeccao(
                    "A busca ficou na fila do minhaReceita e nao terminou a "
                    "tempo. Tente com menos resultados."
                )
    except ErroProspeccao:
        raise
    except httpx.HTTPError as erro:
        raise ErroProspeccao(f"Falha de rede ao consultar minhaReceita: {erro}")
    except Exception as erro:
        raise ErroProspeccao(f"Falha inesperada no minhaReceita: {erro}")

    itens = dados.get("data") or []
    normalizados = [n for n in (_normalizar_minhareceita(i) for i in itens) if n]

    if filtros.apenas_ativas:
        ativos = [
            e for e in normalizados
            if normaliza_texto(e.get("situacao") or "").startswith("ATIVA")
        ]
        if ativos:
            normalizados = ativos

    if not normalizados:
        return Resultado(
            empresas=[],
            fonte="minhareceita",
            aviso=(
                "O minhaReceita respondeu, mas nenhuma empresa passou na "
                "validacao de CNPJ ou no filtro de situacao."
            ),
        )

    return Resultado(
        empresas=normalizados,
        fonte=f"minhaReceita ({len(normalizados)} retornadas)",
        total_catalogo=len(normalizados),
    )


# ------------------------------------------------------------- local

def _empresa_para_dict(e) -> dict:
    return {
        "cnpj": e.cnpj,
        "razao_social": e.razao_social,
        "nome_fantasia": e.nome_fantasia,
        "municipio": e.municipio,
        "uf": e.uf,
        "cnae_principal": e.cnae_principal,
        "cnae_descricao": e.cnae_descricao,
        "porte": e.porte,
        "situacao": e.situacao,
        "telefone": e.telefone,
        "email": e.email,
    }


def consultar_local(db, filtros: Filtros) -> Resultado:
    from . import models

    uf = filtros.uf.strip().upper()

    ufs_carregadas = [
        r[0] for r in
        db.query(models.Empresa.uf).distinct().order_by(models.Empresa.uf).all()
    ]

    if not ufs_carregadas:
        return Resultado(
            empresas=[],
            fonte=None,
            aviso="O catalogo local esta vazio.",
            ufs_carregadas=[],
        )

    consulta = db.query(models.Empresa).filter(models.Empresa.uf == uf)

    if filtros.cidade:
        alvo = normaliza_texto(filtros.cidade)
        consulta = consulta.filter(
            or_(
                models.Empresa.municipio_norm.like(f"%{alvo}%"),
                models.Empresa.municipio.ilike(f"%{filtros.cidade.strip()}%"),
            )
        )

    cnae = so_digitos(filtros.cnae)
    if cnae:
        consulta = consulta.filter(
            models.Empresa.cnae_principal.like(f"{cnae}%")
        )

    if filtros.porte:
        consulta = consulta.filter(
            models.Empresa.porte.ilike(f"%{filtros.porte.strip()}%")
        )

    if filtros.apenas_ativas:
        consulta = consulta.filter(models.Empresa.situacao.ilike("%ATIVA%"))

    total = consulta.count()

    if total == 0:
        if uf not in ufs_carregadas:
            motivo = (
                f"A UF {uf} nao esta carregada. UFs disponiveis: "
                f"{', '.join(ufs_carregadas)}."
            )
        else:
            motivo = "Base local sem resultado para estes filtros."

        return Resultado(
            empresas=[],
            fonte=None,
            aviso=motivo,
            ufs_carregadas=ufs_carregadas,
        )

    limite = max(1, min(filtros.quantidade, 500))
    empresas = (
        consulta.order_by(models.Empresa.razao_social).limit(limite).all()
    )

    return Resultado(
        empresas=[_empresa_para_dict(e) for e in empresas],
        fonte=f"base local ({total} registros no filtro)",
        total_catalogo=total,
        ufs_carregadas=ufs_carregadas,
    )


# ------------------------------------------------------------- apify

def _primeiro(dicionario: dict, *chaves):
    for chave in chaves:
        valor = dicionario.get(chave)
        if valor not in (None, "", []):
            return valor
    return None


def _normalizar_apify(item: dict) -> dict | None:
    if not isinstance(item, dict):
        return None

    cnpj = so_digitos(
        _primeiro(item, "cnpj", "CNPJ", "cnpj_completo", "numero_cnpj")
    )
    if len(cnpj) != 14 or not valida_cnpj(cnpj):
        return None

    uf = _primeiro(item, "uf", "UF", "estado", "state")
    municipio = _primeiro(item, "municipio", "city", "cidade", "nome_cidade")

    return {
        "cnpj": cnpj,
        "razao_social": _primeiro(
            item, "razao_social", "razaoSocial", "nome", "company_name", "title"
        ),
        "nome_fantasia": _primeiro(
            item, "nome_fantasia", "nomeFantasia", "fantasia"
        ),
        "municipio": municipio,
        "uf": (str(uf)[:2].upper() if uf else None),
        "cnae_principal": so_digitos(
            _primeiro(item, "cnae", "cnae_principal", "cnae_fiscal",
                      "atividade_principal", "main_cnae")
        ) or None,
        "cnae_descricao": _primeiro(
            item, "cnae_descricao", "cnae_description", "atividade_descricao"
        ),
        "porte": _primeiro(item, "porte", "size", "company_size"),
        "situacao": _primeiro(item, "situacao", "situacao_cadastral", "status"),
        "telefone": _primeiro(item, "telefone", "phone", "ddd_telefone_1"),
        "email": _primeiro(item, "email", "E-mail", "correio_eletronico"),
    }


def consultar_apify(filtros: Filtros) -> Resultado:
    token = os.getenv("APIFY_TOKEN", "").strip()
    if not token:
        return Resultado(empresas=[], aviso="APIFY_TOKEN nao configurado.")

    actor = os.getenv(
        "APIFY_ACTOR", "epicscrapers/brazil-cnpj-scraper"
    ).strip()

    payload = {
        "uf": [filtros.uf.strip().upper()],
        "limit": max(1, min(filtros.quantidade, 500)),
    }

    cnae = so_digitos(filtros.cnae)
    if cnae:
        payload["cnae"] = cnae

    if filtros.cidade_ibge:
        payload["municipio"] = so_digitos(filtros.cidade_ibge)
    elif filtros.cidade:
        payload["municipio"] = normaliza_texto(filtros.cidade)

    if filtros.porte:
        payload["porte"] = filtros.porte.strip()

    if filtros.apenas_ativas:
        payload["onlyActive"] = True

    url = (
        "https://api.apify.com/v2/acts/"
        + actor.replace("/", "~")
        + "/run-sync-get-dataset-items"
    )

    try:
        with httpx.Client(timeout=180.0) as cliente:
            resposta = cliente.post(url, params={"token": token}, json=payload)
            if resposta.status_code == 401:
                raise ErroProspeccao("APIFY_TOKEN invalido ou expirado.")
            if resposta.status_code == 429:
                raise ErroProspeccao("Limite de uso do Apify atingido.")
            resposta.raise_for_status()
            itens = resposta.json()
    except ErroProspeccao:
        raise
    except httpx.HTTPError as erro:
        raise ErroProspeccao(f"Falha ao consultar o Apify: {erro}")

    if not isinstance(itens, list):
        raise ErroProspeccao("Resposta inesperada do Apify (esperado list).")

    normalizados = [n for n in (_normalizar_apify(i) for i in itens) if n]

    if not normalizados:
        return Resultado(
            empresas=[],
            fonte="apify",
            aviso="O Apify respondeu sem empresas validas.",
        )

    return Resultado(
        empresas=normalizados,
        fonte=f"apify ({actor})",
        total_catalogo=len(normalizados),
    )


# ----------------------------------------------------------- fachada

PROVEDORES = {
    "minhareceita": consultar_minhareceita,
    "local": consultar_local,
    "apify": consultar_apify,
}


def buscar(db, filtros: Filtros) -> Resultado:
    """Percorre os provedores na ordem configurada ate obter resultado."""
    ordem = os.getenv("PROSPECCAO_PROVEDORES", "minhareceita,local")
    nomes = [n.strip() for n in ordem.split(",") if n.strip() in PROVEDORES]

    if not nomes:
        return Resultado(
            empresas=[],
            aviso=(
                "PROSPECCAO_PROVEDORES mal configurado. "
                "Use 'minhareceita,local'."
            ),
        )

    avisos = []
    ufs_carregadas = []

    for nome in nomes:
        try:
            if nome == "minhareceita":
                resultado = consultar_minhareceita(filtros)
            elif nome == "local":
                resultado = consultar_local(db, filtros)
            else:
                resultado = consultar_apify(filtros)
        except ErroProspeccao as erro:
            avisos.append(f"{nome}: {erro}")
            continue

        if resultado.ufs_carregadas:
            ufs_carregadas = resultado.ufs_carregadas

        if resultado.empresas:
            resultado.aviso = None
            return resultado

        if resultado.aviso:
            avisos.append(f"{nome}: {resultado.aviso}")

    return Resultado(
        empresas=[],
        aviso=" | ".join(avisos) or "Nenhuma fonte devolveu resultados.",
        ufs_carregadas=ufs_carregadas,
    )