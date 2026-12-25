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

## Pull request 4: as regras de uma sessão

25/12/2026. A biblioteca nova, `tremor_pg/session`, decide o que fazer depois de cada mensagem do PostgreSQL: como entrar, preparar os comandos, ler o offset e salvar um lote. Ela ainda não faz IO: entra uma mensagem, e sai o próximo passo, com os bytes dele. O mantenedor aprovou a especificação antes, com a [decisão 34](../adr/0034-only-our-commit-ends-the-transaction.pt-BR.md).

**O que está provado,** com qualquer sequência de mensagens:

- O `COMMIT` vai sozinho e no máximo uma vez. Ele só vai depois que cada comando foi respondido, sem erro, com o número de linhas que tinha de mudar, e com a transação aberta.
- "Salvo" só é dito se isso valeu, o `COMMIT` foi enviado, e o PostgreSQL respondeu `COMMIT`.
- "Não salvo" só é dito se o `COMMIT` não foi enviado, ou se a resposta a ele foi `ROLLBACK` ou um erro de severidade `ERROR`.
- "Não se sabe" só é dito depois que o `COMMIT` foi enviado.
- Um grupo tem no máximo 1.000 comandos, espera todas as respostas do anterior, e começa onde aquele terminou: nenhum comando é pulado nem vai duas vezes.
- Um SQL que não começa com uma das cinco palavras nunca é enviado.

**O que só foi testado:** que o PostgreSQL responde como as regras esperam. O script novo `capture_session.py` escreve as nossas mensagens em Python, a partir da documentação, envia a um PostgreSQL 19.0 real e guarda 12 trocas. Os testes pedem os mesmos bytes à sessão, e dão a ela as respostas reais. A sessão em si ainda não falou com um servidor.

**O que é suposto:** que o PostgreSQL guarda o que confirmou, e que comandos com essas cinco palavras não terminam uma transação. As provas partem dos estados que a biblioteca dá. Um programa que monta um estado à mão fica fora delas.

**Um teorema que dizia pouco.** A primeira versão provava o "não salvo" a partir do que a sessão achava dela mesma. Uma sessão que enviasse o `COMMIT` e ainda pensasse que estava enviando comandos passaria. Reler os teoremas, como um revisor, mostrou isso. Agora eles falam dos bytes que foram enviados, o que pediu mais uma prova: que um grupo de comandos nunca é igual aos bytes do `COMMIT`.

**O que o servidor real mostrou.** Antes das regras, pequenos programas em Python, com o `psycopg`, tentaram cada caso uma vez:

- Um processo parado enquanto o `COMMIT` espera um servidor reserva dá só um aviso, e a linha está lá. A captura refaz isso a cada vez, e a sessão responde "não se sabe".
- Uma conexão cortada com uma transação aberta não deixou nenhuma linha, e o servidor percebeu em 3 ms.
- **Duas sessões que inserem a mesma chave,** uma ideia do mantenedor. A segunda espera até a primeira terminar:

| A segunda sessão faz | A primeira salva | A primeira apaga a linha dela, e depois salva |
|---|---|---|
| `INSERT` | Erro `23505`, e o `COMMIT` dela responde `ROLLBACK` | A linha dela é salva |
| `INSERT … ON CONFLICT DO NOTHING` | `INSERT 0 0`, sem erro | A linha dela é salva |
| `INSERT … ON CONFLICT DO UPDATE` | `INSERT 0 1`, sem erro, por cima da primeira | Não tentado |

- Quando cada sessão segura o que a outra quer, uma delas recebe o erro `40P01` depois de 1 segundo, e a [decisão 30](../adr/0030-which-errors-of-postgresql-pass.pt-BR.md) tenta de novo.

Com `DO UPDATE`, dois consumers com os mesmos dados iriam escrever um por cima do outro sem ver nenhum erro. O que protege os dados é o offset, que tem de mudar exatamente 1 linha: o segundo recebe `UPDATE 0`, e nada dele é salvo. O pull request 6 transforma esses casos em testes permanentes, com o nosso cliente.

**O que nada recusa:** um comando que escreve, enviado como pergunta. O `ask` roda fora de uma transação, então um `INSERT` ali é salvo na hora, sem o offset. A revisão mostrou isso com um servidor real. A documentação do `ask` diz que ele só serve para um `SELECT`.

**Como foi.** A separação das mensagens em casos, que parecia a parte longa, a tática automática fez em 1 segundo. No total, umas 25 execuções.

**O que deu errado:**

- Cinco testes falharam no começo, e a sessão estava certa. O Python escrevia um formato para todos os valores, e a sessão, um para cada valor, como a libpq. O protocolo aceita os dois.
- A captura enviava o `COMMIT` antes de o PostgreSQL ler a configuração nova, então nada esperava. Agora ela repete a transação até uma esperar de verdade.

**Quebrado de propósito, 22 vezes, e recusado em todas.** Onze no código: o `COMMIT` na mesma ida que o último grupo, `UPDATE 0` aceito, `ROLLBACK` como salvo, `PANIC` como não salvo, uma conexão perdida depois do `COMMIT` como não salvo, um grupo de 1.001, um grupo que não espera, uma transação fechada que segue, `COMMIT` aceito no SQL, o SQL não conferido, e uma senha errada como erro que passa. Onze nas próprias regras, onde quem tem de recusar são os teoremas: cinco das mesmas, e um erro ignorado, as linhas não conferidas, um grupo sem limite, o `COMMIT` antes de todos os comandos, o `COMMIT` enviado e não anotado, e o SQL não conferido.

## Pull request 5: o cliente em um socket real

25/12/2026. A biblioteca nova, `tremor_pg/client`, põe as regras da sessão no socket: `open`, `read`, `save` e `close`. O mantenedor aprovou a especificação antes, com as duas escolhas da [decisão 35](../adr/0035-a-signal-does-not-stop-a-save.pt-BR.md).

**O que está provado,** com quaisquer mensagens que cheguem e quaisquer respostas do Linux:

