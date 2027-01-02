import io
import re
import secrets

import pytest
from cryptography.fernet import Fernet

from app import auth, create_app
from app.db import conectar
from app.models import Provas, Usuarios

SENHA = "cavalo-bateria-grampo-42"


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("SECRET_KEY", secrets.token_urlsafe(48))
    monkeypatch.setenv("EMAIL_INDEX_KEY", secrets.token_urlsafe(48))
    monkeypatch.setenv("FIELD_ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("APP_ENV", "development")
    auth._tentativas.clear()
    app = create_app({"DATABASE_PATH": tmp_path / "t.db", "UPLOAD_DIR": tmp_path / "up",
                      "PROVAS_DIR": tmp_path / "provas", "TESTING": True})
    db = conectar(app.config["DATABASE_PATH"])
    Usuarios.criar(db, app.config, "admin@exemplo.com", "Ana Admin", SENHA, "admin")
    Usuarios.criar(db, app.config, "aluno@exemplo.com", "Beto Aluno", SENHA)
    db.close()
    return app


def csrf(html):
    return re.search(r'name="(?:csrf_token|csrf-token)" (?:value|content)="([^"]+)"', html).group(1)


def entrar(app, email, senha=SENHA):
    c = app.test_client()
    token = csrf(c.get("/login").text)
    r = c.post("/login", data={"email": email, "senha": senha, "csrf_token": token})
    return c, r


def cabecalho(c):
    return {"X-CSRF-Token": csrf(c.get("/").text)}


def test_dados_sensiveis_nao_ficam_em_texto_puro(app):
    bruto = app.config["DATABASE_PATH"].read_bytes()
    for segredo in (b"admin@exemplo.com", b"Ana Admin", SENHA.encode()):
        assert segredo not in bruto
    assert b"$argon2id$" in bruto


def test_rotas_protegidas(app):
    c = app.test_client()
    assert c.get("/").headers["Location"].endswith("/login")
    assert c.get("/api/provas").status_code == 401
    assert c.get("/api/provas/1/arquivo").status_code == 401
    for caminho in ("/index.html", "/provas.json", "/.env", "/instance/ufu.db"):
        assert c.get(caminho).status_code == 404


def test_login_logout_e_revogacao(app):
    c, r = entrar(app, "ADMIN@exemplo.com")
    assert r.status_code == 302
    cookie = c.get_cookie("ufu_sessao").value
    c.post("/logout", data={"csrf_token": csrf(c.get("/").text)})
    c.set_cookie("ufu_sessao", cookie)  # cookie antigo reaproveitado
    assert c.get("/api/provas").status_code == 401


def test_senha_errada_bloqueia_apos_cinco(app):
    for _ in range(5):
        assert entrar(app, "aluno@exemplo.com", "errada")[1].status_code == 401
    assert entrar(app, "aluno@exemplo.com")[1].status_code == 401


def test_senha_fraca(app):
    db = conectar(app.config["DATABASE_PATH"])
    with pytest.raises(ValueError):
        Usuarios.criar(db, app.config, "x@exemplo.com", "X", "123456")
    db.close()


def test_csrf_e_papel(app):
    admin, _ = entrar(app, "admin@exemplo.com")
    assert admin.post("/api/provas", json={"titulo": "a", "texto": "b"}).status_code == 400
    aluno, _ = entrar(app, "aluno@exemplo.com")
    r = aluno.post("/api/provas", json={"titulo": "a", "texto": "b"}, headers=cabecalho(aluno))
    assert r.status_code == 403


def test_crud_upload_e_filtros(app):
    c, _ = entrar(app, "admin@exemplo.com")
    h = cabecalho(c)
    r = c.post("/api/provas", headers=h, content_type="multipart/form-data", data={
        "titulo": "UFU 2025 Biologia", "ano": "2025", "disciplina": "Biologia",
        "arquivo": (io.BytesIO(b"%PDF-1.4 teste"), "../../x.pdf")})
    assert r.status_code == 201
    pid = r.json["id"]
    with c.get(r.json["pdf"]) as pdf:
        assert pdf.data.startswith(b"%PDF-")
    assert len(c.get("/api/provas?ano=2025&disciplina=biologia&q=Bio").json["provas"]) == 1
    assert c.get("/api/provas?q=%25").json["provas"] == []
    assert c.get("/api/provas?q=' OR 1=1 --").json["provas"] == []
    assert c.delete(f"/api/provas/{pid}", headers=h).status_code == 204
    assert list(app.config["UPLOAD_DIR"].iterdir()) == []


@pytest.mark.parametrize("corpo", [
    {"titulo": "x"}, {"titulo": "x", "link": "javascript:alert(1)"},
    {"titulo": "x", "texto": "y", "ano": "abc"}, [1, 2]])
def test_entrada_invalida(app, corpo):
    c, _ = entrar(app, "admin@exemplo.com")
    assert c.post("/api/provas", json=corpo, headers=cabecalho(c)).status_code == 400


def test_erro_interno_sem_stack_trace(app, monkeypatch):
    c, _ = entrar(app, "admin@exemplo.com")
    def quebra(*a, **k):
        raise RuntimeError("detalhe secreto")
    monkeypatch.setattr(Provas, "listar", quebra)
    r = c.get("/api/provas")
    assert r.status_code == 500 and "secreto" not in r.text


def cadastrar(app, **mudancas):
    app.config["CODIGO_CONVITE"] = "convite-de-teste"
    c = app.test_client()
    dados = {"nome": "Caio", "email": "caio@exemplo.com", "senha": SENHA, "confirmacao": SENHA,
             "convite": "convite-de-teste", "csrf_token": csrf(c.get("/cadastro").text),
             "papel": "admin", **mudancas}
    return c.post("/cadastro", data=dados)


def test_cadastro_desligado_sem_codigo(app):
    app.config["CODIGO_CONVITE"] = ""
    c = app.test_client()
    pagina = c.get("/login").text
    assert 'href="/cadastro"' in pagina
    assert "fechado" in c.get("/cadastro").text
    r = c.post("/cadastro", data={"csrf_token": csrf(pagina), "nome": "X", "email": "x@exemplo.com",
                                  "senha": SENHA, "confirmacao": SENHA, "convite": ""})
    assert r.status_code == 403


def test_cadastro_cria_usuario_comum(app):
    assert cadastrar(app).status_code == 302
    db = conectar(app.config["DATABASE_PATH"])
    assert Usuarios.por_email(db, app.config, "caio@exemplo.com")["papel"] == "usuario"
    db.close()
    assert entrar(app, "caio@exemplo.com")[1].status_code == 302


@pytest.mark.parametrize("mudancas,status", [
    ({"convite": "errado"}, 403), ({"confirmacao": "outra"}, 400),
    ({"senha": "123", "confirmacao": "123"}, 400), ({"email": "aluno@exemplo.com"}, 400)])
def test_cadastro_recusado(app, mudancas, status):
    assert cadastrar(app, **mudancas).status_code == status
