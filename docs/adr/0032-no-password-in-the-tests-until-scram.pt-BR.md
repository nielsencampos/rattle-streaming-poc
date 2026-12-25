# 32. Sem senha nos testes, até o SCRAM

[English](0032-no-password-in-the-tests-until-scram.md) · **Português (Brasil)** · [Español (Latinoamérica)](0032-no-password-in-the-tests-until-scram.es-419.md)

**Aceita**, em 25/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

A primeira parte da Fase 4 faz o codec e a sessão, e a segunda, a 4b, faz o login. O nosso PostgreSQL pede senha com SCRAM em toda conexão, então até a 4b o cliente não consegue entrar nele.

## Opções

- **Testar só com um servidor falso até a 4b.** A Fase 3 mostrou o que um real acha e um falso não.
- **Tirar a senha do nosso Compose por algumas semanas.** Fácil de esquecer lá.
- **Um contêiner só dos testes,** que não pede senha.

## Decisão

Os testes da primeira parte sobem um PostgreSQL próprio, com a mesma imagem, que aceita qualquer usuário sem senha (`trust`). A porta dele abre só em 127.0.0.1, ele não tem dados de ninguém e é removido no fim. O nosso Compose não muda.

Até a 4b, o cliente só aceita um servidor que não pede nada. Se o servidor pede qualquer tipo de senha, o cliente para, e o erro diz qual tipo.

## Consequências

- O que a primeira parte mostrar ainda não vale para um servidor com senha. Os testes da 4b rodam os mesmos casos de novo, com SCRAM.
- Enquanto os testes rodam, qualquer programa deste computador pode entrar naquele contêiner.
- O cliente nunca envia uma senha sem proteção, mesmo que o servidor peça.