- Os bytes entregues ao Linux são os da sessão, na ordem dela, e nada mais.
- "Salvo" só é dito se o `COMMIT` foi depois que cada comando foi respondido como devia, e o PostgreSQL respondeu `COMMIT`.
- "Não salvo" só é dito se nenhum byte do `COMMIT` foi entregue ao Linux, ou se o PostgreSQL disse que ele não fez nada.
- Se algo quebra quando o `COMMIT` já está sendo enviado, mesmo que nada ou só uma parte dele tenha ido, o fim é "não se sabe".
- O tamanho de uma mensagem é conferido antes de o resto dela ser pedido.
- O socket é fechado exatamente uma vez depois de qualquer erro, e essa é a última chamada. Um programa que esquece uma conexão não compila: a primeira versão do nosso próprio programa de teste esquecia, e foi recusada.
- O `save` dá ao `poll` um descritor que nenhum sinal alcança, e uma pergunta começa com `SELECT`.

**O que só foi testado:**

| Teste | O que faz |
|---|---|
| `check_save.py` | Um servidor falso, 318 casos. Em 277 deles, as respostas são cortadas em cada byte possível. O `strace` vê as chamadas de todos, menos dos 3 que repetem centenas de conexões |
| `check_postgres.py` | Um PostgreSQL 19.0 real só dele, 22 casos: lotes, um lote que vem duas vezes, um offset que mudou, 2.500 eventos em três grupos, 300 conexões |

O servidor real também mostra três coisas que as provas supõem ou deixam de fora. Quando o tempo acaba antes do `COMMIT`, o cliente fecha e nada fica. Quando acaba depois do `COMMIT`, o cliente diz "não se sabe", e o PostgreSQL salva o lote mais tarde. E um `SELECT` que chama uma função que escreve de fato escreve, sem `COMMIT`: essa é a brecha que a decisão 35 deixa aberta.

**O que é suposto:** que o Linux e o PostgreSQL fazem o que esses testes viram, que cada espera termina, e que uma conexão fechada desfaz a sua transação.

**O que o servidor real mostrou antes do código.** Pequenos programas em Python, uma vez cada:

- Depois de "não se sabe", uma conexão nova ainda lê o offset antigo, enquanto o primeiro `COMMIT` espera. O `INSERT` dela espera o primeiro, e depois o seu `UPDATE … WHERE next = 0` muda 0 linhas. Então só um lote é salvo, e o que o protege é o `WHERE`.
- Um cliente que sai enquanto o seu `INSERT` espera uma trava não para o servidor na hora: ele ainda esperava 2 segundos depois. Nada foi salvo.

**Ler as respostas uma a uma.** Cada mensagem são duas leituras, e cada leitura antes pergunta a hora e espera. O outro jeito é ler de uma vez tudo o que chegou, o que pede um buffer e a prova dele. Com um cliente em Python, a mediana de 9:

| Linhas no lote | Uma a uma | Todas de uma vez |
|---|---|---|
| 10 | 0,6 ms | 0,5 ms |
| 250 | 4,6 ms | 2,1 ms |
| 1.000 | 13,3 ms | 6,9 ms |

São uns 250 eventos por dia, então o jeito simples fica.

**Como foi.** O cliente salvou em um PostgreSQL real na primeira execução. As provas levaram umas 20 execuções. A parte longa foi ligar as idas e voltas no socket com a história que a sessão já prova.

**O que deu errado:**

- A tática automática chegou ao limite com o passo inteiro do `save`, e passou quando o passo foi dividido em lemas.
- A primeira versão do `check_save.py` recusou 187 dos seus 318 casos, e o cliente estava certo: o script procurava `fd=-1,` nas linhas do `strace`, que escreve `{fd=-1}`.
- Três linhas passavam de 100 caracteres, e o `check_rattle.sh` as recusou.

**Quebrado de propósito, 29 vezes, e recusado em todas.** Vinte e seis no código, como: um tamanho abaixo de 4 aceito, nenhum tamanho máximo, um prazo que recomeça a cada volta, um `COMMIT` quebrado como "não salvo", um socket que não é fechado, ou é fechado duas vezes, um `save` ou uma despedida que ouve sinais, uma conexão ruim devolvida, uma pergunta não conferida, e uma despedida sem bytes. Três nas próprias regras, onde quem tem de recusar são os teoremas: um `COMMIT` quebrado como "não salvo", um fim sem o motivo da sessão, e sinais que contam. Os testes em Python também quebram um cliente 8 vezes e as chamadas dele 5 vezes, e os dois scripts veem cada uma.

## Pull request 6: morto no meio de um lote

25/12/2026. O cliente e as suas provas não mudaram. O script novo `check_kills.py` o roda com um PostgreSQL 19.0 real e mata um ou o outro. O programa de teste ganhou um segundo jeito de rodar: lê o offset, salva um lote a partir dele, e continua. Quando ele termina, por qualquer motivo, o script o inicia de novo.

**O que tem de valer depois de cada fim:** cada evento antes do offset está na tabela exatamente uma vez, e o que o programa disse do seu último lote é verdade. A tabela não tem chave primária de propósito. Com uma, o PostgreSQL recusaria um lote repetido e esconderia um erro do offset.

**O que se viu, em uma execução de 24 segundos.** Nada se perdeu nem se repetiu:

| Teste | O que aconteceu |
|---|---|
| O cliente morto antes de cada chamada de sistema | 188 mortes. Em 35 delas o lote já estava salvo |
| O cliente morto ao acaso, ou avisado para sair | 280 mortes e 138 SIGTERM, em 253 offsets, ao longo de 103.569 eventos |
| O PostgreSQL reiniciado, morto, ou com um processo morto | 12 vezes, com 27.860 eventos salvos entre elas. Cinco terminaram em "não se sabe" |
| A conexão cortada antes, no meio e depois do `COMMIT` | "Não se sabe" em todas. O lote só estava lá na última |
| Dois programas com o mesmo offset | 300 lotes, cada um salvo por só um deles |

