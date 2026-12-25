# 38. O Linux dá o número aleatório de cada login

[English](0038-linux-gives-the-random-number.md) · **Português (Brasil)** · [Español (Latinoamérica)](0038-linux-gives-the-random-number.es-419.md)

**Aceita**, em 25/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

Cada login com SCRAM começa com um número aleatório do cliente. A assinatura do servidor cobre esse número, então uma resposta antiga do servidor, guardada por alguém, não serve em um login novo. Um PostgreSQL 19 real não confere esse número: ele aceitou um vazio.

As regras do login ficam em código puro, como diz a [decisão 1](0001-raw-system-calls-and-pure-codecs.pt-BR.md), e ele não consegue fazer um número aleatório.

## Opções

- **O programa que usa a biblioteca entrega o número.** A biblioteca tem uma chamada de sistema a menos, e cada programa pode errar, como ao usar sempre o mesmo número.
- **O cliente pede ao Linux,** com `getrandom`. A biblioteca do Rattle tem essa chamada, com um contrato.

## Decisão

O cliente pede 18 bytes ao Linux, tantos quantos a `libpq` usa, e os escreve em Base64, o que dá 24 caracteres. Ele pede antes de abrir a conexão. Se o Linux der um erro ou menos bytes, o cliente para com um erro, e nunca continua com um número próprio.

As regras do login recebem o número de fora. Assim os testes podem dar o do exemplo público.

## Consequências

- A provar: que o número na mensagem é o que o Linux deu.
- Suposto: que ninguém consegue adivinhá-lo. Nenhum contrato diz isso.
- Um login sem senha não pede nenhum número.
