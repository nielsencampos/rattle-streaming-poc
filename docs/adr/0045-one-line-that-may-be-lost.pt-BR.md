# 45. Um evento, uma linha, e uma linha pode se perder

[English](0045-one-line-that-may-be-lost.md) · **Português (Brasil)** · [Español (Latinoamérica)](0045-one-line-that-may-be-lost.es-419.md)

**Aceita**, em 25/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

O [plano](../plan.pt-BR.md#decisões) diz que só os programas escrevem linhas de log, na saída de erros, que um texto de fora nunca pode começar outra linha, e que um log que falha não para o consumer nem perde um evento. Ele não diz como uma linha é escrita, byte a byte. Os três consumers escrevem as mesmas linhas, e os de Python e Go são escritos só a partir dos textos.

Antes da decisão, um programa em Rattle rodou no Linux 7.0 com cada tipo de saída de erros, uma ou duas vezes cada:

| Saída de erros | O que aconteceu |
|---|---|
| Um pipe cheio, sem ninguém lendo | O programa parou no `write`, e o SIGTERM não o tirou de lá em 5 segundos |
| Um pipe com a outra ponta fechada | Erro `EPIPE`, e o programa seguiu |
| Um pipe com espaço, depois de perguntar com `poll` | 4.096 bytes foram na hora, e 4.097 esperaram |
| Fechada antes de o programa começar | A próxima coisa que o programa abriu ficou com o número 2 |
| Um disco sem espaço | Erro `ENOSPC` |

## Opções

- **Escrever e esperar.** Quem para de ler o log para o consumer.
- **Fazer a saída de erros não esperar nunca.** Isso também muda a saída de quem a divide com o programa.
- **Guardar as linhas na memória e tentar depois.** Mais código, um limite para escolher e linhas fora de ordem.
- **Perguntar se há espaço, e desistir da linha se não houver.**

E para um texto que não é ASCII visível: escrever o UTF-8 como ele é, o que precisa de um decodificador e deixa entrar caracteres invisíveis; ou escrever cada byte desses como um código.

## Decisão

### O formato

Uma linha tem cinco partes, nesta ordem: a hora, um espaço, o nível, um espaço e o texto. Uma quebra de linha, o byte 10, termina a linha.

```text
2026-12-25T18:59:03.123Z INFO batch saved: 37 records, next offset 120
```

- **A hora** tem sempre 24 bytes: `YYYY-MM-DDTHH:MM:SS.mmmZ`, em UTC, com os milissegundos arredondados para baixo. Uma hora antes de 1970 é escrita como `1970-01-01T00:00:00.000Z`, e também uma que o relógio não informou. Uma hora depois de 9999 é escrita como `9999-12-31T23:59:59.999Z`.
- **O nível** é `INFO`, para o que é normal; `WARNING`, para o que passa sozinho ou ficou de fora, como uma conexão perdida ou um evento recusado; ou `ERROR`, para o que para o programa. Não há outro, nem espaços para alinhar.
- **O texto** é visto como bytes, em UTF-8 se tiver letras fora do ASCII. A linha leva só os seus primeiros **512 bytes**, contados antes de qualquer troca. O corte pode dividir uma letra. Se havia mais, três pontos, `...`, vêm logo depois deles.
- **Cada byte do texto** de 32 a 126 vai como é, menos a barra invertida, 92. Qualquer outro byte, e também a barra invertida, vira quatro caracteres: `\x` e os seus dois dígitos em hexadecimal, com letras minúsculas. Assim, uma quebra de linha é `\x0a`, uma barra invertida é `\x5c` e `é` é `\xc3\xa9`.
- **Sem texto,** a linha ainda tem o espaço depois do nível.

Então a linha mais longa tem 2.085 bytes. `testdata/log-lines.json` tem exemplos, cada um com a hora, o nível, os bytes do texto e a linha. Os testes em Rattle e em Python usam esse arquivo, e o consumer em Go também vai usar.

### A saída

`rattle/log` lê o relógio, pergunta ao Linux com `poll`, sem esperar, se a saída de erros tem espaço, e só então faz um `write` da linha inteira. Sem espaço, ou com qualquer erro, a linha se perde e nada é tentado de novo. `write` devolve `true` só se o Linux aceitou a linha inteira.

### O que o consumer tem que fazer

- **Contar as linhas perdidas,** ou seja, cada vez que `write` devolveu `false`, e dizer quantas foram na próxima linha que sair. O relatório da Fase 7 compara o log com o banco, então uma perda tem que aparecer.
- **Conferir que o descritor 2 está aberto antes de abrir qualquer coisa.** Se estiver fechado, o próximo arquivo ou conexão fica com o número 2, e o log seria escrito nele.
- **Nunca pôr uma senha ou uma mensagem do SCRAM em um texto.** A biblioteca não sabe o que elas são.

Os consumers em Python e Go têm as mesmas três obrigações, e o mesmo formato. Como eles escrevem é escolha de cada um, desde que um log que falha não pare o consumer nem perca um evento.

## Consequências

- **O log não é o registro do que foi recusado.** A [decisão 39](0039-what-is-refused-and-what-stops.pt-BR.md) diz que cada recusa é uma linha do log. Essa linha pode se perder. O registro completo é a tabela `rejected_events`, salva na mesma transação do offset.
- **A última linha também pode se perder.** A [decisão 44](0044-when-docker-starts-it-again.pt-BR.md) deixa para ela o motivo da parada do consumer, e a conta das linhas perdidas antes se perde junto. Um contêiner que não está rodando ainda mostra que ele parou, mas não por quê.
- Um texto de fora ainda pode imitar uma das nossas mensagens, mas só dentro da sua própria linha, depois da hora e do nível.
- Quem lê o log vê `\xc3\xa9`, e não `é`. Em troca, nenhum byte de uma mensagem consegue mover o cursor ou mudar as cores de um terminal.
- Um texto que termina em três pontos parece um que foi cortado. Só um texto com mais de 512 bytes é cortado.
- Se um disco encher no meio de uma linha, uma parte dela fica lá sem quebra de linha, e a próxima linha começa logo depois dela. O programa a conta como perdida.
- Não é garantido que um `write` em um terminal ou em um disco lento não espere. Em um pipe, vale se só este programa escreve nele.
- `logging`, do Python, e `log/slog`, do Go, não escrevem este formato sozinhos: `slog` diz `WARN`, por exemplo. Cada um precisa do seu próprio formatador.
- O producer escreve outro formato, que fica como está até um pull request só para isso.
- [A página do consumer](../consumer.pt-BR.md) tem as frases que os três consumers escrevem. Ela também diz como sai o número de linhas perdidas: em uma linha só dele.