Os números das mortes mudam a cada execução. O script mostra a sua semente.

**A segunda tentativa, agora um teste permanente.** O primeiro `COMMIT` espera, o cliente dele desiste com "não se sabe", e um segundo tenta o mesmo lote. Ele espera, muda 0 linhas e não é salvo. O mesmo teste sem o `WHERE next = …` deixa o evento na tabela **duas vezes**. Então o script também mostra, a cada execução, para que serve essa condição.

**A mesma chave em duas sessões,** os dois testes que o mantenedor pediu, no `check_postgres.py`. A primeira sessão segura a chave. A nossa espera, e depois:

| A primeira sessão | O nosso cliente | Python, com o `psycopg` |
|---|---|---|
| Salva | Não salvo, `23505` | Igual |
| Apaga a linha dela, e depois salva | Salvo | Igual |
| Desfaz | Salvo | Igual |
| Salva com o offset, e a nossa tem `ON CONFLICT DO UPDATE` | Não salvo: o offset mudou 0 linhas | Igual |

**O que continua suposto:** uma queda de energia não foi testada. Matar o PostgreSQL preserva o que o Linux ainda não tinha gravado no disco, e uma queda de energia não. No CI, o cliente é o de Python, que toma o lugar do nosso.

**O que surpreendeu:** a primeira disputa entre dois programas não era disputa. Um deles ganhou todos os 300 lotes: ele mantinha a sua conexão, e o outro tinha de abrir uma nova depois de cada recusa, e sempre chegava tarde. Agora os dois abrem uma a cada lote.

**O que deu errado:** quando uma quebra de propósito tirava o "não se sabe", dois testes esperavam palavras que nunca vinham. Agora eles esperam o fim do tempo. Um deles, do pull request 5, tinha passado pelo motivo errado: ele partia de um offset que não estava na sua tabela, e nunca chegava ao `COMMIT`. Agora ele exige as palavras exatas.

**Quebrado de propósito, 3 vezes no programa, e visto em todas:** um offset que pode mudar 0 linhas, um offset salvo em uma transação só dele, antes dos eventos, e "não salvo" no lugar de "não se sabe". Os testes em Python também quebram o próprio cliente de duas dessas maneiras.

## Pull request 7: o fim da primeira parte da Fase 4

25/12/2026. O cliente está pronto, e ainda sem senha: essa é a Fase 4b.

**A auditoria.** O `/ponytail-audit` leu de novo o codec, a sessão, o cliente e as suas regras, linha por linha, e os comparou com as decisões. Não achou nenhum erro no cliente, e achou seis outras coisas, todas corrigidas aqui:

1. A [decisão 30](../adr/0030-which-errors-of-postgresql-pass.pt-BR.md) diz que a biblioteca informa quais erros passam sozinhos. Só o `session` tinha essa função, e o `pg_client`, que o consumer vai usar, não a oferecia. Agora oferece.
2. O README e a página inicial não diziam o que está provado deste cliente, nem que ele ainda não sabe dar uma senha.
3. As métricas deixavam de fora o programa de teste do cliente: 334 linhas, e 5 de prova.
4. Quarenta e seis nomes importados nas especificações e nas provas não eram usados, 13 deles de antes desta fase. Sem eles, tudo continua provado.
5. Duas constantes do `check_run.py` não eram usadas por ninguém.
6. Uma data desta página, em inglês, não estava escrita como as outras.

**Fica como está:** o `write_i8`, no `wire`, não é usado por ninguém. Ele é o par do `read_i8`, que é usado, e está provado.

**Com caches vazios,** com 4 processos, tudo o que há em `rattle/` levou 7 min 24 s para provar, e 3 s para testar. As duas pastas ocuparam 17 GiB. No fim da Fase 3 foram 6 min 19 s e 2 s, sem o PostgreSQL.

## A primeira parte inteira

Do merge anterior a cada pull request até o último commit dele, tudo em 25/12/2026. A primeira linha começa com o reconhecimento. O tempo inclui a espera pela aprovação de cada especificação pelo mantenedor.

| # | O quê | Início, UTC | Último commit | Tempo |
|---|---|---|---|---|
| 1 | O reconhecimento e as decisões, com o Python 3.15 | 12:13 | 12:29 | 16 min |
| 2 | Uma biblioteca para o socket | 12:39 | 12:57 | 18 min |
| 3 | As mensagens, em bytes | 13:02 | 13:27 | 25 min |
| 4 | As regras de uma sessão | 13:33 | 14:01 | 28 min |
| 5 | O cliente em um socket real | 14:09 | 14:46 | 37 min |
| 6 | Morto no meio de um lote | 14:52 | 15:07 | 15 min |
| 7 | O fim da fase | 15:13 | | |

No total, umas 2 h 20 min nas seis primeiras linhas, contra 7 h 15 min na Fase 3. A biblioteca do socket, a forma dos laços e os lemas já estavam prontos.

| | Primeira parte da Fase 4 |
|---|---|
| Programa | 2.813, dos quais 581 são o `line`, que veio da Fase 3 |
| Testes em Rattle, e o programa para os testes | 1.695 |
| Especificação | 2.110 |
| Prova | 4.972 |
| Quebras de propósito, recusadas pela prova | 72 |
| Quebras de propósito no programa de teste, onde não há prova, vistas pelos testes | 3 |

**O que as provas não pegaram**, e quem pegou:

- **Um teorema que dizia pouco.** O "não salvo" estava provado a partir do que a sessão achava de si mesma, e não dos bytes que foram enviados. Ler os teoremas de novo mostrou isso.
- **Um comando que escreve, enviado como pergunta.** Ele seria salvo sem um `COMMIT` nosso. A revisão mostrou isso com um servidor real, e agora o cliente só aceita um `SELECT`. Um que chama uma função que escreve ainda passa.
- **Um offset antigo depois do "não se sabe".** Uma conexão nova pode ler o offset de antes de um `COMMIT` que ainda não terminou. O PostgreSQL real mostrou isso, e nenhum contrato conseguiria: é sobre o servidor, e não sobre o nosso código.

