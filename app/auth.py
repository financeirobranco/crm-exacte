import os
import secrets

from fastapi import HTTPException, Request, status

SECRET = os.getenv("SECRET_KEY", secrets.token_urlsafe(32))
ADMIN_USER = os.getenv("ADMIN_USER", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin123")

COOKIE_NAME = "crm_session"


def autenticar(usuario: str, senha: str) -> bool:
    return secrets.compare_digest(usuario, ADMIN_USER) and secrets.compare_digest(
        senha, ADMIN_PASSWORD
    )


def sessao_valida(request: Request) -> bool:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return False
    return secrets.compare_digest(token, criar_token())


def exigir_login(request: Request) -> None:
    if not sessao_valida(request):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Não autenticado")


def criar_token() -> str:
    return f"{ADMIN_USER}:{SECRET}"
