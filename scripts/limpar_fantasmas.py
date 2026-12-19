"""Lista leads com CNPJ reprovado no dígito verificador.

Uso:
    python scripts/limpar_fantasmas.py             # apenas lista
    python scripts/limpar_fantasmas.py --confirmar # apaga
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import cnpj as servico_cnpj
from app.database import SessionLocal
from app.models import Lead


def main():
    confirmar = "--confirmar" in sys.argv[1:]

    db = SessionLocal()
    suspeitos = []

    for lead in db.query(Lead).all():
        numero = servico_cnpj.so_digitos(lead.documento or "")
        if len(numero) == 14 and not servico_cnpj.valida_cnpj(numero):
            suspeitos.append(lead)

    if not suspeitos:
        print("Nenhum lead com CNPJ invalido.")
        db.close()
        return

    print(f"Leads com CNPJ invalido: {len(suspeitos)}\n")
    for lead in suspeitos:
        etapa = lead.pre_etapa.value if lead.pre_etapa else lead.etapa.value
        print(f"  {lead.documento}  {lead.razao_social or lead.nome}")
        print(f"    origem: {lead.origem} | etapa: {etapa}")

    if not confirmar:
        print("\nNada foi apagado. Rode com --confirmar para remover.")
        db.close()
        return

    for lead in suspeitos:
        db.delete(lead)

    db.commit()
    print(f"\n{len(suspeitos)} lead(s) apagados.")
    db.close()


if __name__ == "__main__":
    main()