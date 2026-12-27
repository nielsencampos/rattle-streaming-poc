# 60. Os dois offsets de uma linha se seguem

[English](0060-the-two-offsets-follow-each-other.md) · **Português (Brasil)** · [Español (Latinoamérica)](0060-the-two-offsets-follow-each-other.es-419.md)

**Aceita**, em 26/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

Uma linha de `consumer_offsets` tem o próximo offset a ler e o último registro antes dele ([decisão 41](0041-the-consumer-recognizes-the-log.pt-BR.md)). Os três consumers sempre escrevem no primeiro o segundo mais 1 ([decisão 56](0056-the-proof-says-the-commands-the-tables-test-the-sql.pt-BR.md)). Mas nada no banco pedia isso, e alguém pode mudar uma linha à mão.

A revisão geral testou uma linha com `next_offset` 9 e `last_record_offset` 4, com um Kafka e um PostgreSQL reais:

| Consumer | O que ele fez |
|---|---|
| Python e Go | Leram a partir do offset 4, deixaram de fora os registros do 5 ao 8 sem dizer nada, e escreveram no log que 7 registros foram salvos, quando só 3 foram |
| Rattle | Parou |

Então registros podiam se perder em silêncio, que é o que este projeto não faz.

## Opções

- **Deixar como está.** Nenhum consumer escreve uma linha assim.
- **Cada consumer confere a linha quando inicia,** como faz o de Rattle. É a mesma regra em mais um lugar para cada programa, e um programa novo pode se esquecer dela.
- **O banco recusa a linha.**
- **Contar no log só os registros que foram para o banco.** O número ficaria certo neste caso, e errado em outro: uma parte que segue a partir do meio é contada inteira, uma vez só ([decisão 42](0042-after-not-known-read-the-offset.pt-BR.md)).

## Decisão

**A tabela recusa a linha:** `CHECK (next_offset = last_record_offset + 1)`, na migration 0005. Vale para quem quer que escreva ali, também à mão.

**Se já houver uma linha errada, a migration falha** e não muda nada. Ela não corrige a linha, já que não tem como saber qual dos dois offsets está certo, e pode faltar algum registro.

**O código que conta os registros no log não muda.**

## Consequências

- A linha da tabela acima não pode mais ser criada enquanto a regra estiver lá. Os de Python e de Go continuam sem uma conferência própria: quem tirar a regra traz o problema de volta.
- Quem mudar o offset à mão tem que mudar os dois números. Se o último registro não for o do log, o consumer para na próxima vez que iniciar (decisão 41).
- O de Rattle continua parando em uma linha assim. Para testar isso, o `scripts/check_try.py` tira a regra no banco só daquele grupo de casos.
- Se a migration falhar, alguém precisa olhar a linha. A saída da decisão 41 também serve aqui: outro nome para o tópico, e o producer inicia de novo.
