"""Contas locais e sessões revogáveis."""
import hashlib
import os
import secrets
import time
from contextlib import closing
from getpass import getpass
from sqlite3 import IntegrityError
from threading import Lock

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.storage import database

HASHER = PasswordHasher()
DUMMY_HASH = HASHER.hash(secrets.token_urlsafe(32))
SESSION_SECONDS = 8 * 60 * 60
BEARER = HTTPBearer(auto_error=False)
LOGIN_LOCK = Lock()
RECENT_ATTEMPTS = []
LOGIN_WINDOW = 60
LOGIN_LIMIT = 20


def initialize_auth():
    with database() as conn, closing(conn.cursor()) as cursor:
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS usuarios (
                email TEXT PRIMARY KEY, senha_hash TEXT NOT NULL
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS sessoes (
                token_hash TEXT PRIMARY KEY, email TEXT NOT NULL, expira INTEGER NOT NULL
            )
        """)


def normalize_email(email):
    return email.strip().casefold()


def create_user(email, password):
    email = normalize_email(email)
    local, separator, domain = email.partition("@")
    if not (separator and local and domain) or "@" in domain or any(c.isspace() for c in email) or len(email) > 254:
        raise ValueError("Informe um e-mail válido.")
    if not 12 <= len(password) <= 256:
        raise ValueError("A senha deve ter de 12 a 256 caracteres.")
    try:
        with database() as conn:
            conn.execute("INSERT INTO usuarios VALUES (?, ?)", (email, HASHER.hash(password)))
    except IntegrityError:
        raise ValueError("Já existe uma conta com esse e-mail.") from None


def initialize_demo_account():
    """Cria a conta de demonstração quando o banco hospedado é novo."""
    email = os.getenv("SOCIAL_INSIGHTS_DEMO_EMAIL")
    password = os.getenv("SOCIAL_INSIGHTS_DEMO_PASSWORD")
    if email is None and password is None:
        return
    if not email or not password:
        raise RuntimeError("Configure o e-mail e a senha da conta de demonstração.")
    with database() as conn:
        exists = conn.execute(
            "SELECT 1 FROM usuarios WHERE email = ?", (normalize_email(email),)
        ).fetchone()
    if exists is None:
        create_user(email, password)


def token_digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def sign_in(email, password):
    with LOGIN_LOCK:
        now = time.monotonic()
        RECENT_ATTEMPTS[:] = [attempt for attempt in RECENT_ATTEMPTS if now - attempt < LOGIN_WINDOW]
        if len(RECENT_ATTEMPTS) >= LOGIN_LIMIT:
            raise HTTPException(429, "Muitas tentativas. Aguarde um minuto.")
        RECENT_ATTEMPTS.append(now)

    email = normalize_email(email)
    with database() as conn:
        user = conn.execute("SELECT senha_hash FROM usuarios WHERE email = ?", (email,)).fetchone()
    try:
        HASHER.verify(user["senha_hash"] if user else DUMMY_HASH, password)
    except VerifyMismatchError:
        raise HTTPException(401, "E-mail ou senha inválidos.") from None
    if user is None:
        raise HTTPException(401, "E-mail ou senha inválidos.")

    token = secrets.token_urlsafe(32)
    now = int(time.time())
    with database() as conn:
        conn.execute("DELETE FROM sessoes WHERE expira <= ?", (now,))
        conn.execute("INSERT INTO sessoes VALUES (?, ?, ?)", (token_digest(token), email, now + SESSION_SECONDS))
    return {"token": token, "email": email}


def require_session(credentials: HTTPAuthorizationCredentials | None = Depends(BEARER)):
    if credentials is not None:
        digest = token_digest(credentials.credentials)
        with database() as conn:
            session = conn.execute(
                "SELECT token_hash FROM sessoes WHERE token_hash = ? AND expira > ?",
                (digest, int(time.time())),
            ).fetchone()
        if session is not None:
            return digest
    raise HTTPException(401, "Entre para acessar o painel.", headers={"WWW-Authenticate": "Bearer"})


def sign_out(digest):
    with database() as conn:
        conn.execute("DELETE FROM sessoes WHERE token_hash = ?", (digest,))


def main():
    email = input("E-mail: ")
    password = getpass("Senha (mínimo de 12 caracteres): ")
    if password != getpass("Confirme a senha: "):
        raise SystemExit("As senhas são diferentes.")
    initialize_auth()
    try:
        create_user(email, password)
    except ValueError as error:
        raise SystemExit(str(error)) from None
    print("Conta criada.")


if __name__ == "__main__":
    main()