E os testes também erraram, pelo menos três vezes: um script que procurava palavras que o `strace` escreve de outro jeito, um teste que nunca chegava ao `COMMIT` e passava, e uma disputa que um dos dois programas sempre ganhava.

**Fica para a Fase 4b:** a senha, com SCRAM, e os mesmos casos de novo com um servidor que pede uma.

**Fica para a Fase 5:**

- O offset tem de ser mudado com `WHERE next = <o valor lido>`, e exigir exatamente 1 linha. Um teste de lá deve tirar essa condição de propósito, e ver o evento duas vezes.
- O tempo limite do `save` tem de ficar abaixo dos 10 segundos do `docker stop`.
- Um erro que passa, segundo o `passes`, é tentado de novo. Qualquer outro para o consumer.

## Fase 4b: o reconhecimento

25/12/2026. Do mesmo jeito de antes: um cliente em Python que escreve os bytes à mão, e um PostgreSQL 19.0 real em um contêiner descartável, agora com uma senha feita para o teste. Depois, um servidor falso, para ver o que a `libpq` 18 faz. Cada caso rodou uma vez.

**O que confirmou o plano.** O login tem duas mensagens do cliente e duas do servidor, com 4.096 iterações, e o PostgreSQL ignora o nome do usuário dentro delas. A senha nunca apareceu no log do servidor. Uma senha que vai vencer logo só traz um aviso, que o cliente já lê.

**O que surpreendeu:**

- **A `libpq` entra em um servidor que não assina.** Ela recusa uma assinatura errada, mas não uma que falta. Um cliente feito como ela não faria o que a decisão 3 diz. É a [decisão 36](../adr/0036-only-a-server-that-signs.pt-BR.md).
- **Quatro problemas, um erro.** Uma senha errada, um usuário que não existe, um sem senha e uma senha vencida dão todos `28P01`.
- **O servidor escolhe as iterações,** de 1 a 2.147.483.647. É a [decisão 37](../adr/0037-a-limit-on-the-iterations.pt-BR.md), com os tempos de um protótipo em Rattle.
- **O PostgreSQL aceita um número aleatório vazio** do cliente. É a [decisão 38](../adr/0038-linux-gives-the-random-number.pt-BR.md).

**Dá para provar o SHA-256?** A biblioteca do Rattle não tem SHA-256, HMAC nem Base64 para chamar, mas o repositório dele tem as rodadas como especificação. No protótipo, a olhada rápida do `.dev` fechou uma rodada e a próxima palavra da sequência, depois de um lema que junta dois jeitos de escrever uma rotação. A função que faz as 64 rodadas ficou aberta. Nada aqui é um veredito, e HMAC, PBKDF2 e Base64 não foram tentados.

**O mantenedor aprovou** as decisões, e a lista de pull requests: estas decisões, SHA-256, HMAC com PBKDF2, Base64, a troca, o cliente em um socket, um PostgreSQL real com senha e o fim da fase. Todo o código novo vai em `tremor_pg/scram`, como diz o plano.

### Pull request 2: SHA-256

25/12/2026. O mantenedor aprovou a especificação antes. A biblioteca nova, `tremor_pg/scram`, tem uma função pública, e nada a usa ainda.

**O que está provado,** para quaisquer bytes: o programa dá exatamente o que a definição dá, sempre termina, nunca entra em pânico e nunca lê fora dos limites.

**Como sabemos que a definição está certa,** já que a prova só compara o programa com ela:

- As rodadas vêm do repositório do Rattle, sem mudanças. As constantes, o preenchimento e a ordem dos blocos são nossos, do texto do FIPS 180-4.
- O verificador de provas calcula três exemplos oficiais só a partir da definição: nenhum byte, `abc`, e 56 bytes, que precisam de dois blocos.
- O programa compilado dá esses, o oficial de um milhão de letras `a`, e o mesmo que o Python em cada tamanho de 0 a 130 bytes.

**Como foi.** A parte que o reconhecimento deixou aberta, as 64 rodadas, fechou sozinha. A definição dela agora pega cada palavra pelo lugar, e não pela forma da lista inteira. O que deu trabalho foi mostrar que uma mensagem pode ser feita em duas partes, primeiro os blocos inteiros e depois o resto com o preenchimento, para o programa nunca copiar a mensagem inteira. Foram 7 execuções até a olhada rápida passar.

**O que deu errado:**

- Os zeros do preenchimento foram escritos primeiro com `resize`. O contrato dele fala de clones, o que exigiria mais um lema. Um laço que escreve um zero por vez fechou na hora.
- Um defeito plantado, a ordem errada dos bytes, foi recusado só porque um nome tinha mudado, o que não mostra nada. Plantado de novo com a mesma forma, foi recusado pelo motivo certo.

**Quebrado de propósito, 16 vezes, e recusado em todas.** Onze no programa: uma rotação, uma constante, o primeiro estado, a ordem dos bytes, o byte `0x80`, o tamanho em bytes, a falta do segundo bloco, a última soma, um `not` que falta, uma palavra errada da sequência, e o preenchimento nunca lido. Cinco no programa e na definição ao mesmo tempo, em que a prova não tem com o que comparar, e os exemplos oficiais recusaram.

**Não se afirma:** que o SHA-256 é seguro, nem nada sobre tempo.

### Pull request 3: HMAC e PBKDF2

25/12/2026. O mantenedor aprovou a especificação antes. A biblioteca tem mais duas funções públicas, `hmac` e `pbkdf2`, e nada as usa ainda.

**O que está provado,** para quaisquer bytes: as duas dão exatamente o que as suas definições dão, sempre terminam e nunca entram em pânico. Também que preparar a chave uma vez só dá o mesmo que o texto do padrão, que a prepara de novo a cada mensagem. O `pbkdf2` pede pelo menos 1 iteração, e o compilador confere isso onde ele é chamado.

