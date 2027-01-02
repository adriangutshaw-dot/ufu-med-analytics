"""Página principal protegida."""
from flask import Blueprint, current_app, g, make_response

from .security import login_obrigatorio, token_csrf

bp = Blueprint("main", __name__)


@bp.get("/")
@login_obrigatorio
def inicio():
    html = current_app.config["INDEX_HTML"].read_text(encoding="utf-8")
    metas = (f'<meta name="ufu-user" content="{int(g.usuario["id"])}">\n'
             f'  <meta name="csrf-token" content="{token_csrf()}">\n')
    return make_response(html.replace("</head>", f"  {metas}</head>", 1))
