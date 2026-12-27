# 5. O offset mora com os dados

[English](0005-the-offset-lives-with-the-data.md) · **Português (Brasil)** · [Español (Latinoamérica)](0005-the-offset-lives-with-the-data.es-419.md)

**Aceita**, em 23/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

O consumer pode morrer a qualquer momento. Nenhum terremoto pode se perder, e nenhum pode ser gravado duas vezes.

## Opções

- **Confirmar o offset no Kafka.** O jeito comum. O offset e os dados ficam em dois lugares, e uma queda entre as duas gravações deixa um diferente do outro.
- **Transações do Kafka.** Cobrem o que vai do Kafka para o Kafka, não o que entra no PostgreSQL.
- **Guardar o offset no PostgreSQL.** Uma única transação tem os eventos, os rejeitados e o offset.

## Decisão

O offset é uma linha em `consumer_offsets` e avança na mesma transação dos eventos. O update exige o offset de onde este consumer partiu. Se nenhuma linha mudar, outro consumer chegou antes, e tudo é desfeito. A [decisão 42](0042-after-not-known-read-the-offset.pt-BR.md) completa isto: também pode ser um `COMMIT` deste mesmo consumer cuja resposta se perdeu, então o consumer lê o offset de novo antes de decidir.

## Consequências

- Depois de uma queda, o consumer lê o offset do banco e continua. Se a resposta de um COMMIT se perdeu, o banco ainda sabe se ele aconteceu.
- Dois consumers por engano desperdiçam trabalho, mas não estragam os dados.
- As ferramentas do Kafka não mostram o atraso do consumer. O banco mostra.
- Provado: a sessão nunca envia COMMIT antes do update do offset. Assumido: o PostgreSQL cumpre o que promete sobre transações. Um teste mata o consumer no meio de um lote.
