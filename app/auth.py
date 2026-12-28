"""Login e logout com sessão em cookie assinado."""
import logging
import time
from collections import defaultdict, deque

from flask import (Blueprint, current_app, g, redirect, render_template, request,
                   session, url_for)

from .db import get_db
from .models import Usuarios
from .security import SENHA_MAX, conferir_senha, gerar_hash, token_csrf

bp = Blueprint("auth", __name__)
log = logging.getLogger("ufu.auth")

# Hash usado quando o e-mail não existe, para o tempo de resposta ser parecido.
_HASH_FALSO = gerar_hash("usuario-inexistente")
# Limite por IP, em memória (vale por processo).
_tentativas: dict[str, deque] = defaultdict(deque)
JANELA_SEG, MAX_POR_IP = 300, 20


def _excedeu_limite(ip: str) -> bool:
    agora, fila = time.monotonic(), _tentativas[ip]
    while fila and agora - fila[0] > JANELA_SEG:
        fila.popleft()
    if len(fila) >= MAX_POR_IP:
        return True
    fila.append(agora)
    return False


@bp.before_app_request
def carregar_usuario():
    g.usuario = None
    if uid := session.get("uid"):
        usuario = Usuarios.por_id(get_db(), uid)
        if usuario and usuario["versao_sessao"] == session.get("v"):
            g.usuario = usuario
        else:
            session.clear()


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.usuario is not None:
        return redirect(url_for("main.inicio"))
    erro, status = None, 200
    if request.method == "POST":
        if _excedeu_limite(request.remote_addr or "?"):
            erro, status = "Muitas tentativas. Aguarde alguns minutos.", 429
        else:
            db = get_db()
            email = request.form.get("email", "")[:254]
            senha = request.form.get("senha", "")[:SENHA_MAX + 1]
            usuario = Usuarios.por_email(db, current_app.config, email)
            ok = conferir_senha(senha, usuario["senha_hash"] if usuario else _HASH_FALSO)
            bloqueado = bool(usuario) and usuario["bloqueado_ate"] > time.time()
            if usuario and ok and not bloqueado:
                Usuarios.limpar_falhas(db, usuario["id"])
                session.clear()  # evita fixação de sessão
                session.permanent = True
                session["uid"], session["v"] = usuario["id"], usuario["versao_sessao"]
                log.info("login ok usuario_id=%s", usuario["id"])
                return redirect(url_for("main.inicio"))  # destino fixo: sem open redirect
            if usuario and not bloqueado:
                Usuarios.registrar_falha(db, usuario["id"])
            log.warning("login recusado usuario_id=%s", usuario["id"] if usuario else None)
            # Mesma mensagem em todos os casos: não revela quais contas existem.
            erro, status = "E-mail ou senha inválidos, ou acesso temporariamente bloqueado.", 401
    return render_template("login.html", erro=erro, csrf=token_csrf()), status


@bp.post("/logout")
def logout():
    if g.usuario is not None:
        Usuarios.encerrar_sessoes(get_db(), g.usuario["id"])
    session.clear()
    return redirect(url_for("auth.login"))
