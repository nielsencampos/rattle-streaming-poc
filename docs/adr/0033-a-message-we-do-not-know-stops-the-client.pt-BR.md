# 33. Uma mensagem que não conhecemos para o cliente

[English](0033-a-message-we-do-not-know-stops-the-client.md) · **Português (Brasil)** · [Español (Latinoamérica)](0033-a-message-we-do-not-know-stops-the-client.es-419.md)

**Aceita**, em 25/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

Um servidor PostgreSQL tem uns 25 tipos de mensagem. Este cliente só envia comandos que trazem 10 deles de volta. Os outros respondem ao que ele nunca pede: `COPY`, `LISTEN`, a descrição de uma tabela, um comando sem texto. Cada mensagem diz o seu tamanho, então o cliente poderia pular uma que não conhece.

## Opções

- **Pular e seguir.** Funciona enquanto a mensagem não significa nada para nós. Se significa, ninguém fica sabendo que ela veio.
- **Ler todas,** também as que nada usa. Mais regras para escrever e provar, sem ganho.
- **Parar.** Uma mensagem que não pedimos diz que o cliente, ou o servidor, não está onde o outro pensa.

## Decisão

O codec lê os 10 tipos que este cliente pode receber. Qualquer outro tipo é um erro, com a letra da mensagem, e também é um erro uma mensagem com bytes depois do último campo. Depois de um erro do codec, o cliente fecha a conexão. O PostgreSQL deve então desfazer a transação que estava aberta: é o que a documentação dele diz, e o pull request 5 desta fase testa com um servidor real.

## Consequências

- Um comando que traz outro tipo de mensagem, como `COPY`, não funciona até o codec aprender esse tipo.
- Um PostgreSQL futuro pode enviar um tipo novo sem ninguém pedir. O cliente pararia com um erro claro, em vez de seguir sem saber. A versão 3.0 do protocolo, que nós pedimos, não deve mudar.
- Se a mensagem vem depois que o `COMMIT` foi enviado e antes da resposta dele, o cliente não sabe se foi salvo: é o caso desconhecido da [decisão 28](0028-commit-goes-alone.pt-BR.md).
