# 36. Com senha, só um servidor que assina

[English](0036-only-a-server-that-signs.md) · **Português (Brasil)** · [Español (Latinoamérica)](0036-only-a-server-that-signs.es-419.md)

**Aceita**, em 25/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

No SCRAM, o cliente prova que sabe a senha, mas não a envia, e o servidor responde com uma assinatura que só quem sabe a senha consegue fazer. A [decisão 3](0003-scram-written-in-rattle.pt-BR.md) diz que o cliente a confere.

Mas um servidor falso pode deixar a assinatura de fora. Testamos a `libpq`, a biblioteca em C do próprio PostgreSQL, com a configuração padrão. Ela recusa uma assinatura errada, e entra em um servidor que diz "você entrou" sem nenhuma. Se o servidor pede a senha aberta, ela a envia.

Um PostgreSQL 19 real dá o mesmo erro, `28P01`, para uma senha errada, um usuário que não existe, um usuário sem senha e uma senha vencida. Só o log do servidor diz qual foi.

## Opções

Para o servidor que não assina:

- **Entrar,** como a `libpq`.
- **Recusar.**

Para um servidor que não pede senha:

- **O cliente sempre tem uma senha.** Um jeito só de entrar, e os testes da primeira parte da Fase 4 têm de mudar.
- **A senha é opcional.**

Para uma senha errada:

- **Um erro nosso.**
- **O erro do PostgreSQL,** que o cliente já dá.

## Decisão

**Com senha, o cliente só entra depois de uma assinatura certa.** Um servidor que não pede nada, pede outro tipo de senha ou pula a assinatura é recusado.

**A senha é opcional.** Sem ela, tudo fica como na primeira parte da Fase 4: o cliente só entra em um servidor que não pede nada.

**Uma senha errada é o erro do PostgreSQL,** com `28P01`. Pela [decisão 30](0030-which-errors-of-postgresql-pass.pt-BR.md) ele não passa, então ninguém tenta de novo.

Uma senha vazia, ou com algo fora do ASCII imprimível, é recusada antes de a conexão abrir.

## Consequências

- O cliente é mais rigoroso que a `libpq`. Um servidor configurado com `trust` é recusado se o programa dá uma senha.
- O consumer da Fase 5 sempre exige uma senha. Se ela falta ou está vazia na configuração, o consumer para com um erro claro antes de abrir uma conexão, e nunca tenta entrar sem ela.
- O erro não consegue dizer se o errado é a senha ou o usuário. O log do servidor consegue.
- A provar: que um cliente com senha nunca diz que entrou sem uma assinatura certa, para quaisquer mensagens que cheguem. Suposto: que ninguém faz essa assinatura sem saber a senha, ou o que o PostgreSQL guarda dela.
- Uma assinatura certa mostra que alguém que sabe a senha respondeu, e não que é o servidor em que o cliente conectou. Alguém no meio do caminho pode repassar as mensagens ao servidor verdadeiro, e as duas assinaturas saem certas. Sem TLS, pela [decisão 3](0003-scram-written-in-rattle.pt-BR.md), o cliente não consegue perceber. As nossas conexões ficam dentro do mesmo computador.
- Os testes têm o exemplo público da RFC 7677, e uma troca com um servidor real. Essa põe no Git a prova de uma senha, então a senha é inventada, e diz que é um exemplo.
- O que a `libpq` faz aqui não é uma descoberta nossa. Um comentário no próprio código dela, em `fe-auth.c` da versão 17.10, diz que ela aceita um servidor que deixa a assinatura de fora, que sempre foi assim, e que talvez seja um ponto a rever. Quem usa a `libpq` pode exigir a assinatura com `require_auth=scram-sha-256`: com isso, a `libpq` 18 recusou o nosso servidor falso.
