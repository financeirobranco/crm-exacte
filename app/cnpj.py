import re

import httpx

API = "https://brasilapi.com.br/api/cnpj/v1/{cnpj}"


def so_digitos(valor) -> str:
    return re.sub(r"\D", "", str(valor or ""))


def valida_cnpj(cnpj: str) -> bool:
    """Valida os dígitos verificadores do CNPJ."""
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


def formata_cnpj(cnpj: str) -> str:
    c = so_digitos(cnpj)
    if len(c) != 14:
        return c
    return f"{c[:2]}.{c[2:5]}.{c[5:8]}/{c[8:12]}-{c[12:]}"


def buscar(cnpj: str):
    """Retorna o JSON bruto da BrasilAPI ou None se não encontrado."""
    with httpx.Client(timeout=25.0) as cliente:
        resposta = cliente.get(API.format(cnpj=cnpj))
        if resposta.status_code == 404:
            return None
        resposta.raise_for_status()
        return resposta.json()


def normalizar(bruto: dict) -> dict:
    def txt(chave):
        valor = bruto.get(chave)
        if valor is None:
            return None
        valor = str(valor).strip()
        return valor or None

    def num(chave):
        try:
            return float(bruto.get(chave))
        except (TypeError, ValueError):
            return None

    partes = [
        txt("tipo_logradouro"), txt("logradouro"), txt("numero"),
        txt("complemento"), txt("bairro"),
    ]

    return {
        "cnpj": so_digitos(bruto.get("cnpj")),
        "razao_social": txt("razao_social"),
        "nome_fantasia": txt("nome_fantasia"),
        "natureza_juridica": txt("natureza_juridica"),
        "situacao_cadastral": txt("descricao_situacao_cadastral"),
        "data_situacao": txt("data_situacao_cadastral"),
        "data_abertura": txt("data_inicio_atividade"),
        "capital_social": num("capital_social"),
        "porte": txt("porte"),
        "simples": bruto.get("opcao_pelo_simples"),
        "mei": bruto.get("opcao_pelo_mei"),
        "cnae_principal": txt("cnae_fiscal"),
        "cnae_descricao": txt("cnae_fiscal_descricao"),
        "cnaes_secundarios": [
            {"codigo": str(c.get("codigo") or ""), "descricao": c.get("descricao")}
            for c in (bruto.get("cnaes_secundarios") or [])
        ],
        "endereco": ", ".join([p for p in partes if p]) or None,
        "cep": txt("cep"),
        "municipio": txt("municipio"),
        "uf": txt("uf"),
        "email": txt("email"),
        "telefones": [
            t for t in [txt("ddd_telefone_1"), txt("ddd_telefone_2")] if t
        ],
        "socios": [
            {
                "nome": s.get("nome_socio"),
                "qualificacao": s.get("qualificacao_socio"),
                "entrada": s.get("data_entrada_sociedade"),
            }
            for s in (bruto.get("qsa") or [])
        ],
    }