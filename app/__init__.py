"""Fábrica da aplicação Flask."""
import base64
import hashlib
import logging
import re

from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix

from . import auth, main, provas
from .config import carregar_config
from .db import fechar_db, migrar
from .security import exigir_csrf


def _csp(index_html) -> str:
    """Libera o script inline do index.html pelo hash, sem 'unsafe-inline'."""
    html = index_html.read_text(encoding="utf-8").replace("\r\n", "\n")
    hashes = " ".join(
        "'sha256-" + base64.b64encode(hashlib.sha256(s.encode()).digest()).decode() + "'"
        for s in re.findall(r"<script>(.*?)</script>", html, re.S))
    cdns = ("https://cdn.tailwindcss.com https://cdn.jsdelivr.net "
            "https://unpkg.com https://cdnjs.cloudflare.com")
    return ("default-src 'self'; "
            f"script-src 'self' {cdns} {hashes}; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; font-src 'self' data:; "
            f"connect-src 'self' {cdns}; worker-src blob: https://cdnjs.cloudflare.com; "
            "manifest-src 'self' blob:; object-src 'none'; base-uri 'none'; "
            "form-action 'self'; frame-ancestors 'none'")


def create_app(config_extra: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.update(carregar_config())
    app.config.update(config_extra or {})
    if app.config["TRUST_PROXY"]:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    migrar(app.config["DATABASE_PATH"])
    app.teardown_appcontext(fechar_db)
    app.before_request(exigir_csrf)
    for modulo in (auth, main, provas):
        app.register_blueprint(modulo.bp)

    politica = _csp(app.config["INDEX_HTML"])  # reinicie o app ao alterar o index.html

    @app.after_request
    def cabecalhos(resposta):
        resposta.headers["Content-Security-Policy"] = politica
        resposta.headers["X-Content-Type-Options"] = "nosniff"
        resposta.headers["Referrer-Policy"] = "same-origin"
        resposta.headers["Cache-Control"] = "no-store"
        if app.config["SESSION_COOKIE_SECURE"]:
            resposta.headers["Strict-Transport-Security"] = "max-age=31536000"
        return resposta

    @app.errorhandler(Exception)
    def tratar_erro(erro):
        if isinstance(erro, HTTPException):
            if not request.path.startswith("/api/"):
                return erro
            return jsonify(erro=erro.description), erro.code
        # Registra só o tipo e a rota: a mensagem da exceção pode conter dados pessoais.
        app.logger.error("erro interno %s em %s", type(erro).__name__, request.path)
        return jsonify(erro="Erro interno."), 500

    return app
