# 55. O cliente pede para não ler tabelas inteiras, ao entrar

[English](0055-the-client-asks-not-to-read-whole-tables.md) · **Português (Brasil)** · [Español (Latinoamérica)](0055-the-client-asks-not-to-read-whole-tables.es-419.md)

**Aceita**, em 26/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

Os consumers em Python e Go desligam o `enable_seqscan` na sessão deles, para o PostgreSQL procurar as linhas de cada evento por um índice, mesmo depois de fazer um plano com a tabela vazia (decisões [48](0048-how-python-sees-time-and-errors.pt-BR.md) e [51](0051-how-go-sees-postgresql.pt-BR.md)). O cliente em Rattle não tinha como: ele recusa `SET` ([decisão 34](0034-only-our-commit-ends-the-transaction.pt-BR.md)), e a primeira mensagem dele só tinha o usuário, o banco, o nome do programa e a codificação.

## Opções

- **Aceitar `SET` entre os comandos.** Abriria a porta para `SET ROLE` e outros, só por uma configuração.
- **No usuário do banco, com `ALTER ROLE`.** Os consumers passariam a depender de algo que não está no código deles.
- **Qualquer configuração na primeira mensagem.** Quem chama também poderia mudar quem entra, porque `user` é um nome da mesma lista. Há mais a provar, e só uma configuração é necessária.
- **Só esta configuração, na primeira mensagem.**

## Decisão

`Who` tem mais um campo, `whole_tables`. Com `false`, a primeira mensagem tem `options` com `-c enable_seqscan=off`, byte a byte como a libpq envia. Com `true`, a mensagem é a de antes. O consumer vai usar `false`.

## Consequências

- Provado: a primeira mensagem tem a opção quando ela é pedida, e só então, e nada mais muda nela. Não provado: que o PostgreSQL obedece. Um teste pergunta a um PostgreSQL 19 de verdade, na mesma sessão, antes e depois de uma transação.
- A configuração começa com a sessão, então nenhum comando roda sem ela, e termina com ela.
- É uma preferência: sem um índice que sirva, o PostgreSQL ainda lê a tabela inteira. O teste que conta as linhas vem com o SQL do consumer.
- Outra configuração precisa de outro campo, e de uma mudança na especificação.
