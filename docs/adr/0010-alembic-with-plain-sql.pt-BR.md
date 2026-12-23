# 10. Alembic, com SQL puro

[English](0010-alembic-with-plain-sql.md) · **Português (Brasil)** · [Español (Latinoamérica)](0010-alembic-with-plain-sql.es-419.md)

**Aceita**, em 23/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

O banco precisa de quatro tabelas, uma view, comentários em tudo e as permissões de três usuários. Tudo isso vai mudar com o tempo, em bancos que já têm dados.

## Opções

- **Um arquivo `.sql` que a imagem do PostgreSQL executa.** O mais simples. Ele só roda quando o volume está vazio, então não consegue alterar uma tabela depois.
- **Alembic com modelos do SQLAlchemy.** Ele escreve as migrations comparando os modelos com o banco. O programa que usa as tabelas é em Rattle, então os modelos existiriam só para isso.
- **Alembic com SQL puro.** Passos numerados, e cada um é o SQL que vai rodar.

## Decisão

Alembic 1.20.1 com SQL puro, como no Dummy User Manager. Os três usuários são a exceção: quem os cria é um arquivo que a imagem executa, porque isso exige um superusuário e as senhas deles. O que cada usuário pode fazer em cada tabela está nas migrations.

## Consequências

- O SQL das migrations é o mesmo que foi revisado no plano.
- Todas as migrations pendentes rodam em uma transação: se uma falhar, o banco fica como estava.
- O SQLAlchemy vem junto, só para abrir a conexão.
- Cada passo de volta é escrito à mão, e um teste roda todos.
- Uma senha nova no `.env` não chega a um banco que já existe. É preciso trocá-la lá também.
