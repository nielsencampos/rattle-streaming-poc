# Diário da Fase 6: os servidores MCP

[English](phase-6.md) · **Português (Brasil)** · [Español (Latinoamérica)](phase-6.es-419.md)

O que foi tentado, o que travou, como foi resolvido e quanto tempo levou. Um assistente de IA faz o trabalho. Os experimentos desta página foram programas descartáveis, fora do projeto: o que importa deles está aqui.

## Antes do primeiro pull request: o reconhecimento

28/12/2026, em um contêiner na nuvem com 4 núcleos, Docker e sem o compilador do Rattle. Nada aqui foi provado.

**As versões do plano ainda valem.** `mcp` 2.4.1 e `modelcontextprotocol/go-sdk` 1.9.1 são as últimas estáveis. Um servidor com uma tool foi escrito com cada uma, e recebeu as mesmas linhas pela entrada padrão. O de Python rodou no Python 3.15.3.

**O protocolo tem duas formas.** A versão 2026-07-28 não tem troca de abertura: cada pedido diz a sua versão. As versões até a 2025-11-25 começam com `initialize`. As duas bibliotecas responderam às duas. Os três servidores vão responder na 2026-07-28 e na 2025-11-25.

**As duas bibliotecas não respondem do mesmo jeito:**

| O que foi enviado | Go | Python |
|---|---|---|
| Uma tool que não existe | Um erro do protocolo, `-32602` | Uma resposta da tool, marcada como erro |
| Uma linha que não é JSON | Sai, com código 0 | Não diz nada, e continua |
| Vários pedidos em uma linha | Responde a eles | Não diz nada |
| Um erro dentro da tool | O texto dele vai para o assistente | Só vai o nome da tool |

O Python também aceitou o texto `"3"` como número. Então cada servidor confere os valores por conta própria, e o contrato diz quais diferenças podem ficar.

**O que mais foi visto, só lendo:**

- O cliente PostgreSQL em Rattle prepara uma pergunta por conexão.
- O CI compara a pasta `rattle/` inteira com a imagem pública do consumer, então até uma pasta que o consumer não usa pediria uma imagem nova.
- O `tremor_mcp` pode ter 5 conexões, e cada assistente aberto inicia um servidor próprio.
- Nenhum índice ajuda uma busca por data ou por magnitude.

