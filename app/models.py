"""Modelos e CRUD. Todas as consultas usam parâmetros (sem SQL montado com dados)."""
import json
import sqlite3
import time

from .security import cifrar, gerar_hash, indice_email, validar_senha

MAX_FALHAS, BLOQUEIO_SEG = 5, 15 * 60


class Usuarios:
    @staticmethod
    def criar(db, config, email, nome, senha, papel="usuario") -> int:
        email, nome = email.strip().lower(), nome.strip()
        if "@" not in email or len(email) > 254 or not nome:
            raise ValueError("Informe um e-mail válido e o nome.")
        if erro := validar_senha(senha, email):
            raise ValueError(erro)
        chaves = config["FIELD_ENCRYPTION_KEYS"]
        try:
            with db:
                cur = db.execute(
                    "INSERT INTO usuarios (email_indice, email_cifrado, nome_cifrado, senha_hash, papel)"
                    " VALUES (?,?,?,?,?)",
                    (indice_email(email, config["EMAIL_INDEX_KEY"]), cifrar(email, chaves),
                     cifrar(nome, chaves), gerar_hash(senha), papel))
        except sqlite3.IntegrityError:
            raise ValueError("Já existe um usuário com esse e-mail.") from None
        return cur.lastrowid

    @staticmethod
    def por_email(db, config, email):
        return db.execute("SELECT * FROM usuarios WHERE email_indice = ?",
                          (indice_email(email, config["EMAIL_INDEX_KEY"]),)).fetchone()

    @staticmethod
    def por_id(db, usuario_id):
        return db.execute("SELECT * FROM usuarios WHERE id = ?", (usuario_id,)).fetchone()

    @staticmethod
    def registrar_falha(db, usuario_id):
        with db:
            db.execute("UPDATE usuarios SET falhas = falhas + 1 WHERE id = ?", (usuario_id,))
            db.execute("UPDATE usuarios SET falhas = 0, bloqueado_ate = ? WHERE id = ? AND falhas >= ?",
                       (int(time.time()) + BLOQUEIO_SEG, usuario_id, MAX_FALHAS))

    @staticmethod
    def limpar_falhas(db, usuario_id):
        with db:
            db.execute("UPDATE usuarios SET falhas = 0, bloqueado_ate = 0 WHERE id = ?", (usuario_id,))

    @staticmethod
    def encerrar_sessoes(db, usuario_id):
        with db:
            db.execute("UPDATE usuarios SET versao_sessao = versao_sessao + 1 WHERE id = ?", (usuario_id,))

    @staticmethod
    def trocar_senha(db, usuario, email, senha):
        if erro := validar_senha(senha, email):
            raise ValueError(erro)
        with db:
            db.execute("UPDATE usuarios SET senha_hash = ?, falhas = 0, bloqueado_ate = 0,"
                       " versao_sessao = versao_sessao + 1 WHERE id = ?",
                       (gerar_hash(senha), usuario["id"]))


class Provas:
    CAMPOS = ("titulo", "ano", "disciplina", "instituicao", "tipo", "arquivo_nome",
              "arquivo_origem", "link", "texto", "metadados")

    @classmethod
    def criar(cls, db, dados: dict) -> int:
        valores = [dados.get(c) for c in cls.CAMPOS]
        valores[-1] = json.dumps(dados.get("metadados") or {}, ensure_ascii=False)
        with db:
            cur = db.execute(
                "INSERT INTO provas (titulo, ano, disciplina, instituicao, tipo, arquivo_nome,"
                " arquivo_origem, link, texto, metadados) VALUES (?,?,?,?,?,?,?,?,?,?)", valores)
        return cur.lastrowid

    @staticmethod
    def buscar(db, prova_id):
        return db.execute("SELECT * FROM provas WHERE id = ?", (prova_id,)).fetchone()

    @staticmethod
    def listar(db, ano=None, disciplina=None, instituicao=None, tipo=None, q=None):
        termo = None
        if q:
            limpo = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            termo = f"%{limpo}%"
        return db.execute(
            """SELECT * FROM provas WHERE
               (:ano IS NULL OR ano = :ano)
               AND (:disciplina IS NULL OR disciplina = :disciplina COLLATE NOCASE)
               AND (:instituicao IS NULL OR instituicao = :instituicao COLLATE NOCASE)
               AND (:tipo IS NULL OR tipo = :tipo)
               AND (:q IS NULL OR titulo LIKE :q ESCAPE '\\' OR texto LIKE :q ESCAPE '\\')
               ORDER BY ano IS NULL, ano DESC, id""",
            {"ano": ano, "disciplina": disciplina or None, "instituicao": instituicao or None,
             "tipo": tipo or None, "q": termo}).fetchall()

    @staticmethod
    def remover(db, prova_id) -> bool:
        with db:
            return db.execute("DELETE FROM provas WHERE id = ?", (prova_id,)).rowcount > 0
