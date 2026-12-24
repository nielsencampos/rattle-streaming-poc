# 15. O codec segue os leitores do próprio Kafka, e é testado com bytes de um broker real

[English](0015-the-codec-follows-kafkas-readers.md) · **Português (Brasil)** · [Español (Latinoamérica)](0015-the-codec-follows-kafkas-readers.es-419.md)

**Aceita**, em 23/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

Os esquemas do Kafka 4.4.0 dizem quais campos uma mensagem tem, mas não tudo o que um leitor deve fazer com bytes errados. As provas dizem que o decodificador dá o que a especificação diz. Se a especificação e o código estiverem errados do mesmo jeito, as provas passam do mesmo jeito, e um teste com bytes montados à mão pode estar errado desse jeito também.

## Opções

- **Ler só o que os esquemas dizem**, e testar com bytes montados à mão.
- **Fazer o que os leitores do próprio Kafka fazem**, como o código-fonte deles mostra: os leitores gerados, o `TaggedFields.java` e o `ApiVersionsResponse.parse`. Testar também com os bytes de um broker real.

## Decisão

O codec faz o que os leitores do Kafka 4.4.0 fazem, e num ponto um pouco mais:

- Uma contagem de itens, num array ou de tagged fields, acima dos bytes que restam é recusada com `TooMany`, antes de ler qualquer item. Os leitores gerados do Kafka também a recusam, antes de reservar memória. Uma contagem igual aos bytes que restam é lida.
- As tags dos tagged fields precisam subir, como o `TaggedFields.java` confere. O leitor que o Kafka gera para o `ApiVersionsResponse` não confere isso, então aqui o codec é mais rígido.
- Uma resposta de ApiVersions com código de erro 35 é recusada com `UnsupportedVersion`, e o corpo dela, no formato da versão 0, não é lido.
- Cada erro tem o campo e a posição.

Os testes usam bytes que um Kafka 4.4.0 real enviou, em `testdata/kafka-4.4.0/`, capturados pelo `scripts/capture_kafka.py`. Esse script monta cada requisição à mão a partir dos esquemas, e não compartilha código com o codec. O Rattle não tem `include_bytes!`, então o `scripts/rattle_testdata.py` copia os bytes para o `captured.rt`, e um teste em Python falha se a cópia ficar velha.

## Consequências

- Um erro feito do mesmo jeito na especificação e no código aparece num teste com bytes reais. Ler o cabeçalho do ApiVersions como versão 1, de propósito, fez o teste com a resposta real falhar.
- Que uma contagem acima dos bytes que restam é recusada está provado. Que nada mais é reservado para uma contagem é só a leitura do código: um `Vec::with_capacity(count)` antes dessa conferência ainda passaria na prova e nos testes.
- Que o decodificador nunca entra em pânico está provado. Que ele não fica sem pilha é teste e leitura do código: uma resposta válida com 60.000 APIs esgotou a pilha enquanto as APIs eram lidas por recursão, então toda contagem que vem da entrada é lida por um laço com invariante.
- As mensagens novas trazem as suas capturas, e o script de captura cresce com elas.