**Como sabemos que as definições estão certas:**

- O verificador de provas calcula, só a partir das definições, três exemplos oficiais do HMAC e o do PBKDF2 com 1 iteração. Outro, com 2 iterações, não é oficial: vem do Python.
- O programa compilado dá o oficial com 80.000 iterações, e o mesmo que o Python com 4.096 iterações e com chaves de cada tamanho de 0 a 130 bytes.

**Como foi.** Duas funções fecharam sozinhas, e oito precisaram de uma prova. O passo principal diz que um SHA-256 pode parar depois do primeiro bloco e continuar dali mais tarde. No laço, um valor de 32 bytes e o seu preenchimento são sempre um bloco, então o programa escreve esse bloco como 16 palavras e não copia bytes. Foram 7 execuções até a olhada rápida passar, em uns 4 minutos.

**O que deu errado:**

- A tática automática parou no próprio limite em três lugares. Dizer os fatos de que cada passo precisa resolveu.
- O primeiro teste dos tamanhos cortava pedaços de uma lista, e o compilador queria uma prova de que eles cabiam. Uma chave que cresce um byte por vez não precisa de nenhuma.

**Quebrado de propósito, 17 vezes, e recusado em todas.** Treze no programa: a mesma máscara duas vezes, os dois estados trocados, uma chave longa deixada como está, o limite de 64 errado por um nas duas direções, uma iteração a mais, uma a menos, só o último valor, um número de bloco errado, um tamanho errado em dois lugares, um byte de preenchimento errado, e o mesmo estado duas vezes. Quatro no programa e na definição ao mesmo tempo: os exemplos oficiais recusaram três.

**A surpresa é a quarta.** Com um limite de 60 bytes no lugar de 64, dos dois lados, a prova passa, e os exemplos oficiais também: nenhuma chave deles tem de 61 a 64 bytes. Só a comparação com o Python recusou. Então, para esse limite, a definição se apoia nesse teste, e não em uma prova.

**Não se afirma:** nada sobre tempo, nem que a senha sai da memória.

### Pull request 4: Base64

25/12/2026. O mantenedor aprovou a especificação antes. A biblioteca agora escreve bytes como texto e os lê de volta, com `encode` e `decode`. Nada as usa ainda.

**O que está provado:**

- Para quaisquer bytes, o `encode` dá exatamente o que a definição dá.
- O `decode` dá os únicos bytes que têm esse texto, e só recusa um texto quando nenhum byte o tem. Então ler desfaz o escrever, e espaços, um `=` que falta ou bits que sobram são recusados.
- As duas sempre terminam e nunca entram em pânico.

**Como ficou simples.** Não há uma definição do que é um texto certo. O `decode` lê sem conferir nada, escreve de novo o que leu, e só aceita se o texto for o mesmo. Então a promessa tem duas linhas, e só é preciso provar que cada letra devolve os seus 6 bits. Foram 8 execuções até a olhada rápida passar, em menos de 3 minutos.

**A lição do pull request anterior rendeu.** Os exemplos oficiais do HMAC não chegavam perto de um limite. Por isso, desta vez o verificador de provas também calcula um texto com o alfabeto inteiro, as 64 letras em ordem. Com `+` e `/` trocados no programa e na definição, a prova passa, e os sete exemplos oficiais também, porque não têm nenhuma dessas duas letras. Só o alfabeto inteiro recusou.

**Também conferido, só por testes:** o programa compilado dá os sete exemplos oficiais, o mesmo que o Python em cada tamanho de 0 a 256 bytes, e recusa 15 textos que são quase Base64.

**Quebrado de propósito, 15 vezes, e recusado em todas.** Doze no programa: duas letras trocadas, o alfabeto com `-` e `_`, dois limites errados por um, um `=` a menos, um `=` a mais, a ordem dos bits, um `decode` que aceita tudo, um que recusa tudo, um que só confere o tamanho, um que continua depois do `=`, e uma letra errada na leitura. Três no programa e na definição ao mesmo tempo: o `+` e o `/`, as letras minúsculas primeiro, e `-` no lugar de `=`. Quatro precisaram ser plantadas de novo. Em uma, um nome tinha mudado. Nas outras, a leitura continuava certa, então o erro não era o mesmo dos dois lados.

**Não se afirma:** que o PostgreSQL sempre escreve a única forma que o `decode` aceita. Um servidor real mostra isso no pull request 7.

### Pull request 5, primeira parte: os textos da troca

25/12/2026. O mantenedor aprovou a especificação antes, e também que o pull request 5 vire dois. Este tem o que o cliente diz e o que ele aceita, em `tremor_pg/scram`, sem rede. Nada o usa ainda.

**O que está provado,** para quaisquer bytes que cheguem:

- As mensagens do cliente são as da definição, e também a assinatura que ele espera.
- Uma resposta fora das regras dá um erro e nenhuma prova da senha. O texto aleatório tem de começar com o nosso e acrescentar algo, o sal tem de ser Base64 e não vazio, e as iterações vão de 4.096 a 100.000.
- Tudo sempre termina e nunca entra em pânico.

Os erros têm só o tipo do problema e o número de iterações, e nunca um texto da troca.

**Como sabemos que a definição está certa:**

- O verificador de provas calcula o exemplo público da RFC 7677 a partir da senha já com o sal, porque 4.096 iterações são demais para ele. Também calcula os dois lados de cada limite.
- O programa compilado faz o exemplo inteiro. Também dá os mesmos bytes que um cliente em Python que entrou em um PostgreSQL 19 real para isso, com uma senha inventada e que diz que é um exemplo.

**Como foi.** As quatro maiores funções fecharam sozinhas, porque cada definição tem os mesmos passos que a sua função. O que deu trabalho foi a busca da vírgula, e a última mensagem, em que uma função fazia coisas demais. Dividida em uma função para cada definição, ela fechou. O número de iterações é lido por uma função que o codec já tinha.

