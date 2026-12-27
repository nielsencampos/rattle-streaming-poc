# 12. Uma mensagem binária nossa

[English](0012-a-binary-message-of-our-own.md) · **Português (Brasil)** · [Español (Latinoamérica)](0012-a-binary-message-of-our-own.es-419.md)

**Aceita**, em 23/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

O consumer, em Rattle, precisa ler cada mensagem com uma prova de que nunca lê fora dos limites e nunca erra um campo. Quanto mais simples o formato, mais curta a prova.

## Opções

- **O JSON da USGS, como veio.** Nada a escrever em Python. Em Rattle, um parser de JSON inteiro, com números em texto.
- **Avro ou Protobuf.** Formatos prontos, com ferramentas. Os inteiros deles têm tamanho variável, e um schema precisa morar em algum lugar.
- **Um formato nosso,** com inteiros de tamanho fixo e strings como nas versões antigas do protocolo do Kafka.

## Decisão

Um formato nosso, descrito byte a byte em [formato da mensagem](../message-format.pt-BR.md). O código em Rattle que lê strings e arrays para o Kafka também os lê aqui. A [decisão 50](0050-the-proof-is-against-how-a-message-is-written.pt-BR.md) mudou isto: só os números e os bytes são lidos pelo mesmo código. O primeiro byte é a versão.

## Consequências

- Nenhum número é de ponto flutuante. Cada um é arredondado uma vez, em Python, por uma regra documentada.
- Cada evento só pode ser escrito de um jeito, então dá para provar que "decodificar e codificar de novo" resulta nos mesmos bytes.
- Nenhuma ferramenta pronta lê essas mensagens. O comando `show-messages` lê.
- As duas linguagens podem passar a discordar. O arquivo `testdata/message-v1.json` tem exemplos que as duas precisam seguir.
- Um campo novo exige a versão 2, e o consumer precisa conhecê-la antes de o producer enviá-la.
