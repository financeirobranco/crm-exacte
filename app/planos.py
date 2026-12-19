"""Definição única dos planos. Tudo que é derivado é calculado aqui."""

PLANOS = {
    "mensal": {
        "nome": "Mensal",
        "valor": 30.0,
        "meses": 1,
        "por_mes": 30.0,
        "desconto": 0,
        "destaque": False,
        "recursos": [
            "1 usuário",
            "Captação por CNPJ ilimitada",
            "Prospecção por UF e cidade",
            "Kanban de vendas",
        ],
    },
    "semestral": {
        "nome": "Semestral",
        "valor": 150.0,
        "meses": 6,
        "por_mes": 25.0,
        "desconto": 17,
        "destaque": False,
        "recursos": [
            "3 usuários",
            "Tudo do plano mensal",
            "Pré-validação em kanban",
            "Histórico de atividades completo",
        ],
    },
    "anual": {
        "nome": "Anual",
        "valor": 270.0,
        "meses": 12,
        "por_mes": 22.5,
        "desconto": 25,
        "destaque": True,
        "recursos": [
            "Usuários ilimitados",
            "Tudo dos planos anteriores",
            "Painel admin e gestão de assinaturas",
            "Suporte prioritário",
        ],
    },
}

TRIAL_DIAS = 7


def valor_mensalizado(plano: str) -> float:
    """Receita mensal equivalente do plano. Base do MRR."""
    return PLANOS.get(plano, {}).get("por_mes", 0.0)


def proximo_vencimento(inicio, plano: str):
    from datetime import timedelta

    meses = PLANOS.get(plano, {}).get("meses", 1)
    return inicio + timedelta(days=30 * meses)