**Uma revisão achou dois pontos fracos no que já estava no projeto,** e os dois estão corrigidos aqui:

- O limite de 64 bytes da chave do HMAC se apoiava só em um teste. Dois exemplos do Python, com 64 e 65 bytes, agora fazem o verificador de provas recusar o limite errado de 60.
- Uma exceção na verificação de ortografia valia para o projeto inteiro, e esconderia erros reais. Agora ela está nas duas linhas que precisam.

**Quebrado de propósito, 18 vezes, e recusado em todas.** Doze no programa: cada limite das iterações errado por um, um texto aleatório que não acrescenta nada, qualquer texto aleatório, um sal vazio, um zero no começo do número, as duas chaves trocadas, uma chave no lugar do seu resumo, sempre 4.096 iterações, um corte errado na vírgula, uma assinatura de outro texto, e um número que dá a volta, em que 4.294.971.392 viraria 4.096. Seis no programa e na definição ao mesmo tempo. Três destas passaram pela prova no começo, e só um teste as recusou. Por isso os limites foram também para o verificador de provas, e agora ele as recusa. Outras duas precisaram ser plantadas de novo, porque um nome tinha mudado.

**Não se afirma:** que ninguém consegue fazer a assinatura sem a senha, nem nada sobre tempo. Que o texto aleatório é novo a cada vez depende de quem chama a função.

### Pull request 5, segunda parte: a sessão entra com uma senha

25/12/2026. Esta é a segunda metade da especificação que o mantenedor aprovou, com dois acréscimos que o mantenedor confirmou: nada mais é enviado depois de uma assinatura errada ou ausente, e isso tem um erro próprio. A sessão conhece cada passo da entrada, e o codec tem as duas mensagens novas. Não há rede aqui: o cliente ainda não dá uma senha, e entra como antes.

**O que está provado,** para quaisquer mensagens que cheguem, em qualquer ordem, a uma sessão com senha:

- Ela só diz que entrou depois da assinatura certa do servidor.
- O que ela envia é nada, o primeiro texto do SCRAM, ou os dois textos, e nunca nada mais. O segundo, com a prova da senha, só vai depois de um primeiro texto do servidor que é aceito.
- Um servidor que deixa o cliente entrar sem assinatura recebe o erro "o servidor não provou que sabe a senha". Uma assinatura errada também.

Os bytes das duas mensagens são os da definição. Sem senha, as regras de antes não mudaram.

**O que só foi testado:** o login inteiro dá os mesmos bytes que o cliente em Python que entrou em um PostgreSQL 19 real. Outros testes são servidores que mentem: nenhuma assinatura, uma parte dela, algo a mais depois dela, outras formas de dar uma senha, e cada passo no lugar de outro.

**Como foi.** O programa fechou sem nenhuma prova à mão além de um invariante. O teorema sobre todas as mensagens deu o trabalho, e ele segue o que trata do COMMIT.

**Quebrado de propósito, 18 vezes, e recusado em todas.** Onze no programa: entrar sem assinatura, entrar quando nada foi pedido, qualquer assinatura, só o começo dela, um passo no lugar de outro, pronto cedo demais, a senha no lugar do texto aleatório, uma forma que não foi oferecida, um nome que só começa como o nosso, um nome depois do fim da lista, e uma mensagem sem um tamanho. Sete no programa e na definição ao mesmo tempo.

**A surpresa:** três destas sete foram recusadas só porque a prova repete uma parte da definição, o que não mostra nada. Com a prova mudada também, o próprio teorema as recusou. Uma quarta, "pronto" logo depois da assinatura, é algo que o teorema não proíbe, porque o servidor já tinha assinado. Um teste novo a recusa. A letra errada em uma mensagem também só é recusada por um teste, contra os bytes reais.

**Não se afirma:** que ninguém faz a assinatura sem a senha. O cliente no socket vem no pull request 6, e um servidor real com senha no pull request 7.

### Pull request 6: o cliente no socket com uma senha

2026-12-25. O mantenedor aprovou a especificação antes, com quatro ajustes: um teste de que o texto aleatório muda, o limite do tempo durante o cálculo, o limite do que um erro pode mostrar, e como o programa de teste lê a senha. Agora `open` recebe uma senha opcional. Sem ela, tudo é como na primeira parte da fase.

**O que está provado,** para qualquer resposta do Linux e quaisquer bytes do servidor:

- Com uma senha, os comandos só vão depois que a entrada terminou bem, ou seja, depois da assinatura certa do servidor. Até ali, o Linux só recebeu a mensagem de abertura e os dois textos do SCRAM. A mensagem de abertura não tem nenhum comando.
- Uma senha vazia, ou com algo fora do ASCII imprimível, dá um erro próprio, e o Linux nem é chamado.
- O texto aleatório são os 18 bytes que o Linux deu, em Base64. Ele é pedido uma vez, e antes do socket. Se o Linux não der os 18, há um erro e nenhum socket.
- O socket continua fechando exatamente uma vez se a abertura falha, e um só prazo vale também para a entrada.

**O que só foi testado,** pelo novo `scripts/check_login.py`, contra um servidor falso cujo lado do SCRAM é em Python. Todos os seus 240 casos passam:

- O servidor vai embora depois de cada um dos 205 bytes de uma entrada inteira.
- Ele mente em cada passo: nenhuma assinatura, uma errada, outro texto aleatório, iterações de menos ou de mais, uma senha em texto puro. Depois de uma senha errada, ele não recebe nenhum comando.
- Em cada caso ele conta as conexões, e nunca há uma segunda tentativa.
- Em 200 logins seguidos, nenhum texto aleatório veio duas vezes.
- Os três casos da variável: ausente, vazia e fora do ASCII.

As verificações da primeira parte da fase, sem senha, também passaram de novo: 318 casos com o servidor falso, 46 com um PostgreSQL 19 real e 24 com programas mortos no meio.

**Dois limites, escritos no comentário de `open`:**

