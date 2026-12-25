# Diário da Fase 4: o cliente PostgreSQL

[English](phase-4.md) · **Português (Brasil)** · [Español (Latinoamérica)](phase-4.es-419.md)

O que foi tentado, o que travou, como se resolveu e quanto tempo levou. Um assistente de IA faz o trabalho, no mini PC do mantenedor, então os tempos são dessa máquina. Os experimentos desta página foram programas descartáveis, fora do projeto: o que importa deles está aqui.

## Antes do primeiro pull request: o reconhecimento

25/12/2026. Um cliente de umas 60 linhas em Python, que escreve à mão os bytes do protocolo, fez perguntas a um PostgreSQL 19.0 real, em um contêiner descartável. Cada caso rodou uma vez, exceto onde o texto diz mais.

**O que confirmou o plano.** Depois de um erro, tudo até o `Sync` é ignorado, e cada `Sync` recebe um `ReadyForQuery`. O `COMMIT` em uma transação que falhou responde `ROLLBACK`. Um texto com aspas e `drop table` foi só um valor. Um texto com o caractere zero dá o erro `22021`. Uma latitude enviada como inteiro de 4 bytes, e multiplicada por `0.000001` no SQL, foi salva como exatamente `-90.000000`.

**O que surpreendeu:**

- **O `COMMIT` sem transação aberta responde `COMMIT`,** com um aviso. Então essa palavra sozinha não diz que algo foi salvo.
- **Quando outro consumer mudou o offset antes, a resposta é `UPDATE 0`,** que não é um erro. Um `COMMIT` enviado junto salvaria os eventos sem o offset. Os dois viraram a [decisão 28](../adr/0028-commit-goes-alone.pt-BR.md).
- **Enviar sem ler trava tudo,** depois de 194.000 linhas. E um comando só, com arrays, o jeito mais rápido, recusa um lote que tem o mesmo terremoto duas vezes. É a [decisão 29](../adr/0029-one-command-per-row-in-groups.pt-BR.md), com os tempos.

**O PostgreSQL saiu do ar:**

| | `docker restart` | `docker kill`, depois `docker start` |
|---|---|---|
| O que uma conexão parada viu | O erro `57P01`, e depois o fim | O fim, sem mensagem |
| Até responder de novo | 1,3 s | 1,3 s |
| No meio | `57P03`, conexões derrubadas e recusadas | Conexões derrubadas e recusadas |

É muito mais rápido que o Kafka, que levou 12,5 s depois de uma morte. Em 3 mortes logo depois da resposta ao `COMMIT`, a linha estava lá nas três. Em 3 conexões perdidas antes dessa resposta, uma fechada por nós e duas por uma morte, a linha também estava lá. Isso é sorte, e não uma regra: o cliente não tem como saber.

**Não foi tentado:** uma queda de energia real, um disco cheio, um deadlock, e o que o PostgreSQL faz com uma transação quando o cliente some.

## Pull request 1: as decisões

O mantenedor aprovou sete decisões, que são os ADRs [28](../adr/0028-commit-goes-alone.pt-BR.md) a [32](../adr/0032-no-password-in-the-tests-until-scram.pt-BR.md). O primeiro tem três delas: quando o `COMMIT` vai, o que "salvo" quer dizer, e quem o escreve.

Outras duas mudanças que o mantenedor pediu vieram no mesmo pull request:

- **Python 3.15.3,** no lugar do 3.13.18. Os pacotes são os mesmos, todos com arquivos prontos para ele. Todos os testes passaram na primeira vez. O Ruff pediu uma mudança, tirar as aspas em volta de um tipo, das quais o Python não precisa mais.
- **O plano não tem mais número de versão.** O projeto deve terminar abaixo da v1.0. O arquivo agora é `docs/plan.md`, então o endereço dele no site também mudou. A primeira migration ainda cita o arquivo antigo no texto, já que uma migration que está na `main` nunca muda.

## Pull request 2: uma biblioteca para o socket

25/12/2026. A parte do cliente Kafka que não diz nada sobre o Kafka agora é a biblioteca `line`, como diz a [decisão 31](../adr/0031-one-library-for-the-socket.pt-BR.md): o relógio, as esperas, os bytes, e como uma conexão abre e fecha. O mantenedor aprovou a especificação antes.

**A dúvida veio primeiro.** Um contrato do cliente agora precisa falar de um campo privado de outra biblioteca. Um par descartável de bibliotecas pequenas mostrou que ele pode, e que o compilador continua recusando um programa que esquece o socket ou que o fecha duas vezes. O código de fora não consegue ler o campo, então o `Socket` tem uma função que dá uma cópia da linha dele.

