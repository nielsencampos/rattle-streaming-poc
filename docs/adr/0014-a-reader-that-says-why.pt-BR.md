# 14. Um leitor que diz por quê, e varints que recusam bits a mais

[English](0014-a-reader-that-says-why.md) · **Português (Brasil)** · [Español (Latinoamérica)](0014-a-reader-that-says-why.es-419.md)

**Proposta**, em 23/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

Toda mensagem do Kafka é lida de bytes que vieram da rede. As provas precisam dizer que um decodificador termina, nunca entra em pânico e nunca lê depois do fim, sejam quais forem os bytes, e que um tamanho vindo da rede não o faz pedir memória. O codec não escreve log, mas o consumer da Fase 5 vai escrever, então um erro precisa dizer o que deu errado. O `rattle/wire` é a base sobre a qual fica o codec, então mudar a forma dele depois é difícil.

## Opções

- **Uma struct de leitor com uma posição.** Cada função precisa de um invariante sobre a posição, e as provas falam de índices.
- **Uma função por valor sobre `&mut &[u8]`**, que avança a fatia além do que leu. O exemplo de zlib do Rattle lê do mesmo jeito, e a biblioteca dele prova `split_first_chunk` e `split_at_checked`. Ela pode devolver um `Option`, ou um `Result` com um tipo de erro.
- **Nos varints, o comportamento exato do Kafka**, que descarta os bits acima de 32 ou 64 no último byte, ou **recusar esses bits**.

## Decisão

- Cada leitor recebe `&mut &[u8]` e devolve `Result<T, Error>`. O contrato dele é um parser em AnTT: `result leaving input.new ≡ spec input.old`, então a especificação também diz qual erro vem, com quais valores.
- `Error` tem um caso para cada falha: `Short` com os bytes pedidos e os que restavam, `VarintTooLong`, e `VarintTooLarge` com os bits. Nenhum caso diz só "inválido". Quem chama sabe onde a entrada começou, então acrescenta a posição, e o codec acrescenta o campo.
- `read_bytes` devolve uma parte da entrada e não copia nada. Um tamanho vindo da rede maior do que o que resta é `Short`, e não custa memória.
- Cada escritor acrescenta a um `Vec<u8>`, que cresce conforme precisa, então não há um fim a ultrapassar. As requisições são pequenas.
- Um varint com bits acima de 32 (64 num varlong) é recusado. Nenhum valor que o Kafka escreve os tem, então isso só recusa bytes que nenhum Kafka envia.
- As idas e voltas são lemas em `rattle/wire/lemmas/`, para que o codec possa usá-los.

## Consequências

- Os contratos do `wire` não precisaram de nenhuma resposta à mão, com `Option` e depois com `Error`. O tactic padrão os prova, com três lemas a mais.
- O codec transforma um erro do `wire` num erro dele, com a posição e o campo, como um CRC esperado e um calculado.
- O nosso decodificador recusa algumas sequências de bytes que o decodificador do próprio Kafka aceita. Um teste mostra uma delas.
- Um escritor pode ficar sem memória, como qualquer `Vec`, e nada prova o contrário.