- Nada interrompe o cálculo da senha no meio. Com 100.000 iterações e um limite de 20 ms, o erro veio depois de 0,12 s.
- Nenhum erro que o cliente escreve tem a senha ou um texto do SCRAM, o que se vê no código e não está provado. Mas um erro do servidor é uma cópia do que ele escreveu, e um servidor que mente pode repetir o que o cliente enviou.

**Quebrado de propósito, 17 vezes, e recusado em todas.** Doze no programa: a senha sem verificação, uma vazia ou uma com um DEL aceita, qualquer número de bytes aleatórios, a resposta do Linux sem leitura, um texto fixo, uma chamada que pode esperar, nenhum login, a senha no lugar do texto aleatório, nenhuma entrada, bytes aleatórios sem senha, e os comandos colados na mensagem de abertura. Cinco no programa e na definição ao mesmo tempo. Nesse caso a prova passa com quatro delas, e o servidor falso as recusa: uma senha vazia, nenhuma verificação, 17 bytes e nenhum login.

**As surpresas:**

- O teorema falava da "primeira mensagem", e nada dizia que essa mensagem não tem nenhum comando. Um programa e uma definição que colocassem os comandos nela passariam pela prova. Um teorema novo diz o que é a mensagem, e ele recusa a quinta.
- Três das doze foram recusadas porque um objetivo da prova tinha sumido, o que mostra menos do que um objetivo falso.
- A própria verificação nova tinha dois erros. Ela olhava o primeiro texto do cliente tarde demais, e com um programa que terminava antes de um sinal ela esperava para sempre em vez de recusar. Os programas quebrados de propósito mostraram os dois.

**Não se afirma:** que os bytes do Linux são mesmo aleatórios, nem nada sobre um servidor real com senha. Isso é o pull request 7.

### Pull request 7: um PostgreSQL real que pede senha

2026-12-25. O mantenedor aprovou a especificação antes, com quatro ajustes: o usuário em uma variável, quantas mortes caem no meio de um lote, uma senha com todos os caracteres imprimíveis, e servidores reais que não assinam. Nada mudou no cliente. Só o programa dos testes agora pode escolher o seu usuário.

**Nenhuma decisão foi contrariada** pelo PostgreSQL 19. Tudo isto vem de testes, e nada aqui está provado:

- O cliente entrou como 40 usuários, cada um com o seu sal, com 4.096 e com 100.000 iterações, e com uma senha que tem todos os 95 caracteres imprimíveis. Ele recusou 4.095 e 100.001 iterações.
- Uma senha errada, e um usuário que não existe, dão o mesmo erro, `28P01`. Pelo log do PostgreSQL houve uma conexão para cada um, e nada mudou nas tabelas.
- Sem senha, o cliente para e diz qual tipo o servidor pediu.
- Com senha, ele recusa um servidor que não pede nada e um que pede texto puro. Um proxy entre os dois guardou o que o cliente enviou: só a mensagem que diz quem ele é.
- A senha não está no que o programa diz, nem no log do PostgreSQL. Em um login que termina bem, o proxy viu a prova da senha, e não a senha.
- Todos os casos da primeira parte da fase passaram de novo, agora com senha: `check_postgres.py` tem 69 casos, e `check_kills.py`, 27.

**Quantas mortes caíram no meio de um lote.** Entrar com senha toma uma parte da vida curta de um programa, então as mortes podiam ter caído todas ali. O log do PostgreSQL responde: antes de cada linha ele pode escrever o número da transação, que é 0 até haver uma linha gravada. Em uma rodada, 313 programas foram mortos ao acaso e 136 receberam o aviso para sair. Desses 449, 228 tinham entrado, e 36 morreram com linhas gravadas e sem `COMMIT`. Em outra rodada foram 51. A verificação agora recusa uma rodada com menos de 10. Das 204 mortes antes de cada chamada de sistema, 30 foram assim. Nada se perdeu nem se repetiu.

**O Base64 canônico.** O pull request 4 deixou em aberto se o PostgreSQL sempre escreve a única forma que o nosso `decode` aceita. Os 40 sais foram todos aceitos. É o que 40 casos podem mostrar.

**Quebrado de propósito, 5 vezes, e recusado em todas,** no cliente em Python que toma o lugar do nosso nos testes: um que conecta de novo depois de um erro, um que não precisa de assinatura, um que responde a um pedido de texto puro, um que aceita qualquer número de iterações, e um que mostra a senha.

**Não coberto:** outras versões do PostgreSQL, TLS, e um servidor que não esteja neste computador.

### Pull request 8: o fim da Fase 4b

25/12/2026. O cliente sabe entrar com senha, e a Fase 4 está pronta.

**A auditoria.** O `/ponytail-audit` comparou de novo o código, os textos e as decisões do projeto inteiro. Não achou nenhum erro no cliente, e achou oito outras coisas, todas corrigidas aqui:

1. Um erro de tipo em um teste novo, que entrou em um commit antes de a verificação ser lida.
2. Os comentários de um erro do servidor não diziam que um servidor que mente pode pôr nele um texto do SCRAM. A primeira correção era só deixar a mensagem fora do log. Uma segunda leitura viu que o servidor também escolhe a gravidade e o código, e que nada os confere.
3. O README e a página inicial não diziam o que está provado sobre a senha.
4. Eles ainda diziam que faltava a senha.
5. O plano ainda mostrava a Fase 4b em aberto. O mantenedor concordou em marcá-la como pronta.
6. As métricas tinham contas erradas do `session` e do `pg_client`, e nenhum total desta parte.
7. Com um cliente que nunca se conecta, o `check_save.py` quebrava em vez de dizer quais casos estavam errados.
8. Dois scripts preparavam as variáveis do programa de teste, cada um do seu jeito.

