# 66. Uma pergunta é repetida uma vez

[English](0066-a-question-is-repeated-once.md) · **Português (Brasil)** · [Español (Latinoamérica)](0066-a-question-is-repeated-once.es-419.md)

**Aceita**, em 28/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

Um servidor fica aberto enquanto o assistente estiver aberto, talvez por dias, com poucas perguntas. Nesse meio tempo, o PostgreSQL pode reiniciar, e a conexão está morta quando a próxima pergunta chega. Os consumers tentam de novo pelo tempo que for preciso. Aqui, alguém está esperando a resposta.

Um erro do PostgreSQL também pode ter valores, ou detalhes do banco, e o que vai para o assistente pode ser repetido a qualquer pessoa.

## Opções

- **Dar o erro na hora.** A primeira pergunta depois de cada reinício do PostgreSQL falharia.
- **Tentar até dar certo.** A pessoa espera, e não sabe por quê.
- **Repetir uma vez, com uma conexão nova.**
- **Para o erro:** mandar tudo ao assistente, ou uma frase fixa.

## Decisão

**Se a conexão cai, o servidor abre outra e repete a pergunta uma vez.** Se essa também cai, ou não pode ser aberta, o assistente recebe um erro. Toda pergunta só lê, então perguntar duas vezes não muda nada.

**O assistente recebe uma de quatro frases fixas,** que estão no [contrato](../mcp.pt-BR.md#quando-o-postgresql-falha). O código do PostgreSQL vai para o log.

**O servidor inicia sem o PostgreSQL,** e se conecta na primeira pergunta. Assim o assistente vê as tools, e o erro vem com uma frase, e não como um servidor que não iniciou.

**O conteúdo de um registro recusado nunca sai.** O `list_rejected_events` tem o motivo, o lugar no Kafka e o tamanho.

## Consequências

- Um erro que não é da conexão, como uma senha errada, não é repetido.
- No pior caso, a resposta leva cerca de 25 segundos: 10 pela primeira resposta que não vem, 5 pela conexão nova e 10 pela segunda.
- Um servidor parado guarda uma das 5 conexões do `tremor_mcp`. Com 5 abertos, o sexto recebe `the database did not answer`.
- Nada aqui foi testado ainda: não há servidor.