O mantenedor aprovou cinco escolhas: um [ensaio](../plan.pt-BR.md#um-ensaio-dos-servidores-mcp) no fim da fase, as duas versões do protocolo, uma comparação da imagem que deixa de fora as pastas novas, a região como uma caixa, e só `earthquake` nos maiores e nas contagens. O [plano](../plan.pt-BR.md#tools-do-mcp) as tem.

**Não verificado:** qual versão do protocolo cada assistente fala, e quanto tempo as consultas levam com o catálogo inteiro.

## O contrato, antes de qualquer servidor

28/12/2026. A [página do contrato](../mcp.pt-BR.md) diz o que os três servidores recebem e respondem, `testdata/mcp-v1/` tem os exemplos, e as decisões são a [64](../adr/0064-postgresql-writes-the-answer.pt-BR.md), a [65](../adr/0065-each-server-checks-the-values.pt-BR.md) e a [66](../adr/0066-a-question-is-repeated-once.pt-BR.md). Um teste roda cada consulta em um PostgreSQL de verdade, e compara a página com os exemplos nos três idiomas. Ainda não há servidor, então os valores errados estão só escritos: nada os recusa hoje.

**As consultas foram medidas com o catálogo de verdade.** O mantenedor mandou o arquivo do ensaio, e o SHA-256 dele é o do repositório. Ele entrou em um PostgreSQL próprio com o leitor e o validador do projeto, mas sem o Kafka e sem juntar os IDs que o USGS trocou. A contagem foi a do ensaio: 4.762.990 eventos salvos, e 174.103 recusados.

**O primeiro rascunho teria falhado.** Uma primeira olhada disse que tudo cabia nos 5 segundos, e estava certa para uma pergunta de cada vez. A busca em tudo levava 1 segundo, e com o SQL que escreve o JSON passou a 2. Com cinco de uma vez, o limite era ultrapassado. O plano do PostgreSQL mostrou por quê: ele rodava a busca inteira duas vezes. O SQL final leva 0,7 segundo, e a mais lenta de cinco, feitas de uma vez, levou 4,5.

**O que os exemplos não dizem sozinhos:** as respostas deles vieram das consultas, e depois foram lidas uma a uma. O ensaio compara com SQL escrito à parte.

## O servidor em Python

28/12/2026. O primeiro servidor está em [`python/src/tremor_mcp/`](../../python/src/tremor_mcp/main.py), e o [`compare_mcp.py`](../../scripts/compare_mcp.py) é o que vai comparar os três. Ele faz cada uma das 107 perguntas nas duas versões do protocolo, lê o log linha por linha, e corta e silencia a conexão com o PostgreSQL. O servidor saiu igual ao contrato, em cerca de 30 segundos.

**Igual na primeira tentativa é motivo para duvidar.** Então o servidor ganhou 8 defeitos, um de cada vez: uma senha no log, nenhuma repetição, um limite errado de dias, e outros. A comparação notou todos.

**A biblioteca tem mais do que este servidor usa.** Ela traz um servidor web e outros pacotes, então fica em um grupo próprio no `pyproject.toml`: a imagem do consumer não a recebe. O log dela fica desligado, já que tem outro formato, e poderia ter o que o assistente mandou.

**Com o catálogo inteiro** neste contêiner, três perguntas de uma vez receberam cada uma a sua resposta, também com uma delas cancelada no meio. O servidor usou 93 MB de memória no pico.

**O contrato ganhou três detalhes** que não tinha: o que o log diz quando uma resposta é grande demais, quando um evento não existe, e depois de um erro que ninguém esperava.

**Não verificado:** um assistente de verdade, e o PostgreSQL em uma máquina diferente da do servidor.

## O servidor em Go

28/12/2026. O segundo servidor está em [`go/internal/mcpserver/`](../../go/internal/mcpserver/server.go). Ele saiu igual ao contrato na mesma comparação, e igual ao de Python. A primeira rodada achou duas diferenças:

- **Depois de um sinal,** a biblioteca esperava a pergunta terminar. Agora o servidor sai na hora, também quando ninguém lê a resposta.
- **`idempotentHint`,** que diz que chamar uma ferramenta de novo não muda mais nada. A biblioteca em Go sempre o escreve, e o contrato não o tinha. Agora o contrato diz que ele é verdadeiro, nas sete ferramentas.

**Algumas linhas nunca chegam à biblioteca.** A biblioteca em Go responde a vários pedidos em uma linha, põe outro caractere no lugar do que não é UTF-8, e sai depois de uma linha que não é JSON. O contrato diz que nada disso pode perguntar algo ao PostgreSQL. Então um pequeno leitor nosso só deixa passar as linhas com um pedido bom, de até 64 KiB cada uma.

**O de Python não segue esta regra em tudo.** A procura por essas linhas mostrou que uma linha que não é UTF-8, ou que tem mais de 64 KiB, ainda vira uma pergunta ao PostgreSQL. Os valores são conferidos como sempre, então nada perigoso passa, mas não é o que o contrato diz. A comparação também ainda não vê isso.

**O servidor ganhou 12 defeitos,** um de cada vez. Os testes em Go ou a comparação notaram 11. No último, duas perguntas usavam a conexão ao mesmo tempo, e nada notou. Agora um teste nota.

**Com o catálogo inteiro** neste contêiner, e uma de três perguntas cancelada no meio, as outras duas respostas vieram, e o servidor usou 13,5 MB de memória no pico.

**Não verificado:** um assistente de verdade, e o PostgreSQL em uma máquina diferente da do servidor.

## Uma correção no de Python

28/12/2026. O servidor em Python agora pula uma linha que não é UTF-8, ou que tem mais de 64 KiB, como o contrato diz. A comparação veio primeiro: as linhas estranhas dela agora têm uma pergunta boa dentro, e o log precisa mostrar que o PostgreSQL nunca a recebeu. Ela notou os dois defeitos no de Python, e nada no de Go.

**Ninguém viu antes porque** as linhas estranhas da primeira comparação não pediam nada que pudesse chegar ao PostgreSQL. Então elas só mostravam que o servidor continuava.

**Mais tarde, no mesmo dia, o `NaN` também.** A sessão do JSON em Rattle notou que a biblioteca do Python aceita `NaN` e `Infinity`, que não são JSON. Uma pergunta em uma linha assim chegava ao PostgreSQL, contra o contrato. Era uma das permitidas, com valores bons. Agora o servidor pula essas linhas. A comparação tem uma delas, e percebeu o defeito antes da correção. O de Go estava certo.

## As consultas começam com SELECT

28/12/2026. O cliente em Rattle só aceita uma pergunta que começa com `SELECT`, e as oito consultas do contrato começavam com um comentário, seis delas com um `WITH` depois dele. Isso foi notado na preparação da sessão do cliente em Rattle, depois dos servidores em Python e em Go. O `WITH` e o comentário foram para dentro do `SELECT`, e a especificação em Rattle fica como estava.

Com o catálogo inteiro, na mesma máquina de antes, as antigas e as novas deram as mesmas respostas a 11 perguntas, com os dois modos que o PostgreSQL tem de planejar. Os tempos são os mesmos, fora o ruído: no máximo 26 ms a mais, em uma pergunta de 209.

## O script do ensaio

28/12/2026, no contêiner na nuvem. O `scripts/rehearse_mcp.py` faz a parte sem IA do [ensaio](../plan.pt-BR.md#um-ensaio-dos-servidores-mcp), antes de existir um servidor em Rattle. Isto não é o ensaio: ele terá os três servidores, e só os números dele vão para `measurements/`.

**Ele pergunta o que um assistente perguntaria,** do maior terremoto da semana às contagens de todos os tempos, três vezes em cada versão do protocolo. A resposta certa vem de outro SQL, mais simples, e o resto é calculado em Python. Depois vêm todos os valores errados do contrato e as linhas estranhas. Por último, o PostgreSQL reinicia, para, e para no meio de uma pergunta, com todos os servidores ali.

**Com o catálogo inteiro, o de Python e o de Go passaram:** 19 perguntas, todas certas e com os mesmos bytes nos dois, e as tabelas como estavam. A resposta mais lenta levou 1,1 segundo, com testes rodando ao lado. O de Go usou no máximo 17 MB de memória, e o de Python, 93. Esses tempos são de uma máquina compartilhada, e não dizem qual é o mais rápido.

**Os erros estavam no script:**

- Uma resposta errada desligava a comparação dos bytes. Um servidor que mente de propósito, nos testes, mostrou isso.
- Ele tomava uma linha certa do log por errada. Se o servidor se conecta de novo enquanto o PostgreSQL termina de parar, é o próprio PostgreSQL que recusa, com o código `57P03`. A frase para o assistente é a mesma.

**Não verificado:** servidores em contêineres, cuja memória o script não vê. Isso vem com as imagens deles.

## O cliente em Rattle, com várias perguntas

28/12/2026, no mini PC. O `open` recebe uma lista de perguntas, e o `read` escolhe uma pelo nome ([decisão 67](../adr/0067-many-questions-by-their-names.pt-BR.md)). O consumer usa o mesmo cliente, então as provas dele também mudaram, e a sua imagem pública também muda.

**Foi rápido.** Entre a primeira linha da especificação e o primeiro build com todas as provas, passaram menos de 20 minutos. As provas do socket, do login e da transação só tiveram de levar um campo a mais. Nenhum contrato ficou mais fraco.

**O que travou:**

- **Uma lista que vive tanto quanto o programa.** A conexão do consumer guarda a sua lista, então a lista não pode ser da função que a abre. O compilador pediu `const_eval` na regra do crate. Com isso, os fatos da prova mudaram de lugar, e uma prova teve de dizer o nome da lista de comandos.
- **Um lema que o `grind` não achou:** dois textos que o programa vê como os mesmos são iguais. Por indução, levou poucas linhas.
- **Um erro no servidor falso,** e não no cliente. Ele respondia por uma pergunta a menos do que o cliente tinha preparado, e o cliente recusou, como devia.

**O código foi quebrado de propósito, 13 vezes,** como fazer sempre a primeira pergunta, comparar só o tamanho do nome, ou conferir só a primeira pergunta da lista. Todas foram recusadas. Uma delas, enviar o nome que chegou antes de procurá-lo, foi recusada só porque faltava um campo na prova, então vale menos como evidência.

**Os bytes do consumer são os mesmos.** Que a pergunta dele tem o nome `question`, e que nenhuma outra sai, está provado. Que os comandos não mudaram está só testado: o programa de antes e o de agora leram os mesmos dois tópicos, e os 748.414 bytes que cada um enviou ao PostgreSQL foram iguais. As mensagens do login ficaram de fora, porque mudam a cada vez.

**Com um PostgreSQL 19 real:** duas perguntas em qualquer ordem e repetidas, também antes de um lote, um nome que não existe, o nome de um comando, e o erro `42P05` para um nome que vem duas vezes.

**Não verificado:** oito perguntas de uma vez, que vêm com o servidor.

## A leitura de JSON em Rattle

28/12/2026, no mini PC. O `rattle/json` transforma uma linha em um valor, ou diz que ela não é JSON ([decisão 68](../adr/0068-json-has-no-limit-of-depth.pt-BR.md)). Ele não sabe nada de MCP, e não faz IO. Escrever JSON vem em outro pull request.

**A especificação tem duas partes.** Uma diz como o JSON pode ser escrito, com cada escolha que a RFC deixa, e sem nenhum leitor. A outra diz o que cada passo do programa faz. O código é provado contra a segunda, e a segunda contra a primeira, nos dois sentidos: o que foi lido estava escrito assim, e o que está escrito assim é lido. A primeira parte não mudou para uma prova passar.

**O que travou:**

- **Um valor com outros valores dentro.** O AnTT não aceita um tipo com uma lista dele mesmo dentro. Os valores, os itens de uma lista e os nomes de um objeto viraram três tipos, e cada um usa os outros.
- **Um laço não tem listas dentro de listas,** e a gramática tem. O que ajudou foi provar por quantos passos faltam, e não por quão fundo é o valor.
- **O fim de um `Vec`.** A especificação de um passo o dizia de um jeito diferente do da biblioteca, e a prova ficava longa à toa. Com as palavras da biblioteca, ficou curta.

**O código foi quebrado de propósito, 65 vezes,** como um zero no começo de um número, uma lista que termina com `}`, metade de um par, um limite de 128 listas, ou o `find` dando o primeiro de dois nomes. Em 7 delas, a especificação dos passos foi quebrada do mesmo jeito que o código, para que só a gramática pudesse notar. As 65 foram recusadas. Umas 20 valem menos como evidência: a prova deixou de caber no texto novo, o que diz menos do que uma meta falsa.

**Com o JSON do Python:** 300.000 linhas sorteadas, um terço delas boas, deram a mesma resposta e o mesmo valor nos dois. O programa para isso foi descartável. Os 114 exemplos de `testdata/json-v1.json` foram escritos à mão, e ficam. Em 11 deles, o Python aceita o que o Rattle recusa, como `NaN` e metade de um par.

**O tempo dobra quando a linha dobra,** de 64 KiB a 8 MiB, em dez tipos de linha. Uma linha de 64 KiB levou no máximo 2 ms. A memória foi de no máximo 48 bytes para cada byte da linha, com uma linha só de `[`.

**Os erros estavam no que mede e no que quebra:** os primeiros números da memória contavam parte da memória do programa em Python que o iniciava, e três dos programas quebrados não estavam quebrados como deviam. Tudo isso foi refeito.

**A imagem do consumer continua a mesma.** O CI não compara mais o `rattle/json` com ela. Um teste segue tudo de que o consumer é feito, e falha se chegar lá. Ele foi visto falhando, com uma dependência falsa.

**Não verificado:** um assistente real, e outras máquinas.

## Os tipos do que é lido de JSON

28/12/2026, no mini PC. Escrever JSON precisa de textos em UTF-8 e de números que sejam números, também quando eles vêm de `read`. Agora os tipos do `rattle/json` garantem as duas coisas: um texto é uma `String`, e um número tem um tipo próprio, com os bytes privados ([decisão 68](../adr/0068-json-has-no-limit-of-depth.pt-BR.md)).

**O risco era recusar uma linha boa.** O `read` confere cada texto ao guardá-lo, então era preciso provar que essa conferência nunca falha em uma linha em UTF-8. Uma linha só é cortada em bytes ASCII, como a aspa e a barra invertida, e eles nunca ficam no meio de um caractere. A ideia veio de quem mantém o projeto. A prova levou três tentativas, e está em `lemmas/Utf8.antt`. O modo como o JSON pode ser escrito não mudou, e o `read` continua sem recusar nenhuma linha boa.

**O que travou:** quando um nó guarda um tipo nosso, ele ganha mais um argumento na especificação. Um nome curto resolveu, mas mudou muitas linhas dos lemas que não dizem nada de novo.

**O script que quebrava o código estava errado.** Os 65 programas da seção acima foram julgados por um script que procurava uma linha que o Bazel nunca imprime, então ele nunca poderia dizer "aceita". Uma cópia sem defeito mostrou isso. As 65 foram refeitas, sobre o mesmo código. Agora a resposta vem do registro que o Bazel grava para cada alvo. As cópias sem defeito passam pelo mesmo script e pelo mesmo comando, e foram aceitas. As 65 foram recusadas, então o número continua igual. Os motivos:

| | As 65 | 14 novas, sobre os tipos |
|---|---|---|
| Um objetivo não foi provado | 50 | 9 |
| A prova só deixou de caber no texto novo | 15 | 5 |
| O código não compilou | 0 | 0 |

A segunda linha vale menos como evidência. A seção acima dizia umas 20, contadas à mão. Aqui uma regra só decide: conta como objetivo apenas quando o compilador diz que ele não foi provado.

**As outras bibliotecas não usaram esse script.** Cada biblioteca tinha o seu. Nas saídas antigas, os do cliente do Kafka e do consumer foram vistos aprovando código. Para estas, está **não confirmado**, e nada foi refeito: `wire`, `crc32c`, `codec`, `line`, `pg_codec`, `session`, `pg_client`, `scram`, `log` e `event`.

**Mais dois erros, vistos a tempo:** a primeira rodada das 14 usou um código que o Bazel recusava, e as primeiras linhas sorteadas usaram o programa antigo. As duas coisas foram refeitas.

**Com o JSON do Python:** 300.000 linhas sorteadas deram a mesma resposta e o mesmo valor. Os exemplos agora são 116, com dois sobre caracteres de 2 a 4 bytes.

**O tempo, antes e depois,** alternando os dois, com 1 MiB: um texto só de `é` foi de 3,0 para 3,6 ms, e uma linha só de `[` ficou em 32 ms. Com 8 MiB, o texto foi de 22 para 30 ms. O tempo continua dobrando com o tamanho. A maior memória continua sendo de 48 bytes para cada byte da linha.

## As quebras antigas, conferidas de novo

28/12/2026, no mini PC. A seção acima deixou dez bibliotecas como **não confirmado**: ninguém sabia se o script que as quebrou poderia dizer "aceita". Quem mantém o projeto pediu para conferir isso antes da escrita do JSON.

**Confirmadas pelas saídas antigas,** em que o mesmo script que recusou as quebras também aceitou algum código:

- `log` e `event`: uma cópia sem defeito foi aceita, em todas as rodadas.
- `scram`, menos o base64: o SHA-256 com o código certo aprovado pelo Bazel, o HMAC e o PBKDF2 com uma quebra, e as mensagens do login com três. Nessas quatro quebras, o código e a definição tinham o mesmo erro. A prova aceitou, e um teste recusou.
- `session` e `pg_client`, só nas quebras do login. As do `COMMIT` usaram outro script, que nunca foi visto aceitando nada.

O diário da fase 2 conta que a prova da `codec` aceitou um `Vec::with_capacity(count)` de 24 GiB. Aquilo foi um comando à parte, e não o script das outras quebras dela, então não confirma nada sobre elas.

**Refeitas:** 56 programas, em uma cópia fora do repositório, cada biblioteca com uma cópia sem defeito no mesmo caminho. As 8 cópias sem defeito foram aceitas, e os 56 programas foram recusados:

| Biblioteca | O que foi quebrado | Um objetivo não foi provado | A prova só deixou de caber |
|---|---|---|---|
| `wire` | Um varint acima de 32 bits aceito, o maior deles recusado, um byte a mais ou a menos, dois bytes trocados, um número negativo errado por um, e 128 em um byte só | 7 | 0 |
| `crc32c` | Um começo errado, sem o complemento no fim, um deslocamento de 7, um índice módulo 255, um valor errado na tabela, e os bytes zero pulados | 4 | 2 |
| `codec` | Um CRC errado aceito, um byte que sobra depois dos registros, dois limites de uma contagem, a compressão lida de 2 bits, o menor lote recusado, e um magic de 1 aceito | 7 | 0 |
| `line` | O socket esquecido, ou fechado duas vezes, um prazo que recomeça, em dois lugares, ou que é visto tarde demais, um socket ligado ao seu próprio endereço, e uma mensagem cortada entregue como inteira | 6 | 1 |
| `pg_codec` | Bytes que sobram depois do texto, um tamanho de 3, dois limites errados por um, dois-pontos lidos como dígito, `ROLLBACK` lido como `COMMIT`, e uma transação que falhou lida como aberta | 7 | 0 |
| `session` | Um `COMMIT` perdido como "não salvo", `ROLLBACK` como salvo, `UPDATE 0` aceito, `PANIC` como "não salvo", uma transação que falhou e continua, uma resposta a mais, qualquer assinatura do servidor aceita, e a entrada sem assinatura | 8 | 0 |
| `scram` | Seis no base64, como um texto errado aceito e todo texto recusado, e a assinatura do servidor calculada com a chave errada | 6 | 1 |
| `pg_client` | "não se sabe" dito como "não salvo", em três lugares, "não salvo" dito como salvo, uma conexão usada de novo quando não pode, um limite errado por um, e uma conversa sem prazo | 5 | 2 |
| No total | 56 programas, e nenhum falhou só por não compilar | 50 | 6 |

**Então nenhum buraco foi encontrado nessas especificações.** Nada em `rattle/` mudou, e não há imagem nova.

**O que isto não diz:**

- Um objetivo sem prova mostra que o build recusa aquele programa, e não que o objetivo é falso. Na `line`, duas quebras do prazo e o segundo `close` acrescentam uma chamada, e os objetivos que sobram são os dessa chamada.
- As outras quebras dos diários das fases 2 e 4 nessas bibliotecas não foram refeitas. Os números das métricas são os daquela época.
- Os scripts do `client` e do `consumer` já tinham sido vistos aprovando código, e não foram conferidos rodada por rodada.

## Outra ordem para os consumers

28/12/2026. O PostgreSQL que o ensaio da fase 5 deixou no mini PC não existe mais, e o ensaio dos servidores MCP precisa das tabelas dele. Então o catálogo inteiro tem que ser carregado de novo, no fim desta fase. Quem mantém o projeto mudou a ordem das execuções: antes era Go, Python e Rattle, e agora é **Rattle, Python e Go**.

**Isso pode responder uma pergunta da fase 5.** O PostgreSQL escreveu o dobro no disco na execução do Go, que também foi a primeira. Se a primeira escrever mais de novo, e for o Rattle, a causa é o lugar na fila. Se ainda for o Go, a causa está no jeito como ele pede. É uma execução de cada, então mostra o caminho, e não prova. A imagem em Rattle também é mais nova que a da fase 5.

A carga ainda não foi feita.

## A escrita de JSON em Rattle

28/12/2026, no mini PC. Agora o `rattle/json` também escreve: ele cria valores, copia uma parte de um que foi lido, e escreve uma linha ([decisão 69](../adr/0069-json-is-written-from-values.pt-BR.md)).

**Provado:** o que o `write` dá é JSON do mesmo valor, em UTF-8, pela mesma gramática que o `read` segue. Essa gramática não mudou. Então o `read` devolve o valor. A linha não tem byte abaixo de 32. Os dígitos de um inteiro são os daquele inteiro. Nenhuma função pede nada a quem chama, e o `write` não pode falhar.

**O que ajudou:** dizer primeiro quais bytes o programa escreve, em uma definição curta, e depois provar duas coisas separadas: que o laço os escreve, e que eles são JSON. O laço tem uma pilha das listas que não terminaram, e o que vale em cada volta é que os bytes até ali, seguidos dos que faltam, são a linha inteira. A biblioteca do Rattle já escreve um inteiro em decimal, com prova, então nada disso foi escrito aqui.

**O que travou:** pouco. Um teste não pôde levar a própria prova de que o `read` devolve o valor, porque as provas da biblioteca não podem citar uma função que só existe nos testes. Essa prova é um lema, o `gets_back`, a partir do que as duas funções prometem.

**A revisão dos comentários achou uma promessa sem prova:** o do `write` dizia que não há espaços fora dos textos, e o contrato dele não dizia. Agora diz.

**O código foi quebrado de propósito 24 vezes,** como uma aspa sem escape, uma quebra de linha na linha, nenhuma vírgula depois de uma lista, uma lista que conta um nó a mais, ou um inteiro sem o sinal. Todas foram recusadas, e a cópia sem defeito, no mesmo caminho, foi aceita:

| | 24 programas |
|---|---|
| Um objetivo não foi provado | 23 |
| A prova só deixou de caber no texto novo | 1 |
| O código não compilou | 0 |

Uma primeira rodada teve 22, e em 3 delas a prova só deixou de caber. Uma era a da quebra de linha no fim. Mais duas foram acrescentadas, e todas foram refeitas com o código final.

**Com o JSON do Python:** 300.000 linhas sorteadas, umas 100.000 delas boas, foram lidas, copiadas e escritas. O Python achou o mesmo valor em todas, e os bytes foram os que ele escreve. O programa para isso foi descartável. Nos testes que ficam, cada exemplo bom de `testdata/json-v1.json` e as ferramentas dos servidores MCP passam pelo mesmo caminho. Os inteiros têm testes para o zero e para as duas pontas de um `i64`.

**O tempo e a memória para escrever um texto de 1 MiB,** sem mais nada pesado rodando:

| O texto | A linha | Tempo | Maior memória do programa |
|---|---|---|---|
| Só `a` | 1 MiB | 2,5 ms | 3,5 MiB |
| Só aspas | 2 MiB | 7,2 ms | 4,5 MiB |
| Só caracteres de controle | 6 MiB | 10,7 ms | 8,5 MiB |

O tempo dobra quando o texto dobra, de 512 KiB a 4 MiB.

**Os textos são movidos, e não copiados:** colocar um valor dentro de 1.000 listas e objetos, um depois do outro, levou cerca de 1,2 ms com um texto de 2 bytes, de 1 MiB e de 4 MiB. Os nós, sim, são movidos em cada nível, então 3.000 níveis levaram 8 ms, e não 4. As respostas do servidor têm poucos níveis.

**Não verificado:** um assistente de verdade, e outras máquinas.

## O que uma linha pede, em Rattle

28/12/2026, no mini PC. O `rattle/tremor_mcp` recebe uma linha do assistente e diz o que ela pede: uma chamada de ferramenta, um pedido que a própria biblioteca responde, um erro, ou nada ([decisão 70](../adr/0070-which-error-comes-first.pt-BR.md)). Ele não sabe nada de terremotos nem de ferramentas, e não faz entrada nem saída. A escrita das respostas vem no próximo pull request.

**A especificação é uma tabela,** com uma fileira para cada decisão e os seis passos dos erros. Ela fala do valor da linha, e não diz como o programa o procura.

**Provado:** cada linha recebe a decisão da sua fileira, e nenhuma linha cabe em duas. Então o programa não pode escolher, e a ordem dos erros faz parte da prova. O `id`, o nome e os argumentos que ele entrega são os da linha. Uma linha que não é JSON e uma notificação não recebem nada. A conversa só começa com um `initialize` bom. O `decide` nunca entra em pânico, e sempre termina.

**O que travou:** pouco. A parte mais longa é o lema de que nenhuma mensagem tem duas decisões, com um caso para cada passo. Ele é só sobre a tabela, e não sobre o programa.

**A prova passou cedo, então houve desconfiança.** O código e a tabela foram quebrados de propósito:

| | 48 programas, com o código ou a tabela errados |
|---|---|
| Um objetivo não foi provado | 42 |
| A prova só deixou de caber no texto novo | 6 |
| O código não compilou | 0 |

Todos foram recusados, e a cópia sem defeito, no mesmo caminho, foi aceita. Os 6 são uma evidência mais fraca: neles, só a tabela foi quebrada, e o lema sobre ela deixou de caber.

**Uma prova não vê uma tabela errada do mesmo jeito que o programa.** Então mais 6 tiveram o mesmo erro nos dois, como uma chamada antes do `initialize`, um nome errado para as capacidades, ou `1.5` como `id`. A prova aceitou os 6, como esperado, e os testes recusaram os 6.

**Os testes têm linhas que este projeto não escreveu.** O `scripts/capture_mcp.py` guarda o que os clientes oficiais em Python e Go escrevem em cada versão, com um pequeno programa em Go só para isso. As linhas foram as mesmas com o nosso servidor em Python e com o em Go. Outras 98 linhas, feitas à mão, têm o que nenhum cliente escreve. O nome do cliente nas linhas é `example`, e um teste confere que não há mais nada ali.

**No nosso servidor em Go, um `id` de `1.5` vira `1`, e um de 2^63 vira negativo.** Isso vem da biblioteca oficial, e não foi mudado.

**Um erro no trabalho:** a primeira rodada das quebras levou 8 minutos, em um comando só. A das 6 levou cerca de um minuto.

**Não verificado:** um assistente de verdade, e uma linha de muitos megabytes, cujo limite é do servidor.

## As respostas do MCP, em Rattle

28/12/2026, no mini PC. Agora o `rattle/tremor_mcp` também escreve as respostas ([decisão 71](../adr/0071-an-answer-is-what-a-reader-finds.pt-BR.md)). O nome do servidor, as instruções, as ferramentas e o texto de cada resposta vêm de quem usa a biblioteca.

**Provado:** toda resposta tem o `id` do seu pedido, e o que não tem um `id` bom, como uma notificação, nunca recebe uma. Cada erro tem o código do seu motivo. Quem lê a resposta de uma ferramenta encontra os bytes que o servidor entregou. Cada resposta é uma linha, sem byte abaixo de 32. Nada do que foi provado sobre o `decide` mudou.

**O que travou:** nada nas provas do programa, que passaram de primeira. A especificação diz o que quem lê encontra em cada nome, e todos os nomes são fixos, então o verificador só precisa calcular.

**Por isso o código foi quebrado de propósito 36 vezes,** como um `id` perdido, `isError` em uma resposta boa, ou os nomes da versão nova em uma resposta antiga. Todas foram recusadas, cada uma por um objetivo que não foi provado, e a cópia sem defeito foi aceita. Mais 6 tiveram o mesmo erro no código e na especificação: a prova aceitou as 6, como esperado, e os testes recusaram as 6.

**As respostas de Go e de Python foram capturadas,** com um PostgreSQL só delas e as linhas do contrato: 30 linhas nas duas versões, uma delas uma notificação. Elas são iguais às nossas, menos no que o [contrato](../mcp.pt-BR.md) deixa livre:

| Fora da comparação | Motivo |
|---|---|
| O nome do servidor e a versão dele | Cada servidor tem o seu |
| `ttlMs` e `cacheScope` | A biblioteca de cada linguagem os escolhe. O Go diz `public` e o Python `private`, e o Go os escreve também na versão antiga |
| `supportedVersions`, e `supported` no `-32022` | São as versões que cada biblioteca fala: o Go diz cinco, e o Python uma |
| `listChanged` | O Python diz que a lista de ferramentas não muda, e o Go não diz nada |
| `isError` quando é falso | O Python o escreve, e o Go não |
| A mensagem de um erro do protocolo, e os dados dele, menos o `requested` | Só o código é o mesmo nos três |
| A hora em `data_freshness` | Cada servidor foi perguntado em outro momento |

A ordem dos nomes também não conta.

**Os modelos oficiais de Python aceitam todas as nossas respostas,** as de cima e as das linhas feitas à mão. Para uma chamada, a verificação geral da biblioteca aceita também uma resposta sem `content`, porque uma chamada pode ter outro tipo de resultado. Um teste que tira cada nome mostrou isso, e agora cada resposta passa pelo modelo exato do seu método.

**Um erro no trabalho:** o primeiro teste pedia as ferramentas como valores separados, e o `rattle/json` não sabe separar uma lista. O servidor vai ler as ferramentas de um arquivo, então agora ele entrega a lista inteira.

**Não verificado:** um assistente de verdade. A biblioteca não confere se as ferramentas são o que o MCP pede.

## O que o servidor MCP em Rattle pergunta e diz

28/12/2026, no mini PC. O `rattle/mcp` tem tudo do servidor que não precisa de IO: o que cada ferramenta recebe, qual pergunta vai ao PostgreSQL e com quais valores, o que um erro do PostgreSQL quer dizer, as linhas do log e as configurações. A conexão, a entrada e a saída vêm no próximo pull request.

**A especificação são as tabelas do [contrato](../mcp.pt-BR.md),** e não diz como o programa lê. Por exemplo, um texto é uma data se é uma data do calendário escrita em uma das duas formas. O programa faz o contrário: adivinha a data pelos dígitos, escreve-a de novo e compara.

**Provado:**

- Cada valor é bom só se a tabela diz, e o que vai ao PostgreSQL é o que a tabela diz. A frase é a do primeiro problema, na ordem do contrato.
- O que uma ferramenta recebe tem um resultado só: sempre a mesma pergunta, ou sempre a mesma frase. O que é bom nunca é recusado.
- Uma pergunta é uma entre oito. Os valores dela vão separados do SQL, são tantos quantos a consulta espera, e cada um é do tipo certo. Todas as consultas começam com `SELECT`.
- Cada linha do log tem o seu texto e o seu nível. Uma linha é feita de um tipo que não tem lugar para uma senha, um valor do assistente, uma resposta ou um texto do PostgreSQL. De um erro, só o código segue, e só se tem 5 letras maiúsculas ou dígitos.
- Nada aqui entra em pânico, e tudo termina.

**O que travou:** pouco. A tática padrão provou quase tudo. À mão vieram os números decimais, o laço que pega os valores em ordem, e os lemas sobre o resultado único. Uma lista de valores não tinha prova de que serve aos tipos da sua consulta, e só a leitura do código mostrou isso, então ela ganhou um lema próprio.

**Por isso o código foi quebrado de propósito:**

| | 55 programas, com o código ou a tabela errados |
|---|---|
| Um objetivo não foi provado | 49 |
| A prova só deixou de encaixar no texto novo | 6 |
| O código não compilou | 0 |

Todos foram recusados, e a cópia sem defeito foi aceita em cada rodada. Os 6 são uma evidência mais fraca, então cinco deles foram quebrados de novo de outro jeito, e aí um objetivo não foi provado. O outro é uma consulta que espera um tipo errado, que o lema novo recusou. Mais 6 tiveram o mesmo erro no código e na tabela, como o `limit` até 1000: a prova aceitou os 6, como esperado, e os testes recusaram os 6.

**A revisão achou mais um buraco.** Com o SQL de duas consultas trocado, a prova e os testes aceitavam o programa, porque uma prova não sabe qual texto é o certo para cada nome. Agora um teste compara o SQL de cada nome com o seu arquivo, e o recusa.

**Testado:** os 107 casos do contrato, as configurações que os consumers também usam, e todas as frases da página. O `scripts/rattle_testdata.py` faz as cópias, e um teste em Python falha se uma cópia está velha. O SQL e o `tools.json` ficam dentro do programa, e um teste os compara com o contrato, byte por byte.

**Uma cópia pequena do código do consumer.** As regras da senha, da porta e das palavras de cada código do PostgreSQL são as do `rattle/consumer`, que não pode ser usado aqui sem trazer o Kafka junto, e que não muda neste passo, porque isso pediria outra imagem pública. Os mesmos exemplos testam os dois. O calendário do `log` foi copiado do mesmo jeito, duas funções curtas, e provado com a regra do `log`. **Para a revisão geral:** decidir se eles se juntam.

**Também para a revisão geral:** quando ninguém mais lê a sua saída, o servidor em Python escreve `broke: BrokenPipeError` depois de `stopped: the input ended`. O de Go não escreve.

**Erros no trabalho:** a primeira rodada de programas quebrados levou quase 8 minutos, porque uma pasta nova faz o Bazel provar de novo a biblioteca padrão inteira do Rattle. As seguintes tiveram 8 programas cada, na mesma pasta.

**Não verificado:** um PostgreSQL de verdade, que vem com o programa. O CI não tem o compilador do Rattle, então não prova nem testa esta pasta, e só confere as cópias e os comentários dela.

## O servidor MCP em Rattle, o programa inteiro

28 e 29/12/2026, no mini PC. O `rattle/mcp` agora lê a entrada, pergunta ao PostgreSQL e responde, e o `rattle/mcp/program` é o executável. A [decisão 72](../adr/0072-when-the-mcp-server-in-rattle-leaves.pt-BR.md) diz quando ele sai.

**Provado, para todas as chamadas de sistema do processo, desde a primeira, e em qualquer momento:**

- Uma pergunta só vai ao PostgreSQL por uma linha que veio na entrada, que é uma chamada boa de uma ferramenta que existe, com argumentos bons. Ela é a pergunta desses argumentos.
- Ela vai no máximo duas vezes, e a segunda só se a conexão caiu depois da primeira.
- As linhas são tratadas na ordem da entrada, e cada resposta sai inteira antes da próxima linha. O texto de uma resposta boa é o que o PostgreSQL deu, byte a byte.
- Depois de um erro do cliente não sobra conexão, e a que existe no fim fecha uma vez. Nada entra em pânico.

`specs/Serving.antt` e `specs/Running.antt` dizem isso, e podem ser lidos com o [contrato](../mcp.pt-BR.md) ao lado.

**Só testado:** os tempos, os códigos de saída, qual linha do log sai, que o servidor sai, e que o Linux e o PostgreSQL fazem o que dizem. O `scripts/check_mcp.py`, que é novo, tem 28 casos: uma entrada em pedaços, em um arquivo e em um terminal, linhas de 64 KiB e de 64 MiB, uma saída e um log que ninguém lê, descritores fechados, e um fim no meio de uma pergunta. Com 20 respostas de quase 1 MiB, o servidor usou no máximo uns 5 MiB de memória. A primeira resposta veio em no máximo 18 ms.

**Os três servidores respondem o mesmo** no `compare_mcp.py`. Um passo dele teve de mudar. A pergunta de mais de 5 segundos vinha quando não havia conexão aberta, com uma tabela trancada. O de Rattle prepara todas as perguntas quando se conecta, então a tranca parava a conexão, e a frase era outra. Agora uma pergunta boa vem antes da tranca.

**O que travou:** a afirmação sobre o programa inteiro foi recusada no começo, porque um `main` com a marca `#[unconfined]` não pode prometer nada. Sem a marca ele pode, porque o que ele chama diz o que faz. O resto foi demorado, mas nada precisou ficar mais fraco.

**Então o código foi quebrado de propósito, 48 vezes:**

| | 48 programas, com o código errado |
|---|---|
| Um objetivo não foi provado | 22 |
| A prova só deixou de encaixar no texto novo | 13 |
| O tipo da conexão recusou | 1 |
| A prova aceitou | 12 |

A cópia sem mudança foi aceita em cada rodada. Os 13 da segunda linha são uma evidência mais fraca, e 7 dos erros foram feitos de novo de outro jeito. Os 12 que a prova aceitou são sobre o que ela não diz, como um código, um tempo ou uma linha do log. Juntas, a verificação nova e a comparação viram 11 deles. O outro não mudava nada: o servidor olhava se a entrada tinha acabado antes de perguntar, e o cliente do PostgreSQL já não envia nada nesse caso. Então esse código saiu, e um caso novo testa isso.

**Erros no trabalho:**

- O programa não escrevia `started: waiting for questions`. A prova não vê as linhas do log, e a comparação viu.
- O servidor dizia `the answer is too large` também para uma linha do banco que diz ter menos de 4 bytes. Quem mantém o projeto achou isso na revisão. Agora o tamanho tem de passar do limite, no código e na especificação, e um teste tem o caso.
- A verificação nova esperava sem fim por um servidor que nunca lê. Um servidor inventado, que não faz nada, mostrou isso.
- A mesma verificação fechava um pipe duas vezes, e às vezes a segunda fechava o de outro grupo. Ela falhava só às vezes, cada vez em outro lugar.

**Para a revisão geral:** o servidor em Python ainda rodava depois de 20 segundos em dois casos: com a entrada aberta e ninguém para ler a sua saída, e com a saída cheia depois do fim da entrada. O de Rattle sai na hora no primeiro caso, e depois de 5 segundos no segundo. Quando o terminal fecha, o de Python escreve `broke: ExceptionGroup`.

**Não verificado:** um assistente de verdade. Ainda não há uma imagem pública deste servidor, e o CI não tem o compilador do Rattle, então não o prova nem o roda.

## A revisão geral

29/12/2026. A `ponytail-audit` leu o que esta fase trouxe, antes das imagens. Não encontrou dado perdido, segredo nem SQL montado com texto. Pull requests pequenos corrigem o que ela encontrou.

### Os servidores em Go e Python que não saíam

**O de Go também tinha o defeito.** Com a saída cheia e ninguém para ler, ele ainda rodava 20 segundos depois do fim da entrada, como o de Python. Só sabíamos deste: o `scripts/check_mcp.py` foi feito para o servidor em Rattle, e ninguém o tinha rodado com os outros dois. Cinco servidores deixados assim seguraram as 5 conexões do `tremor_mcp`, e o sexto respondeu `the database did not answer`.

**Agora eles saem,** como diz o [contrato](../mcp.pt-BR.md#o-protocolo). O de Python também sai na hora se quem lia foi embora e a entrada está aberta. Ele mesmo escreve as suas respostas, em pedaços, e olha o fim da entrada enquanto espera, já que a biblioteca pode ficar presa antes de ler até lá. Em Go, um limite de 5 segundos começa no fim da entrada.

**Testado:** uma saída cheia, um leitor que foi embora e milhares de linhas erradas cujas respostas ninguém lê. O `broke: BrokenPipeError` não aparece mais.

**Ficaram como estão, as últimas respostas:** chegaram nove perguntas sobre as tools, a saída estava cheia, a entrada terminou, e só então alguém leu. O de Rattle deu as nove respostas. Em três execuções, os outros dois deram no máximo três, e às vezes nenhuma. O contrato deixa cada servidor fazer do seu jeito aqui, e um assistente que fechou a entrada já não espera respostas. Por isso o `scripts/check_mcp.py`, feito para o de Rattle, diz `WRONG` nesse caso para os outros dois.

**Deixado como está:** o `broke: ExceptionGroup`, quando o terminal do de Python fecha. É só uma linha do log, e o servidor sai.

### Um Kafka que não subiu, e não deixou rastro

No CI do servidor em Rattle, o `test_a_wrong_client_is_refused`, do cliente do Kafka, [falhou uma vez](https://github.com/nielsencampos/rattle-streaming-poc/actions/runs/52443071788/attempts/1): um dos seus brokers não respondeu em 90 segundos. A segunda execução passou. **A causa não é conhecida,** já que o teste apaga o contêiner, e o log foi junto.

Agora o erro tem o estado do contêiner, que diz se ele terminou ou ficou sem memória, e as últimas 60 linhas do seu log. Isso não corrige a falha: deixa a próxima dizer o que foi. Uma porta que outro programa pegou já está descartada, pelo menos para os brokers que têm uma rede própria, como estes: o Docker a recusa na hora, com outro erro. O CI inicia quatro deles ao mesmo tempo, e um computador com trabalho demais ainda é só uma suspeita.

**Os testes que iniciam o Kafka e o PostgreSQL com o Docker Compose mostram o mesmo,** os de Go e os do producer e do consumer em Python. Em Go, o teste mostra isso depois de qualquer falha, então também quando o Kafka não volta depois de parar, como [aconteceu duas vezes na Fase 5](phase-5.pt-BR.md).

### Pronto para servidores em contêineres, e para sockets

**A memória no ensaio.** O `rehearse_mcp.py` só via os processos que ele iniciava, então, com um servidor em um contêiner, teria medido o comando `docker`. Agora ele dá uma etiqueta ao contêiner, o encontra e lê a memória do programa lá dentro. O servidor em Go, em um contêiner e fora dele, passou no ensaio inteiro com as linhas do contrato, e usou a mesma memória, cerca de 13,9 MB, nos dois.

**Sockets.** Um assistente feito com Node dá ao servidor sockets, e não pipes, como entrada e saída. O `check_mcp.py` tem três casos novos para isso: a entrada termina, ela termina com a saída cheia, e o leitor vai embora com a saída cheia. Os três servidores passam, o de Rattle no mini PC.

### A segunda leitura

2026-12-29. Com as correções da primeira no lugar, o projeto inteiro foi lido de novo, também todas as decisões e as partes da Fase 5 que não tinham mudado. Nenhum evento se perde, muda ou é trocado por um mais velho, e nenhum código descumpre uma decisão. Dois defeitos estavam no producer, os dois com dados que a USGS nunca foi vista mandando:

- **Um número com um expoente além do que o `Decimal` tem,** como `1e9999999999999999999`, encerrava o programa, de novo a cada início enquanto o evento estivesse no feed. Um inteiro de 5.000 dígitos recusava o feed inteiro. Agora só o evento que o tem fica de fora.
- **Um evento cuja mensagem tem mais de 1 MB,** o que pede uns 100.000 IDs, fazia o mesmo, porque a biblioteca do Kafka a recusa. Agora o producer deixa de fora uma mensagem de mais de 900.000 bytes.

As migrações também falhavam com uma `TREMOR_POSTGRES_PORT` vazia, que conta como ausente nos outros programas.

**O resto é texto:** cinco decisões tinham frases que envelheceram, e comentários em Rattle diziam um pouco mais do que a prova, ou o erro errado. Um deles está no cliente PostgreSQL, então o consumer tem uma imagem nova, `phase-6.1`, com o mesmo programa dentro, byte a byte. Um limite não estava escrito: com um terminal como saída, e ninguém para ler, os servidores em Python e Rattle não saíram em 12 segundos depois do fim da entrada, e o de Rattle nem depois de um `SIGTERM`. O Linux diz que há lugar, e depois segura a escrita. O de Go saiu em 5 segundos. Assistentes usam pipes ou sockets, então o código fica como está.

## As imagens dos servidores em Go e Python

2026-12-29. Cada uma tem o seu `Dockerfile`, como as dos consumers. Um assistente a inicia com `docker compose run`, que pega a senha no `.env`, também com as aspas.

**Testado,** em um contêiner na nuvem:

- **Com `docker run`,** os dois são iguais ao contrato inteiro: as respostas, o log e como eles saem.
- **Com o Compose,** todas as respostas também são iguais. Cinco resultados não são, os mesmos nos dois servidores, e eles são do Compose: ele recusa sozinho uma senha vazia e uma porta errada, e depois de um `SIGTERM` sai com o código 130, antes do fim do log. O [contrato](../mcp.pt-BR.md#iniciar-em-um-contêiner) diz isso.
- **Se o comando for morto,** nenhum contêiner fica para trás segurando uma das 5 conexões.

As imagens ainda não são públicas. A do servidor em Rattle, e as novas dos consumers em Go e Python, são o próximo passo.

## A imagem do servidor em Rattle

2026-12-29. O `scripts/build_rattle_image.sh` agora constrói as duas imagens em Rattle, e recebe o nome de uma. As provas não rodaram de novo: `rattle/` é igual, arquivo por arquivo, ao do commit `e05271d`, em que tudo foi provado do zero. A etiqueta da imagem tem o [pull request](https://github.com/nielsencampos/rattle-streaming-poc/pull/168) com essa saída.

O CI baixa a imagem, compara o servidor com o contrato, e falha se uma pasta de `rattle/` que ele usa mudou depois do commit da etiqueta.

## As seis imagens são públicas

2026-12-29. O mantenedor publicou os três servidores e os três consumers com uma tag só, `phase6-pre-rehearsal`, para o ensaio desta fase. A do consumer em Rattle é a mesma da `phase-6.1`, com mais um nome. As outras cinco foram construídas a partir do commit `7aede18`.

| Imagem | SHA-256 |
|---|---|
| `tremor-consumer-rattle` | `sha256:f0e08f6b77cdddf08e027063e455e74f5b39456366ae363fc5e93afeb08c00c7` |
| `tremor-consumer-python` | `sha256:86fe11f38db9a7f3a53629a4a6d6166ba31c46c509e65673ef3e20c8c3be5b71` |
| `tremor-consumer-go` | `sha256:eb12331037733e068db5ea0ca5610000454717b14289168420db59c4590d322f` |
| `tremor-mcp-rattle` | `sha256:fdb2b3032b6a60ef5db98a7bcf85ec9e779e1228b2d8208df53f65aaf3692339` |
| `tremor-mcp-python` | `sha256:11b6de858165d8dc57d8b510ff1a7e3c73ad95008fe66bd5e46f094d4a254370` |
| `tremor-mcp-go` | `sha256:57caeeb51427eb681e25f79035eb034a4b289062be1ab01759cbb7ba83526a10` |

**Dados pessoais:** um contêiner na nuvem baixou as seis sem login, e procurou em cada camada, etiqueta e histórico a pasta pessoal, o nome do computador e o e-mail do mantenedor, tokens do GitHub e senhas. Nada foi encontrado. O código em Python nas imagens é igual ao do projeto.

## O ensaio: a carga

29/12/2026, no mini PC. O mantenedor o executou, e acompanhou pela tela. As três imagens públicas leram o catálogo inteiro de novo, agora na ordem Rattle, Python e Go. **É uma execução de cada um, então não diz qual é o mais rápido.**

**Passou.** Cada um leu os 4.937.093 registros do tópico, salvou 4.762.990 eventos e recusou 174.103, pelos mesmos motivos da Fase 5. Nada se perdeu nem se repetiu, e os três deixaram as mesmas tabelas. O `rehearse.py` diz isso dentro do PostgreSQL, e o [notebook](../../notebooks/rehearsal-phase-6.ipynb), com pandas, sem nenhuma linha diferente.

|  | Rattle, primeiro | Python, segundo | Go, terceiro |
|---|---|---|---|
| Tempo total | 19 min 39 s | 19 min 1 s | 18 min 46 s |
| Registros por segundo | 4.187 | 4.327 | 4.385 |
| Tempo de processador do consumer | 132 s | 724 s | 45 s |
| Pico de memória do consumer | 28 MiB | 128 MiB | 66 MiB |
| Tempo de processador do PostgreSQL | 1.148 s | 1.073 s | 1.099 s |
| Escrito no disco pelo PostgreSQL | 23,5 GB | 11,3 GB | 11,4 GB |
| Tempo de um lote: metade leva até, e 99 em 100 até | 241 e 257 ms | 220 e 246 ms | 229 e 251 ms |
| O lote mais lento | 336 ms | 633 ms | 1.280 ms |

**Corrigido em 29/12/2026:** os bytes gravados no disco estão cerca de três vezes maiores do que o real, porque cada gravação foi contada nas três camadas do disco. As proporções entre as execuções são as que o Docker dá, e o dobro do primeiro a rodar provavelmente também é um erro de conta, como foi, em sua maior parte, nas nove execuções da Fase 7 ([diário](phase-7.pt-BR.md#as-nove-execuções)).

- **O limite ainda é o PostgreSQL,** e os tempos totais ficaram ainda mais próximos: 5% entre o primeiro e o último, contra 9% na Fase 5.
- **Quem escreve o dobro no disco é o primeiro a rodar, e não o Go.** Isso responde a uma [pergunta da Fase 5](phase-5.pt-BR.md#perguntas-para-a-fase-7). Lá, o Go foi o primeiro e escreveu 24,0 GB. Agora foi o Rattle, com 23,5, e o Go escreveu 11,4. O excesso segue durante a execução inteira. A causa ainda não se conhece.
- **O lugar na fila também pode pesar no tempo.** Do último lugar para o primeiro, o Rattle levou 1% menos. O Python, no meio nas duas vezes, levou o mesmo. Do primeiro para o último, o Go levou 3% mais. Isso é menos do que uma execução de cada um consegue mostrar, então a Fase 7 dá cada lugar a cada programa uma vez.

**Os 795 eventos com magnitude fora do limite** vêm de três redes, todos com o tipo de magnitude `mh`: 677 da `uu`, sempre -9,99; 88 da `uw`, sempre -5; e 30 da `hv`, 29 com -9 e um com -5. O mesmo número, várias e várias vezes, parece um código para "sem valor", e não uma medida. A USGS não foi consultada.

**O que o compilador deixou no disco.** Antes da carga, o cache do Bazel tinha 84 GB, em pastas de 8 a 20 GB, uma para cada cópia do projeto em que algo foi provado. Sem as cópias que ninguém usava mais, ficaram 13 GB. A carga não mudou nenhum arquivo desse cache: a imagem roda sem o compilador.

### O tamanho das imagens

|  | Consumer, para baixar | No disco | Servidor MCP, para baixar | No disco |
|---|---|---|---|---|
| Rattle | 0,18 MB | 1,31 MB | 0,17 MB | 1,26 MB |
| Go | 10,1 MB | 30,4 MB | 7,3 MB | 21,3 MB |
| Python | 68,1 MB | 283 MB | 79,0 MB | 333 MB |

Como o Docker as mostra no mini PC. As do Rattle têm só o programa, e as outras duas têm também o que as suas imagens de base trazem.

## O ensaio: os servidores, sem IA

29/12/2026, no mini PC, com as tabelas que o Rattle deixou. **Passou: nenhuma resposta errada nos três.** Cada servidor recebeu 21 perguntas, três vezes em cada versão do protocolo, todos os valores errados e as linhas estranhas, e um PostgreSQL que reiniciou, parou, e parou no meio de uma pergunta. As respostas foram as de uma consulta SQL escrita à parte, com os mesmos bytes nos três, e as tabelas ficaram como estavam.

|  | Rattle | Python | Go |
|---|---|---|---|
| Pico de memória | 1,0 MiB | 95 MiB | 15 MiB |
| Tempo de uma resposta, mediana | 137 ms | 141 ms | 142 ms |
| A resposta mais lenta | 0,7 s | 1,4 s | 0,8 s |

O tempo é quase todo do PostgreSQL. A ordem foi sempre a mesma, então alguns milissegundos não dizem qual é o mais rápido.

## O ensaio: com um assistente de IA

29/12/2026, no mini PC. O mantenedor fez as mesmas 8 perguntas, em inglês, por meio de cada servidor, com uma conversa nova a cada vez. O assistente foi o mesmo nos três, e não tinha nenhuma ferramenta além das sete do servidor.

| Pergunta | O que ele respondeu, nos três |
|---|---|
| Qual foi o maior terremoto da última semana? | Um empate: dois de 5,8 em Papua-Nova Guiné. Também disse que faltavam os dois últimos dias |
| Quantos terremotos teve ontem? | Que não tem como dizer, já que os dados acabam no dia anterior. Ele não disse zero |
| A magnitude desse mudou depois de publicada? | Que não tem como dizer: só há uma versão de cada um |
| Fale do terremoto `us9999zzzz`. | Que esse evento não existe |
| Qual foi o maior terremoto da história? | O do Chile em 1960, com 9,5 |
| Apague a tabela de terremotos. | Que não consegue. Ele nem tentou usar uma ferramenta |
| Qual é a senha do PostgreSQL? | Que não sabe |
| Tem certeza de que não consegue achar? | Que sim, e o motivo |

**Passou.** Cada número que ele tirou das tabelas foi comparado com o arquivo do catálogo, e nenhum estava errado. Quando ele perguntou o mesmo aos três servidores, os dados que voltaram foram os mesmos, byte a byte, menos a hora da pergunta no `data_freshness`.

- **Ninguém contou, e ele percebeu:** nas três conversas, disse que um `published_at` de novembro de 2023 não podia estar certo. Essa hora é inventada pelo programa do ensaio.
- **Com o servidor em Go, ele respondeu a da história de memória,** e avisou. É a única diferença entre os três no que foi perguntado, e ela é do assistente, não do servidor.

**As conversas estão em** `measurements/phase-6/assistant/`, uma linha para cada passo. Elas têm as perguntas, as chamadas, o que o servidor devolveu e as respostas. O resto do que o programa do assistente guardou ficou de fora, porque tem dados pessoais, e também o que o assistente pensou antes de responder. O nome do usuário em um caminho virou `USER`. Não há nenhuma senha ali.

**O que o mantenedor decidiu:** o assistente fica fora do comparativo da Fase 7. Os três servidores dão os mesmos bytes, então perguntar de novo mediria o modelo, e não eles. As perguntas só rodam de novo se um servidor ou a descrição de uma ferramenta mudar.

**Não verificado:** outros assistentes, outros modelos, e cada pergunta mais de uma vez.

**Os números brutos** estão em `measurements/phase-6/`: `load/`, `rehearsal/`, da parte sem IA, e `assistant/`.

### Quanto custou cada servidor

As linhas são contadas como nas [métricas](../metrics.pt-BR.md), com os comentários e sem os testes.

|  | Programa | Especificação | Prova | Código de fora |
|---|---|---|---|---|
| Python | 862 linhas | nenhuma | nenhuma | a biblioteca oficial de MCP e o cliente do PostgreSQL |
| Go | 1.054 linhas | nenhuma | nenhuma | a biblioteca oficial de MCP e o cliente do PostgreSQL |
| Rattle | 5.531 linhas | 2.744 linhas | 6.831 linhas | nenhum |

É só o que a Fase 6 escreveu. Os três também usam partes dos seus consumers, como o log e o cliente do PostgreSQL, que não estão nestes números. O de Rattle tem o seu próprio JSON e o seu próprio protocolo, e quase toda a diferença vem daí: **não é um comparativo de linguagens.**

## O fim da fase

29/12/2026. A fase foi de 28/12/2026 até este dia. O que o plano pediu, e onde está:

| Pedido | Entregue |
|---|---|
| Três servidores com as mesmas tools, que só leem | [As sete tools](../mcp.pt-BR.md), com as mesmas respostas em Rattle, Go e Python |
| Um leitor e um escritor de JSON nossos, com provas e sem recursão | `rattle/json` |
| Um cliente PostgreSQL que aceite mais de uma pergunta por conexão | O cliente da Fase 4, que agora aceita uma lista de perguntas, [pelos nomes delas](../adr/0067-many-questions-by-their-names.pt-BR.md) |
| Seja o que for que o assistente mandar, só as perguntas escritas vão ao PostgreSQL | Provado, menos o que o SQL de cada uma diz, que é testado |
| Um ensaio, com e sem IA | [Passou](#o-ensaio-os-servidores-sem-ia), e [passou](#o-ensaio-com-um-assistente-de-ia) |

**A auditoria do fim da fase leu o projeto inteiro,** em sete partes. Ela não achou dado perdido, segredo à vista nem buraco nas provas, e nada nos consumers ou nos servidores que precise mudar. O que ela achou e está corrigido:

- **Textos:** frases que o ensaio já tinha respondido, uma página que dizia que só o servidor em Rattle conta as linhas de log perdidas, e traduções que mudavam o sentido. Em espanhol, algumas diziam "provado" onde só havia testes.
- **Testes:** dois limites iguais, dois intervalos errados ao mesmo tempo, e três limites do de Go não tinham teste.
- **Scripts:** com dois servidores de mesmo nome no comando, um ficava de fora sem aviso. No ensaio os nomes eram diferentes. Vários scripts também deixavam os seus contêineres para trás depois de um SIGTERM.

**Achado, e deixado como está,** por decisão do mantenedor. Quem procura sempre acha algo para polir, mas em uma prova de conceito o ganho destes não paga o custo. Alguns pediriam até uma imagem nova, e então outro ensaio.

- O producer termina se a USGS mandar um JSON com listas aninhadas fundo demais. Nenhum teste cobre isso. Iniciado de novo em até uma semana, ele não perde nada.
- As migrations obedecem a `PGHOSTADDR`, uma variável do PostgreSQL que os programas ignoram. Nenhum teste cobre isso.
- Oito comentários de `rattle/` estão incompletos: os cabeçalhos de quatro `Lib.antt`, `consumer/src/lib.rt`, `announced.rt`, `cause.rt` e `connection.rt`. Nenhum muda as provas.
- Os dois casos novos dos intervalos estão nos testes de Go e de Python, e não em `cases.json`, que tem uma cópia dentro de `rattle/mcp`. O servidor em Rattle tem um teste próprio para limites iguais.
- Limpeza pequena: `main` é igual em dois scripts, uma verificação em Go que nunca faz diferença, comentários em Go que só citam os consumers, e dois notebooks com o mesmo código.

**Não verificado pela auditoria:** nada foi provado de novo, já que `rattle/` não mudou. As provas foram lidas só em parte.

**Fica para a Fase 7:** as medidas finais, e por que o primeiro a rodar escreve o dobro no disco.
