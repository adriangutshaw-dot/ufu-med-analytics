"""Configuração carregada somente de variáveis de ambiente."""
import os
from datetime import timedelta
from pathlib import Path

from cryptography.fernet import Fernet
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent


def _obrigatoria(nome: str) -> str:
    valor = os.getenv(nome, "").strip()
    if not valor:
        raise RuntimeError(f"Variável de ambiente obrigatória ausente: {nome}")
    return valor


def _caminho(nome: str, padrao: str) -> Path:
    p = Path(os.getenv(nome) or padrao)
    return p if p.is_absolute() else BASE_DIR / p


def carregar_config() -> dict:
    load_dotenv(BASE_DIR / ".env")  # não sobrescreve variáveis já definidas
    secret = _obrigatoria("SECRET_KEY")
    indice = _obrigatoria("EMAIL_INDEX_KEY")
    if len(secret) < 32 or len(indice) < 32:
        raise RuntimeError("SECRET_KEY e EMAIL_INDEX_KEY precisam de 32+ caracteres")

    # Aceita várias chaves separadas por vírgula (a primeira cifra) para rotação.
    chaves = [c.strip() for c in _obrigatoria("FIELD_ENCRYPTION_KEY").split(",") if c.strip()]
    for chave in chaves:
        Fernet(chave)  # falha cedo se a chave for inválida

    convite = os.getenv("CODIGO_CONVITE", "").strip()  # vazio = cadastro desligado
    if convite and len(convite) < 8:
        raise RuntimeError("CODIGO_CONVITE precisa de 8+ caracteres")

    producao = os.getenv("APP_ENV", "production").lower() != "development"
    return {
        "SECRET_KEY": secret,
        "CODIGO_CONVITE": convite,
        "EMAIL_INDEX_KEY": indice,
        "FIELD_ENCRYPTION_KEYS": chaves,
        "DATABASE_PATH": _caminho("DATABASE_PATH", "instance/ufu.db"),
        "UPLOAD_DIR": _caminho("UPLOAD_DIR", "instance/uploads"),
        "PROVAS_DIR": _caminho("PROVAS_DIR", "provas"),
        "INDEX_HTML": BASE_DIR / "index.html",
        "MAX_CONTENT_LENGTH": int(os.getenv("MAX_UPLOAD_MB", "25")) * 1024 * 1024,
        "TRUST_PROXY": os.getenv("TRUST_PROXY", "0") == "1",
        "SESSION_COOKIE_NAME": "ufu_sessao",
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "SESSION_COOKIE_SECURE": producao,
        "PERMANENT_SESSION_LIFETIME": timedelta(hours=12),
    }
