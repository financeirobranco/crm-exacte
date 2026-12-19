import os

import bcrypt
from fastapi import Request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

SECRET_KEY = os.getenv("SECRET_KEY", "dev-troque-esta-chave-antes-de-subir")
COOKIE_NOME = "exacte_sessao"
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"
MAX_IDADE_SEGUNDOS = 60 * 60 * 24 * 30

_serializer = URLSafeTimedSerializer(SECRET_KEY, salt="sessao-exacte")


def hash_senha(senha: str) -> str:
    return bcrypt.hashpw(senha.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verificar_senha(senha: str, hash_armazenado: str) -> bool:
    try:
        return bcrypt.checkpw(senha.encode("utf-8"), hash_armazenado.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def gerar_token(usuario_id: str) -> str:
    return _serializer.dumps({"uid": usuario_id})


def ler_token(token: str):
    try:
        return _serializer.loads(token, max_age=MAX_IDADE_SEGUNDOS).get("uid")
    except (BadSignature, SignatureExpired):
        return None


def ler_uid(request: Request):
    token = request.cookies.get(COOKIE_NOME)
    return ler_token(token) if token else None