**O que foi movido, e o que mudou:**

- `specs/Line.antt` é o mesmo arquivo, com uma linha `use` trocada. As regras de abrir e fechar também são as mesmas, mas o erro delas agora se chama `Unopened`, já que `Fault` tem erros do Kafka.
- As funções públicas do cliente prometem o mesmo que antes, com os mesmos erros.
- O `connect` do cliente só dá um nome próprio a cada erro, e começa no pedido 1.

**Como foi.** A biblioteca nova foi provada na primeira execução. O cliente precisou de cinco. Três lugares tiveram que seguir os nomes novos, e mais um objetivo era fechado pela tática automática até então: o que o `open` dá depois dos seus três passos. A regra do `connect` agora tem uma camada a mais, e a tática não acha mais o caminho. A resposta é um lema de poucas linhas.

**Quebrado de propósito, dez vezes, e recusado em todas:** o `close` esquecido depois de uma conexão que falhou, o `close` feito duas vezes, uma segunda chamada ao `connect`, aceitar um socket conectado a ele mesmo, o mesmo caso com o erro errado, um limite de tempo novo a cada volta, um primeiro pedido com o número 2, os dois erros trocados no cliente, e o socket esquecido, ou fechado duas vezes, no cliente.

**Todas as checagens da Fase 3 passaram de novo,** sem nenhuma mudança nos scripts delas: 34 casos de mensagens e 51 de conexões com um servidor falso, 40 do loop, e 14 com um Kafka real. Elas só testam: o que o Linux e o Kafka fazem continua sendo uma suposição das provas.

**O que nada recusa:** um programa que guarda a cópia da linha e a usa depois que o socket fechou. O cliente Kafka só pede essa cópia para fazer um pedido, com a conexão aberta. Essa lacuna não é nova: os números dos descritores já eram públicos em `Line`.

## Pull request 3: as mensagens do PostgreSQL em bytes

25/12/2026. O `tremor_pg/codec` escreve as seis mensagens que o cliente envia e lê as dez que ele pode receber. Ele não faz IO. O mantenedor aprovou a especificação antes, com a [decisão 33](../adr/0033-a-message-we-do-not-know-stops-the-client.pt-BR.md): qualquer outra mensagem é um erro.

**O que está provado:**

- Os bytes que saem são exatamente os da especificação. Se uma mensagem é recusada, nada dela é escrito.
- O leitor aceita e recusa exatamente o que a especificação diz. Ele sempre termina, nunca entra em pânico e nunca lê além do fim.
- **Um valor nunca vira SQL.** Ler um `Bind` de volta dá os mesmos valores, com qualquer byte dentro deles. O mesmo vale para o SQL e os tipos de um `Parse`.
- Uma mensagem sai sozinha, não importa o que vem depois dela. Uma que está cortada ainda não é uma mensagem, e os bytes ficam como estavam.

**O que só foi testado:** que a especificação é o protocolo do PostgreSQL real. Um script novo, `capture_postgres.py`, põe um proxy entre a libpq 18, a biblioteca do próprio PostgreSQL, e um PostgreSQL 19.0 em um contêiner, e guarda 12 trocas em `testdata/postgres-19.0/`. As nossas mensagens têm os mesmos bytes que as da libpq. O leitor entende todas as respostas, e recusa os dois tipos que só a libpq pede. O codec em si ainda não falou com um servidor: isso é o pull request 5.

**Como foi.** Muito mais rápido que o codec do Kafka, que deixou prontos o formato dos loops e o dos lemas. Quando a especificação compilou, só faltava provar as 7 funções com um loop e a que acha o fim de um texto, e a tática automática fez o resto. No total, umas 22 execuções.

**O que deu errado:**

- O nome do tipo de uma fatia emprestada em uma especificação não está nos documentos que li. Uma definição errada de propósito fez o compilador dizer.
- O `grind`, o provador automático, desistiu do lema que separa as mensagens, por ter casos demais. Cortado em três passos, passou.
- Dois testes estavam errados, e não o codec. Um podia ler além do fim, e a prova se recusou a compilar. O outro tinha um tamanho contado errado à mão.

**Quebrado de propósito, 11 vezes, e recusado em todas:** o tamanho sem os seus próprios 4 bytes, `NULL` lido como vazio, `NULL` escrito como vazio, um byte zero aceito no SQL, bytes depois do último campo ignorados, um tamanho abaixo de 4 aceito, o limite do tamanho ignorado, `UPDATE 0` lido como uma linha, uma transação que falhou lida como aberta, `ROLLBACK` lido como `COMMIT`, e uma parte da mensagem escrita antes de ela ser recusada.