**Uma verificação que esperava para sempre.** Antes da auditoria, um cliente que nunca se conecta mostrou que o `check_postgres.py` não terminava: o servidor falso dele esperava uma conexão que não vinha. O `check_kills.py` tinha o mesmo erro. Agora a espera termina quando o programa termina, e um teste cuida disso. Durante a auditoria, o `check_run.py`, da Fase 3, também não terminou, e no começo pareceu só lento. A pilha de chamadas mostrou o motivo: ele mata o cliente várias vezes até o arquivo ficar completo, e com um cliente que não salva nada isso nunca acontece. Agora 30 s sem nada novo contam como erro, também com um teste.

**O alerta do pull request 7.** O CodeQL, que procura problemas de segurança, disse que o `check_postgres.py` podia mostrar uma senha, na linha que escreve cada caso. A primeira ideia foi a linha ao lado, que teria escrito uma senha dos testes se o log do PostgreSQL tivesse uma. Esse risco era real, e agora ela só escreve quantas achou. Mas o alerta voltou. Ele sumiu quando duas funções com `passwords` no nome ganharam outros nomes, então o alerta em si era, muito provavelmente, falso. Nada tinha vazado, e essas senhas são inventadas. Nenhuma revisão tinha visto a linha com o risco real.

**Os testes do CI, ao mesmo tempo.** O mantenedor perguntou se dava. No CI, o `test` levava uns 6 minutos, quase a metade deles no `test_check_kafka.py`, que quase só espera.

- Com quatro processos, pelo `pytest-xdist`, as três execuções falharam. Um teste cria um processo com `fork`, o que o Python recusa ali, e os que medem tempo ou matam programas precisam do processador só para eles.
- Agora esse arquivo roda ao lado de todos os outros, que continuam em fila, sem nenhum pacote novo. No mini PC, com 4 das suas threads, três execuções passaram, em 3 min 18 s a 3 min 28 s.
- No CI, a primeira execução falhou. Uma verificação mandava o SIGTERM um segundo depois de iniciar o cliente em Python. A máquina estava mais ocupada, o cliente demorou mais para iniciar, e o sinal o matou. A segunda execução passou, por sorte, e o job levou 4 min 45 s, contra 6 min 10 s antes.
- As verificações esperavam um tempo, e não um evento. Agora o sinal só vai depois que o programa chegou ao seu passo, ou tentou se conectar, em todas as verificações que o mandam em um passo escolhido. Três testes novos usam um cliente lento de propósito, e falham sem isso. Depois, mais três execuções passaram, uma delas com só 2 threads.

**A luz caiu,** e a internet também, às 16h35 no horário do mantenedor, no meio de uma primeira execução com quatro processos, que teve de ser refeita. O computador voltou a ligar em menos de um minuto, e a verificação do disco o recuperou. Nenhum commit se perdeu, o `git fsck` não achou nada errado, e só foi preciso apagar os contêineres dos testes. Isso não testa uma queda de luz para o cliente: ele não estava salvando um lote que alguém pudesse comparar depois. Isso continua sem teste.

**Com caches vazios,** com 4 processos, tudo o que há em `rattle/` levou 7 min 33 s para provar, e 2 s para testar. As duas pastas ocuparam 17 GiB. No fim da primeira parte foram 7 min 24 s e 3 s. Desta vez, outras verificações usaram a máquina em parte do tempo.

## A Fase 4b inteira

Do merge anterior a cada pull request até o último commit dele, tudo em 25/12/2026. A primeira linha começa com o reconhecimento. O tempo inclui a espera pela aprovação de cada especificação pelo mantenedor.

| # | O quê | Início, UTC | Último commit | Tempo |
|---|---|---|---|---|
| 1 | O reconhecimento e as decisões | 15:37 | 16:07 | 30 min |
| 2 | SHA-256 | 16:15 | 16:27 | 12 min |
| 3 | HMAC e PBKDF2 | 16:36 | 16:49 | 13 min |
| 4 | Base64 | 16:55 | 17:05 | 10 min |
| 5 | Os textos do SCRAM | 17:14 | 17:36 | 22 min |
| 5, segunda parte | A sessão entra com senha | 17:44 | 18:00 | 16 min |
| 6 | O cliente no socket, com senha | 18:08 | 18:27 | 19 min |
| 7 | Um PostgreSQL real com senha | 18:36 | 18:52 | 16 min |
| 8 | O fim da fase | 18:59 | | |

No total, umas 2 h 20 min, sem a última linha e sem as esperas por cada merge.

| | Fase 4b, além da primeira parte |
|---|---|
| Programa | 1.014 |
| Testes em Rattle, e o programa para os testes | 736 |
| Especificação | 622 |
| Prova | 1.767 |
| Quebras de propósito em Rattle, e recusadas | 101 |
| Quebras de propósito no cliente dos testes, em Python, e recusadas | 5 |

**O que as provas não pegaram**, e quem pegou:

- **Uma definição que punha os comandos na primeira mensagem.** A prova passava com ela. Quebrar o programa e a definição juntos mostrou isso, e um teorema novo agora a recusa.
- **Uma senha vazia, nenhuma verificação, ou menos bytes ao acaso,** quando a definição também está errada. O servidor falso recusa.
- **Um "pronto" logo depois da assinatura.** Nenhum teorema o proíbe. Um teste, sim.

**O que é suposto:** que ninguém faz a assinatura sem a senha, e que ninguém adivinha os bytes do Linux. Sem TLS, alguém no meio pode repassar as mensagens, então a conexão fica dentro deste computador.

**Fica para a Fase 5,** além da lista da primeira parte:

- O consumer nunca põe no log a mensagem de um erro do servidor. Ele registra o código só se forem exatamente 5 dígitos ou letras maiúsculas, e a gravidade só se for uma das palavras do PostgreSQL. Qualquer outra coisa é registrada como "desconhecido".
- O consumer sempre exige uma senha, e para antes de conectar se não houver uma.
- O jeito como o Docker inicia o consumer de novo não pode desfazer o "uma senha errada para o consumer". Com `restart: always`, ele tentaria a senha errada sem fim. A Fase 5 escolhe o jeito, e o testa.
