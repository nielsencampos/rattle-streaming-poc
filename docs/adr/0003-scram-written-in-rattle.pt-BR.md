# 3. SCRAM-SHA-256, escrito em Rattle

[English](0003-scram-written-in-rattle.md) · **Português (Brasil)** · [Español (Latinoamérica)](0003-scram-written-in-rattle.es-419.md)

**Aceita**, em 23/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

O PostgreSQL pede SCRAM-SHA-256 por padrão. Isso exige SHA-256, HMAC, PBKDF2 e Base64, e a biblioteca do Rattle não tem nenhum deles pronto para nós.

## Opções

- **`trust` no contêiner.** Nenhum trabalho e nenhuma autenticação: quem alcança a porta entra.
- **Uma biblioteca em C.** O contrato dela seria um axioma. Veja o [0001](0001-raw-system-calls-and-pure-codecs.pt-BR.md).
- **A nossa, em Rattle.**

## Decisão

A nossa, em uma fase própria (4b), depois do resto do cliente PostgreSQL. Cada função é provada igual a uma especificação curta que segue o padrão dela e também é testada com os vetores oficiais. O repositório do Rattle já especifica as rodadas do SHA-256, sob Apache-2.0: se copiarmos, o aviso de licença vem junto.

## Consequências

- A prova diz que calculamos SHA-256. Não diz que o SHA-256 é seguro.
- Nada é afirmado sobre o tempo de execução. Este código não é para uma rede hostil.
- As senhas ficam limitadas a ASCII imprimível, em que a etapa SASLprep não muda nada. Qualquer outra senha é recusada com uma mensagem clara.
- O cliente também confere a assinatura do servidor, então um servidor que não conhece a senha é recusado.
- Não há TLS na versão final, então não há channel binding.
