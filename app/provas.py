"""API REST de provas antigas."""
import json
import re
import uuid
from pathlib import Path
from urllib.parse import urlsplit

from flask import Blueprint, abort, current_app, jsonify, request, send_from_directory

from .db import get_db
from .models import Provas
from .security import admin_obrigatorio, login_obrigatorio

bp = Blueprint("provas", __name__, url_prefix="/api/provas")


def _texto(dados, campo, maximo, padrao=""):
    valor = str(dados.get(campo) or "").strip() or padrao
    if len(valor) > maximo:
        abort(400, f"Campo '{campo}' excede {maximo} caracteres.")
    return valor


def _inteiro(valor, campo, minimo, maximo):
    if valor in (None, ""):
        return None
    if not re.fullmatch(r"\d{1,4}", str(valor)) or not minimo <= int(valor) <= maximo:
        abort(400, f"Campo '{campo}' inválido.")
    return int(valor)


def _link_http(valor):
    if not valor:
        return None
    partes = urlsplit(valor)
    if partes.scheme not in ("http", "https") or not partes.netloc:
        abort(400, "Links devem começar com http:// ou https://")
    return valor


def serializar(p) -> dict:
    meta = json.loads(p["metadados"])
    return {
        "id": p["id"], "titulo": p["titulo"], "ano": p["ano"] or meta.get("anoRotulo", ""),
        "disciplina": p["disciplina"], "instituicao": p["instituicao"], "tipo": p["tipo"],
        "pdf": f"/api/provas/{p['id']}/arquivo" if p["arquivo_nome"] else "",
        "link": p["link"], "texto": p["texto"], "criado_em": p["criado_em"],
        "questoes": meta.get("questoes"),
        "gabaritoEdition": meta.get("gabaritoEdition", ""),
        "gabaritoTipo": meta.get("gabaritoTipo", ""),
    }


@bp.get("")
@login_obrigatorio
def listar():
    a = request.args
    linhas = Provas.listar(get_db(), ano=_inteiro(a.get("ano"), "ano", 1900, 2100),
                           disciplina=a.get("disciplina"), instituicao=a.get("instituicao"),
                           tipo=a.get("tipo"), q=a.get("q", "")[:100])
    return jsonify(provas=[serializar(p) for p in linhas])


@bp.get("/<int:prova_id>")
@login_obrigatorio
def obter(prova_id):
    prova = Provas.buscar(get_db(), prova_id) or abort(404)
    return jsonify(serializar(prova))


@bp.get("/<int:prova_id>/arquivo")
@login_obrigatorio
def arquivo(prova_id):
    prova = Provas.buscar(get_db(), prova_id)
    if not prova or not prova["arquivo_nome"]:
        abort(404)
    pasta = current_app.config["UPLOAD_DIR" if prova["arquivo_origem"] == "upload" else "PROVAS_DIR"]
    # send_from_directory bloqueia caminhos que saiam da pasta.
    return send_from_directory(pasta, prova["arquivo_nome"], mimetype="application/pdf")


@bp.post("")
@admin_obrigatorio
def criar():
    """Aceita JSON ou multipart/form-data (campo 'arquivo' com o PDF)."""
    dados = request.get_json(silent=True) if request.is_json else request.form
    if not hasattr(dados, "get"):
        abort(400, "Corpo da requisição inválido.")

    titulo = _texto(dados, "titulo", 200)
    tipo = _texto(dados, "tipo", 20, "objetiva")
    if not titulo or tipo not in ("objetiva", "discursiva"):
        abort(400, "Informe 'titulo' e um 'tipo' válido (objetiva ou discursiva).")

    meta = {}
    if questoes := _inteiro(dados.get("questoes"), "questoes", 1, 200):
        meta["questoes"] = questoes
    for campo in ("gabaritoEdition", "gabaritoTipo"):
        if valor := _texto(dados, campo, 40):
            meta[campo] = valor

    registro = {
        "titulo": titulo, "tipo": tipo,
        "ano": _inteiro(dados.get("ano"), "ano", 1900, 2100),
        "disciplina": _texto(dados, "disciplina", 80, "Geral"),
        "instituicao": _texto(dados, "instituicao", 80, "UFU"),
        "link": _link_http(_texto(dados, "link", 500)),
        "texto": _texto(dados, "texto", 100_000) or None,
        "metadados": meta,
    }

    pdf = request.files.get("arquivo")
    destino: Path | None = None
    if pdf and pdf.filename:
        if pdf.stream.read(5) != b"%PDF-":
            abort(400, "O arquivo enviado não é um PDF.")
        pdf.stream.seek(0)
        pasta = current_app.config["UPLOAD_DIR"]
        pasta.mkdir(parents=True, exist_ok=True)
        registro["arquivo_nome"] = f"{uuid.uuid4().hex}.pdf"  # nunca o nome do cliente
        registro["arquivo_origem"] = "upload"
        destino = pasta / registro["arquivo_nome"]

    if not (destino or registro["link"] or registro["texto"]):
        abort(400, "Envie um PDF, um link ou o texto da prova.")

    db = get_db()
    if db.execute("SELECT 1 FROM provas WHERE titulo = ?", (titulo,)).fetchone():
        abort(409, "Já existe uma prova com esse título.")
    if destino:
        pdf.save(destino)
    try:
        prova_id = Provas.criar(db, registro)
    except Exception:
        if destino:
            destino.unlink(missing_ok=True)
        raise
    return jsonify(serializar(Provas.buscar(db, prova_id))), 201


@bp.delete("/<int:prova_id>")
@admin_obrigatorio
def remover(prova_id):
    db = get_db()
    prova = Provas.buscar(db, prova_id) or abort(404)
    Provas.remover(db, prova_id)
    if prova["arquivo_origem"] == "upload":  # PDFs do repositório são preservados
        (current_app.config["UPLOAD_DIR"] / prova["arquivo_nome"]).unlink(missing_ok=True)
    return "", 204
