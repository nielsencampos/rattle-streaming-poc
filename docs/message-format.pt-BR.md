# Formato da mensagem

[English](message-format.md) · **Português (Brasil)** · [Español (Latinoamérica)](message-format.es-419.md)

Cada mensagem do tópico `earthquakes` é uma versão de um terremoto, em bytes. O producer, em Python, a escreve, e o consumer, em Rattle, vai lê-la. Esta página é o contrato entre os dois.

A chave da mensagem é o `event_id`, em UTF-8. O valor é a versão 1 deste formato: números big-endian, só inteiros, e os campos nesta ordem, sem nada entre eles.

| Byte | Campo | Tipo | O que é |
|---|---|---|---|
| 0 | `version` | `u8` | Sempre 1. |
| 1 | `flags` | `u8` | Bit 0: tem magnitude. Bit 1: tem profundidade. Os outros são 0. |
| 2 | `updated` | `i64` | Quando a USGS alterou o evento pela última vez, em ms desde 1970, em UTC. |
| 10 | `time` | `i64` | Quando o terremoto aconteceu, em ms desde 1970, em UTC. |
| 18 | `latitude` | `i32` | Milionésimos de grau. Negativa é ao sul. |
| 22 | `longitude` | `i32` | Milionésimos de grau. Negativa é a oeste. |
| 26 | `depth` | `i32` | Metros. Negativa é acima do nível de referência. 0 se o bit 1 estiver desligado. |
| 30 | `magnitude` | `i16` | Centésimos. Pode ser negativa. 0 se o bit 0 estiver desligado. |
| 32 | `event_id` | string | O ID preferido, igual à chave. |
| - | `other_ids` | array de strings | Os outros IDs do mesmo evento, na ordem da USGS, sem repetição. |
| - | `place` | string ou nulo | Um lugar perto do evento. |
| - | `magnitude_type` | string ou nulo | Como a magnitude foi calculada, como `ml`. |
| - | `event_type` | string | Como `earthquake` ou `quarry blast`. |
| - | `status` | string | `automatic` ou `reviewed`. |
| - | `network` | string | A rede da fonte preferida, como `us`. |

- **String:** o tamanho em bytes, como `i16`, e depois o texto em UTF-8. Uma nula tem tamanho -1 e nenhum texto. Uma vazia tem tamanho 0.
- **Array:** quantos itens, como `i32`, e depois cada um. Um vazio tem 0 itens e nunca é nulo.

São as strings e os arrays das versões antigas do protocolo do Kafka, então o código em Rattle do cliente Kafka pode ser usado aqui de novo.

## O que um decoder recusa

Cada evento só pode ser escrito de um jeito. Um decoder recusa a mensagem inteira nestes casos:

- A versão não é 1 ou uma flag além dos bits 0 e 1 está ligada.
- Um número ausente não é 0.
- Uma string ou um array tem tamanho negativo, exceto -1 nas strings que podem ser nulas.
- Um texto não é UTF-8.
- A mensagem termina cedo demais ou sobra algum byte no fim.

Um texto pode ter qualquer caractere do Unicode, até o caractere zero, que o PostgreSQL recusa em um `text`. O validador precisa conferir isso.

## Do feed para a mensagem

- **Os números** são lidos como decimais, nunca como ponto flutuante, então o que se arredonda é exatamente o que a USGS escreveu.
- **Arredondamento:** latitude e longitude para 6 casas decimais, profundidade para 3 e magnitude para 2. Um empate vai para o dígito par: 2,345 vira 234 centésimos, e 2,355 vira 236.
- **O arredondamento vem antes dos limites.** Uma latitude de 90,0000004 chega como 90, que é válida.
- **Valores impossíveis** seguem em frente: quem recusa uma magnitude de 99 é o validador, em Rattle, e não o producer.
- **Um evento que não cabe,** porque falta um campo obrigatório ou porque um número é grande demais, é registrado no log, contado e deixado de fora. Os outros seguem.

## Um exemplo

O evento `av94561928`, com magnitude negativa, ocupa 110 bytes:

| Bytes | Campo | Valor |
|---|---|---|
| `01` | `version` | 1 |
| `03` | `flags` | magnitude e profundidade |
| `000001a2a0537c0a` | `updated` | 1.797.986.155.530 ms |
| `000001a2a028b858` | `time` | 1.797.983.352.920 ms |
| `03939f17` | `latitude` | 60,006167° |
| `f6dff743` | `longitude` | -153,094333° |
| `00001388` | `depth` | 5.000 m |
| `ff9d` | `magnitude` | -0,99 |
| `000a 61763934353631393238` | `event_id` | 10 bytes: `av94561928` |
| `00000000` | `other_ids` | nenhum item |
| `001e 3631206b6d20454e45206f6620506564726f204261792c20416c61736b61` | `place` | 30 bytes: `61 km ENE of Pedro Bay, Alaska` |
| `0002 6d6c` | `magnitude_type` | 2 bytes: `ml` |
| `000a 65617274687175616b65` | `event_type` | 10 bytes: `earthquake` |
| `0008 7265766965776564` | `status` | 8 bytes: `reviewed` |
| `0002 6176` | `network` | 2 bytes: `av` |

O `testdata/message-v1.json` tem este exemplo e outros: `valid` tem o evento do feed, os campos e os bytes, e `invalid` tem bytes que devem ser recusados. Os testes em Python usam esse arquivo, e os testes em Rattle também vão usar.

Para ver as mensagens do tópico, rode `uv run --env-file ../.env show-messages --last 5` em `python/`.
