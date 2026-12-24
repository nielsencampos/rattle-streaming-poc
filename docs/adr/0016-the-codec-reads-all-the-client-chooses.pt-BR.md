# 16. O codec lê todos os batches, e o cliente escolhe o que entregar

[English](0016-the-codec-reads-all-the-client-chooses.md) · **Português (Brasil)** · [Español (Latinoamérica)](0016-the-codec-reads-all-the-client-chooses.es-419.md)

**Aceita**, em 24/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

Uma resposta do Fetch traz record batches v2, e o Kafka 4.4.0 os lê em três lugares. O `ByteBufferLogInputStream.nextBatch` divide os bytes em batches, o `DefaultRecordBatch` e o `DefaultRecord` leem um, e o consumidor, `CompletedFetch`, escolhe o que chega à aplicação. Três casos precisam de uma regra:

- O broker respeita o seu limite de bytes, então o último batch pode vir cortado. O `nextBatch` para ali sem erro. Mesmo assim, ele recusa um tamanho declarado menor que 14, e um magic que não seja 0, 1 ou 2, quando ele já chegou.
- O broker manda batches inteiros. Um batch pode começar antes do offset pedido, e então os seus primeiros records vêm junto. A resposta capturada a partir do offset 2 tem os records dos offsets 0 e 1.
- Um batch de controle marca o fim de uma transação. O `CompletedFetch` nunca o entrega, mas passa o próximo offset para depois dele.

## Opções

- **O batch cortado:** recusar, como erro; parar sem erro e conferir o que chegou como o Kafka (tamanho de pelo menos 14); ou parar sem erro e conferir um tamanho de pelo menos 49, já que o menor batch v2 tem 61 bytes, 12 deles antes do que o tamanho conta.
- **Os records antes do offset e os batches de controle:** o codec os joga fora, o que exige o offset pedido e obriga a guardar o último offset de um batch descartado; ou o codec entrega tudo, e o cliente da Fase 3 escolhe.

## Decisão

- Um último batch cortado não é erro. O codec entrega os batches inteiros e `cut`, os bytes depois deles. Nesses bytes ele confere o que já chegou: um tamanho declarado de pelo menos 49, e um magic 2, quando ele já está lá. Isso é mais estrito que o Kafka, que aceita de 14 a 48 num batch cortado. Nenhum broker escreve um batch tão pequeno.
- O codec entrega todos os batches inteiros, inclusive os de controle, com `control` marcado, e todos os records, inclusive os anteriores ao offset. O cliente da Fase 3 pula os records abaixo do offset que pediu e esconde os batches de controle.

## Consequências

O codec continua recebendo bytes e devolvendo valores (ADR 1), e as provas dizem que ele entrega exatamente o que os bytes trazem. Estas regras vêm do Kafka, e nada as prova. O cliente da Fase 3 tem de segui-las:

1. Um `cut` maior que 0 sem nenhum batch inteiro não pode virar um novo pedido igual, para sempre: é erro. Um tamanho corrompido também aparece assim, porque o batch parece cortado.
2. O próximo offset a pedir é `base_offset + last_offset_delta + 1` do último batch, e não o offset do seu último record. Isso vale mesmo com 0 records ou num batch de controle. Essa soma, e o `base_offset + offset_delta` de um record, podem estourar o int64: quem soma confere.
3. Com `log_append_time`, a hora de todos os records é `max_timestamp`. Sem ele, é `base_timestamp + timestamp_delta`.

Um único batch ruim, com o CRC32C errado, por exemplo, é erro para a resposta inteira, e nenhum record sai, nem os dos batches bons antes dele.
