# 19. Checkpoints que o próprio Kafka espera

[English](0019-checkpoints-that-kafka-waits-for.md) · **Português (Brasil)** · [Español (Latinoamérica)](0019-checkpoints-that-kafka-waits-for.es-419.md)

**Aceita**, em 24/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

Salvar a cada record é lento, e salvar só por tamanho pode esperar para sempre. O plano pede o que vier primeiro, um tempo ou um tamanho. O Fetch tem os dois, `max_wait_ms` e `min_bytes`, mas eles têm uma armadilha: o Kafka só conta os bytes de uma partição até o limite dela, `partition_max_bytes`. Se `min_bytes` for maior, o tamanho nunca é atingido.

Um Kafka 4.4.0 real mostrou isso, com 1,5 MB prontos para ler e 3 segundos de espera máxima:

| `min_bytes` | `partition_max_bytes` | Tempo até responder |
|---|---|---|
| 1 MiB | 1 MiB | 14 ms |
| 1 MiB e 1 byte | 1 MiB | 3.007 ms |
| 1 MiB | 2 MiB | 4 ms |

## Opções

- **Juntar no cliente**, com um relógio e um buffer próprios.
- **Deixar o Kafka juntar**, com limites que não se contradizem.

## Decisão

O Kafka junta. Quem usa escolhe os valores. O cliente não tem um padrão para eles: pede todos, e recusa os que se contradizem. Estes são os que recomendamos, e que o consumer da Fase 5 vai passar:

- `max_wait_ms`: 5.000.
- `min_bytes`: 1 MiB, que são 1.048.576 bytes.
- `partition_max_bytes` e `max_bytes`: 4 MiB.

O cliente recusa, antes de conectar, um `min_bytes` maior que `partition_max_bytes` ou que `max_bytes`.

## Consequências

- O cliente não precisa de um buffer próprio entre as respostas.
- 1 MiB é quando o Kafka responde, não o tamanho do que se salva, que pode ter até 4 MiB, ou mais, se o primeiro batch sozinho for maior.
- O Kafka pode responder antes com menos, como no fim de um segmento antigo do log. Salvar menos não faz mal.
- Os 5 segundos contam a partir de cada pedido, então o tempo da função se soma a eles.
