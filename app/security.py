"""Hash de senhas, criptografia de campos, sessão, CSRF e controle de acesso."""
import base64
import hashlib
import hmac
import os
import secrets
from functools import wraps

from cryptography.exceptions import InvalidKey
from cryptography.fernet import Fernet, MultiFernet
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
from flask import abort, current_app, g, redirect, request, session, url_for

SENHA_MIN, SENHA_MAX = 12, 128
SENHAS_COMUNS = {"123456789012", "senhasenha12", "password1234", "qwertyuiop12",
                 "medicina2027", "medicinaufu2027", "ufumedicina2027"}


# ---------- senhas (Argon2id, via biblioteca cryptography) ----------
def gerar_hash(senha: str) -> str:
    kdf = Argon2id(salt=os.urandom(16), length=32, iterations=3, lanes=4, memory_cost=65536)
    return kdf.derive_phc_encoded(senha.encode())


def conferir_senha(senha: str, hash_salvo: str) -> bool:
    try:
        Argon2id.verify_phc_encoded(senha.encode(), hash_salvo)
        return True
    except InvalidKey:
        return False


def validar_senha(senha: str, email: str = "") -> str | None:
    """Devolve a mensagem de erro, ou None se a senha for aceitável."""
    if not SENHA_MIN <= len(senha) <= SENHA_MAX:
        return f"A senha deve ter entre {SENHA_MIN} e {SENHA_MAX} caracteres."
    baixa = senha.lower()
    usuario = email.split("@")[0].lower()
    if baixa in SENHAS_COMUNS or len(set(senha)) < 5 or (len(usuario) >= 4 and usuario in baixa):
        return "Senha fraca: evite sequências, senhas comuns e o seu e-mail."
    return None


# ---------- criptografia em repouso ----------
def _fernet(chaves: list[str]) -> MultiFernet:
    return MultiFernet([Fernet(c) for c in chaves])


def cifrar(texto: str, chaves: list[str]) -> bytes:
    return _fernet(chaves).encrypt(texto.encode())


def decifrar(dado: bytes, chaves: list[str]) -> str:
    return _fernet(chaves).decrypt(dado).decode()


def indice_email(email: str, chave: str) -> str:
    """HMAC determinístico: permite buscar o e-mail sem guardá-lo em claro."""
    return hmac.new(chave.encode(), email.strip().lower().encode(), hashlib.sha256).hexdigest()


# ---------- CSRF ----------
def token_csrf() -> str:
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)
    return session["csrf"]


def exigir_csrf() -> None:
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return
    enviado = request.headers.get("X-CSRF-Token") or request.form.get("csrf_token", "")
    esperado = session.get("csrf", "")
    if not esperado or not hmac.compare_digest(enviado.encode(), esperado.encode()):
        abort(400, "Token CSRF ausente ou inválido. Recarregue a página.")


# ---------- autorização ----------
def login_obrigatorio(view):
    @wraps(view)
    def protegida(*args, **kwargs):
        if g.usuario is None:
            if request.path == "/":
                return redirect(url_for("auth.login"))
            abort(401, "Faça login para continuar.")
        return view(*args, **kwargs)
    return protegida


def admin_obrigatorio(view):
    @wraps(view)
    @login_obrigatorio
    def protegida(*args, **kwargs):
        if g.usuario["papel"] != "admin":
            abort(403, "Ação restrita a administradores.")
        return view(*args, **kwargs)
    return protegida
