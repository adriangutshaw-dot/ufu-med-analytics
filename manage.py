"""Comandos de administração: python manage.py <comando>"""
import argparse
import getpass
import json
import secrets
import sys
from pathlib import Path

from cryptography.fernet import Fernet


def gerar_chaves():
    print(f"SECRET_KEY={secrets.token_urlsafe(48)}")
    print(f"FIELD_ENCRYPTION_KEY={Fernet.generate_key().decode()}")
    print(f"EMAIL_INDEX_KEY={secrets.token_urlsafe(48)}")


def ler_senha() -> str:
    # Lida pelo terminal: não fica no histórico do shell nem na lista de processos.
    senha = getpass.getpass("Senha (mínimo 12 caracteres): ")
    if senha != getpass.getpass("Repita a senha: "):
        sys.exit("As senhas não conferem.")
    return senha


def importar(db, config, arquivo: Path):
    from app.models import Provas
    novas = ignoradas = sem_pdf = 0
    for item in json.loads(arquivo.read_text(encoding="utf-8"))["provas"]:
        if db.execute("SELECT 1 FROM provas WHERE titulo = ?", (item["titulo"],)).fetchone():
            ignoradas += 1
            continue
        ano = item.get("ano")
        meta = {k: item[k] for k in ("questoes", "gabaritoEdition", "gabaritoTipo") if item.get(k)}
        if not isinstance(ano, int):
            meta["anoRotulo"] = str(ano or "")
        nome = item.get("pdf", "").removeprefix("./").removeprefix("provas/")
        sem_pdf += bool(nome) and not (config["PROVAS_DIR"] / nome).is_file()
        Provas.criar(db, {
            "titulo": item["titulo"], "ano": ano if isinstance(ano, int) else None,
            "disciplina": item.get("disciplina", "Geral"),
            "instituicao": item.get("instituicao", "UFU"), "tipo": item["tipo"],
            "arquivo_nome": nome or None, "arquivo_origem": "repositorio" if nome else None,
            "metadados": meta})
        novas += 1
    print(f"Importadas: {novas} | já existentes: {ignoradas} | PDFs não encontrados: {sem_pdf}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("gerar-chaves")
    sub.add_parser("init-db")
    p = sub.add_parser("importar-provas")
    p.add_argument("arquivo", nargs="?", default="provas.json", type=Path)
    p = sub.add_parser("criar-usuario")
    p.add_argument("--admin", action="store_true")
    sub.add_parser("trocar-senha")
    args = parser.parse_args()

    if args.cmd == "gerar-chaves":
        return gerar_chaves()

    from app.config import carregar_config
    from app.db import conectar, migrar
    from app.models import Usuarios
    config = carregar_config()
    versao = migrar(config["DATABASE_PATH"])
    if args.cmd == "init-db":
        return print(f"Banco pronto (versão {versao}).")

    db = conectar(config["DATABASE_PATH"])
    try:
        if args.cmd == "importar-provas":
            importar(db, config, args.arquivo)
        elif args.cmd == "criar-usuario":
            email, nome = input("E-mail: "), input("Nome completo: ")
            uid = Usuarios.criar(db, config, email, nome, ler_senha(),
                                 "admin" if args.admin else "usuario")
            print(f"Usuário criado (id {uid}).")
        else:
            email = input("E-mail: ").strip().lower()
            usuario = Usuarios.por_email(db, config, email)
            if not usuario:
                sys.exit("Usuário não encontrado.")
            Usuarios.trocar_senha(db, usuario, email, ler_senha())
            print("Senha trocada e sessões encerradas.")
    except ValueError as erro:
        sys.exit(str(erro))
    finally:
        db.close()


if __name__ == "__main__":
    main()
