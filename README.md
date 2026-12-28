# UFU Med Analytics com login e banco de provas

## Instalação
    python -m venv .venv
    source .venv/bin/activate          # Windows: .venv\Scripts\activate
    pip install -r requirements.txt

## Configuração
    cp .env.example .env               # Windows: copy .env.example .env
    python manage.py gerar-chaves      # cole as 3 linhas no .env

Para testar no seu computador (HTTP), defina `APP_ENV=development` no `.env`.
Em produção mantenha `production` e use HTTPS.

Guarde uma cópia das chaves fora do repositório. Sem `FIELD_ENCRYPTION_KEY` não há como
ler nomes e e-mails; se `EMAIL_INDEX_KEY` mudar, ninguém consegue entrar.

## Banco e usuários
    python manage.py init-db                  # cria/migra o banco
    python manage.py importar-provas          # lê provas.json (PDFs em ./provas/)
    python manage.py criar-usuario --admin    # pede a senha sem mostrá-la
    python manage.py trocar-senha

Para liberar a tela `/cadastro`, defina `CODIGO_CONVITE` no `.env` (vazio = desligada).
Contas criadas por ela nunca são de administrador.

## Executar
    flask --app wsgi run                                # desenvolvimento
    gunicorn -w 1 --threads 4 wsgi:app                  # produção (Linux)
    waitress-serve --listen=127.0.0.1:8000 wsgi:app     # produção (Windows, atrás de HTTPS)

Não use `--debug` em produção.

## API (exige login; POST e DELETE exigem admin e o cabeçalho X-CSRF-Token)
| Método | Rota | Uso |
|---|---|---|
| GET | /api/provas?ano=&disciplina=&instituicao=&tipo=&q= | listar e filtrar |
| GET | /api/provas/<id> | detalhes |
| GET | /api/provas/<id>/arquivo | PDF |
| POST | /api/provas | criar (JSON ou multipart com o campo `arquivo`) |
| DELETE | /api/provas/<id> | remover |

Exemplo, no console do navegador, logado como admin:

    const fd = new FormData();
    fd.append('titulo', 'UFU 2027/1'); fd.append('ano', '2027'); fd.append('texto', 'Rascunho');
    await fetch('/api/provas', { method: 'POST', body: fd,
      headers: { 'X-CSRF-Token': document.querySelector('meta[name="csrf-token"]').content } });

A biblioteca da página mostra somente provas que têm PDF.

## Implantação e limites
- O GitHub Pages não executa Python. Use um servidor com **disco persistente** para `instance/`.
- Se o repositório ou o Pages continuarem públicos, o `index.html` e os PDFs seguem abertos ali.
  O login protege apenas a versão servida pelo Flask.
- O progresso de estudo continua no navegador (localStorage), separado por usuário. Isso organiza
  os dados, mas não os protege de quem usa o mesmo navegador. Para trazer o progresso do Pages:
  Exportar lá e Importar aqui.
- O limite de tentativas por IP fica em memória (por processo); o bloqueio por conta fica no banco.
- Faça backup de `instance/`. Reinicie o app depois de editar o `index.html` (a política CSP usa o hash do script).

## Testes
    python -m pytest -q
