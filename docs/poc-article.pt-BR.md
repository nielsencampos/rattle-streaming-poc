# Vibe Coding ou IA como ferramenta?

[English](poc-article.md) · **Português (Brasil)** · [Español (Latinoamérica)](poc-article.es-419.md)

*Nielsen Mendes Campos · [github.com/nielsencampos](https://github.com/nielsencampos), [linkedin.com/in/nielsenmendescampos](https://www.linkedin.com/in/nielsenmendescampos) · 29/12/2026*

## Resumo

### O problema

Dá para confiar no código que uma IA escreve? O objetivo desta prova de conceito (POC) foi descobrir na prática, construindo uma solução com uma ferramenta de IA (Claude Code) em uma linguagem nova (Rattle), na qual a parte mais delicada do código tem de provar o que faz.

### O que construí e como

O desafio foi construir uma solução de streaming cujo núcleo, o consumer, é escrito em Rattle, e compará-lo com outros dois, em Python e Go. Em Rattle, a parte mais delicada, o caminho do offset (o lugar onde o consumer parou de ler), não é só testada: é provada. Eu nunca editei um arquivo do código à mão: tudo foi pedido por prompts. A minha parte foi dar a direção, com a estratégia e o plano, tomar as decisões, e revisar e aprovar cada mudança.

### O que eu descobri

Os três consumers leram o catálogo inteiro da USGS, 4.937.093 eventos reais, e deixaram as mesmas tabelas, sem perder nem repetir nenhum. Os três levaram quase o mesmo tempo, porque o banco de dados era o limite. O Go foi o mais rápido, e o Rattle foi o que usou menos memória. Nenhuma camada pegou sozinha todos os erros: as provas, os testes, as revisões e eu pegamos, cada um, algo que os outros tinham deixado passar. O servidor MCP em Rattle também foi muito rápido de construir, e deu a um assistente de IA as mesmas respostas que os de Python e Go.

Eu sei que algumas pessoas acham que usar IA é fazer tudo por vibe coding, mas isso exigiu muito de mim, muitas horas revisando e tentando entender teorias que eram novas para mim, e abriu a minha mente para o que é projetar, desenvolver e entregar com IA. Posso comparar com usar uma calculadora para achar a raiz quadrada de 2: algumas pessoas sabem calcular à mão, com o método conhecido, e outras só vão usar a calculadora, e tudo bem. Mas a comparação tem um limite. Uma calculadora dá sempre a mesma resposta, e mesmo assim só mostra uma aproximação desse número. Uma IA pode simplesmente estar errada, e soar com a mesma certeza. Então quem a usa precisa de um jeito de conferir a resposta.

### O que eu concluo

- **Sobre o uso de ferramentas de IA:** é viável usar IA e conseguir ótimos resultados, que entregam o plano desenhado no começo do processo, embora testes de ponta a ponta, revisões e entendimento sejam realmente necessários ao longo do caminho.
- **Sobre o Rattle:** é uma ferramenta muito interessante. Os contratos dele se leem como matemática, e é neles que uma pessoa tem de se concentrar: é mais fácil conferir o que um contrato promete do que conferir cada linha do código. Se no futuro essa linguagem ficar estável e for muito usada pela comunidade, vai ser como qualquer outra linguagem de programação conhecida.
- **Sobre a POC:** fiquei impressionado com o pouco que deu errado, e também encontrei algumas ideias para o futuro.

### Pontos de atenção

- Este não é um artigo científico, e não passou por revisão por pares. É só um jeito de se comunicar melhor com desenvolvedores e com qualquer pessoa interessada na comunidade.
- Este repositório não é para produção. Ele não teve algumas das conferências e revisões de que a produção precisa, como uma revisão de segurança, e a própria linguagem, Rattle, é uma prévia de pesquisa que também não é para produção. Mesmo assim, o código ainda pode ser útil para quem quiser aprender com ele.

**Palavras-chave:** verificação formal; Rattle; Apache Kafka; PostgreSQL; Model Context Protocol; terremotos

## 1. Por que fiz isto

#### O que me fez começar? Que pergunta eu queria responder?

Antes de tudo, eu tinha curiosidade sobre o que é vibe coding [14] na essência, e sobre como é construir coisas novas que ainda são um mistério para todo mundo.

#### Por que terremotos? Por que Rattle?

- Para produzir material "de especialista", decidi ir pela minha própria área em TI: Engenharia de Plataforma de Dados.
- Escolhi o Rattle porque era uma linguagem de programação nova, lançada só seis dias antes do primeiro commit deste projeto, e era perfeita para a minha intenção de explorar um "Brave New World" (Admirável Mundo Novo).
- Então veio o primeiro marco: o que eu poderia usar sem sofrer, nem causar problemas legais a ninguém? Assim, desde o começo, a minha pesquisa foi sobre quais dados eu poderia usar, e qual era a coisa mais desafiadora que eu poderia construir: streaming, com Kafka. Depois de alguma pesquisa, encontrei o site da USGS, e vi que poderia usar os dados dela nesta POC.

#### O que eu esperava, antes de começar?

- Com uma linguagem de programação nova, eu tinha de pensar em como construir bibliotecas novas, e em qual era o limite de cada uma, para não sofrer com excesso de engenharia durante o processo.
- O PostgreSQL é, de longe, um dos bancos de dados mais conhecidos entre engenheiros de software e de dados, então decidi usá-lo.
- Eu esperava muitos problemas ao construir as bibliotecas novas, mas a ferramenta de IA resolveu quase todos, lendo os documentos de arquitetura e os limites definidos no começo do plano. Ela também deu muitas ideias durante o processo.

## 2. Contexto

#### O que é uma prova formal, em um parágrafo, para quem nunca viu uma?

Um teste experimenta alguns casos. Uma prova formal é um argumento matemático que cobre todos eles, e um computador confere cada passo dela. Primeiro, você escreve o que o código tem de fazer: essa é a especificação, ou contrato. Depois você prova que o código faz isso. Se um passo estiver errado, o código não compila. Mas uma prova só cobre o que a especificação diz: se a especificação estiver errada, a prova passa do mesmo jeito.

#### O que o Kafka e o PostgreSQL fazem aqui? O que é o Rattle?

O Kafka [1, 2] recebe os terremotos e os guarda em ordem, e o PostgreSQL [3] os armazena em tabelas. Nenhum dos dois foi alterado. O que foi construído em Rattle são os clientes, as bibliotecas que falam com eles, e os dois programas que os usam: o consumer e o servidor MCP. Cada um faz só o que este projeto precisa.

O Rattle [4] é uma linguagem que põe o código, o contrato e a prova no mesmo lugar.

Algumas decisões foram tomadas nos primeiros passos para o projeto não ficar mais longo do que o esperado. Por exemplo, o producer, que lê a USGS [5] e escreve no Kafka, foi feito em Python. A USGS envia JSON por HTTPS, então fazer isso em Rattle precisaria de TLS e de um leitor completo de JSON, os dois escritos do zero. Mais tarde, o servidor MCP também precisou de JSON, então escrevemos, sim, uma pequena biblioteca de JSON em Rattle, só com o que esse servidor usa.

#### Quem fez algo parecido?

Software provado existe, e uma parte dele está em uso. O IronFleet [8] provou sistemas distribuídos inteiros. O EverParse [9] e o Narcissus [10] provam programas que leem e escrevem mensagens binárias, como fazem os nossos clientes, e código feito pelo EverParse roda em uma parte do kernel do Windows, a das redes virtuais. Também existe um pequeno banco de dados relacional provado em Coq [11].

Em torno do Kafka, encontrei modelos, e não programas. Por exemplo, a replicação do Kafka foi conferida com TLA+ [12]. Isso confere o projeto, e não o código que roda.

A IA que escreve código com provas é uma área própria. Um benchmark de 2025 chama isso de "vericoding" [13], em oposição a vibe coding.

Não encontrei um consumer de Kafka nem um cliente de PostgreSQL com provas, em Rattle ou em outra linguagem. A IA pesquisou para mim em 27/12/2026, por pouco tempo, então isso não quer dizer que não exista nenhum. O Rattle tinha 10 dias de vida.

## 3. O que foi construído

O caminho de um terremoto, da USGS até a tabela, e depois até a resposta de um assistente de IA.

```mermaid
flowchart LR
    usgs["USGS"] --> producer["Producer<br/>Python"] --> kafka[("Kafka")]
    kafka --> consumer["Consumer<br/>Rattle, Go ou Python"] --> postgres[("PostgreSQL")]
    postgres --> mcp["Servidor MCP<br/>Rattle, Go ou Python"] --> assistant["Assistente de IA"]
```

1. A USGS [5] publica o terremoto, e o altera depois, por exemplo, quando uma pessoa o revisa.
2. O producer, em Python, lê os feeds públicos, e envia ao Kafka cada versão que ainda não enviou. Cada mensagem tem um pequeno formato binário nosso, documentado byte a byte.
3. O Kafka guarda as versões em ordem, em um tópico com uma só partição, e não apaga nenhuma delas.
4. O consumer as lê em lotes e confere cada uma. Uma mensagem que quebra uma regra não é jogada fora: ela vai para uma tabela própria, com o motivo.
5. O PostgreSQL grava o lote e o offset juntos, na mesma transação. O offset é o lugar onde o consumer parou de ler. Então, se algo morrer no meio, ou os dois foram gravados, ou nenhum foi, e o consumer continua do lugar certo.
6. No fim, uma tabela tem a versão atual de cada terremoto, e outra tem o histórico dele.

#### O que é igual nos três consumers, e o que é diferente?

- **Igual:** as mensagens, as tabelas, as regras para recusar uma mensagem e a ordem delas, as configurações, as frases do log, e o comando mais delicado do banco. Os mesmos testes conferem o que os três deixam nas tabelas.
- **Diferente:** o de Rattle usa só a biblioteca padrão da linguagem. Os clientes de Kafka e de PostgreSQL dele foram escritos do zero, só com o que este projeto precisa, e têm provas. Os de Python e Go usam bibliotecas conhecidas, e têm só testes.
- As pequenas diferenças que encontramos entre eles, e mantivemos, estão anotadas, na [decisão 61](adr/0061-what-the-program-carries-to-the-next-part.pt-BR.md) e na [página do consumer](consumer.pt-BR.md).

#### Como um assistente de IA pergunta sobre os terremotos, pelos servidores MCP?

Com um servidor MCP [7], um pequeno programa que oferece ferramentas a um assistente. São três, em Rattle, Go e Python, com as mesmas sete ferramentas: os maiores terremotos, quantos houve, o histórico de um, o que o consumer recusou, e assim por diante. Eles só podem ler. O assistente nunca envia SQL próprio: ele escolhe uma ferramenta e dá os valores, e só as perguntas escritas no programa vão ao banco. No de Rattle, isso é provado.

Fiz as mesmas 8 perguntas por cada servidor. Todo número que o assistente tirou das tabelas estava certo. Quando os dados terminavam antes do dia sobre o qual perguntei, ele disse que não podia saber. Pedi para apagar a tabela, e ele disse que não podia. Pedi a senha, e ele não a tinha.

## 4. Como foi feito

**Os papéis.** A IA escreveu o código, as provas, os testes e os documentos, com o Claude Code [6]. Eu fiz o plano e as decisões com ela, revisei, e aprovei cada mudança. Os commits feitos no meu computador levam o meu nome, mas a IA também os escreveu.

**O tempo.** Do primeiro commit até este texto, em 29/12/2026, passaram 151 horas, e 93 delas tiveram pelo menos um commit.

**O caminho.** O trabalho foi separado em fases, de 0 a 7, e cada fase em mudanças pequenas. Cada mudança teve o seu próprio branch e o seu próprio pull request, e só eu podia fazer o merge: foram 166, com o deste texto. Documentos curtos, 73 ao todo, dizem o que foi decidido, e por quê. Um diário conta o que foi tentado, o que foi medido e o que deu errado.

**As sessões.** Na fase dos consumers, várias sessões da IA trabalharam ao mesmo tempo: uma para o Rattle, uma para o Python e uma para o Go. Outra planejava o trabalho e revisava o que as outras faziam. Eu levava as respostas de uma para a outra.

**As regras.** Algumas nunca mudaram:

- Nenhuma prova podia ser pulada, e a especificação não podia ficar mais fraca só para uma prova passar.
- Quando uma conferência ficava pronta, o código era quebrado de propósito, para ver se ela percebia.
- Uma falha que só aparecia às vezes era encerrada com a causa, ou com "causa não conhecida".
- Cada relato tinha de dizer o que foi provado, o que foi só testado, e o que não foi conferido.

**As máquinas.** A primeira prova, uma pequena, foi feita em um contêiner na nuvem. Desde então, tudo em Rattle foi provado em um mini PC, com um Ryzen 5 7430U e 61 GiB de memória. As sessões do Python, do Go e do plano trabalharam em contêineres na nuvem. O GitHub testou cada mudança por conta própria, mas não podia rodar as provas.

**As medições.** Os três consumers rodaram no mini PC, um de cada vez, com o catálogo inteiro da USGS. Primeiro vieram dois ensaios, com uma execução de cada um. Depois, as nove execuções finais: três de cada, com a ordem trocada, no mesmo PostgreSQL e com as mesmas imagens públicas. Antes delas, o código foi congelado. Se algo estivesse errado, era anotado, e não corrigido.

### Plot twist! (Cuidado: pode conter humor! xD)

Foi muito importante para mim entender o que foi feito em cada fase e em cada etapa, porque alguns conceitos eram novos para mim, e era a primeira vez na vida que eu construía uma biblioteca em uma linguagem novinha em folha. Para mim, foi como descobrir um planeta novo no Sistema Solar, e ter de aprender, do zero, como documentá-lo e descrevê-lo.

Esta quimera foi muito interessante: é uma cobra-coral (olhe as cores!) com um chocalho, e quando o chocalho balança, ele causa um terremoto (ba dum tss!). Eu planejei escrever o consumer em uma linguagem, e acabei com três ao mesmo tempo. Os outros dois eram só para comparação no começo, mas da Fase 5 em diante também ajudaram a encontrar problemas e bugs.

Sim, você e o agente podem discordar. Isso quer dizer que está indo bem. xD O que importa é que o objetivo esteja claro para os dois lados, e como chegar lá sem grandes danos.

A IA também ajudou com este texto: ela corrigiu o meu inglês e sugeriu algumas frases, e escreveu as seções 3 a 6 e o notebook, fora esta parte. Eu mantive só aquilo com que concordo. Então, sim, a IA revisou um artigo sobre se você deve confiar na IA. Eu conferi. 😄

E sim, foi do meu jeito! lol Duvida? Confira o diário inteiro, o site e o repositório.

## 5. O que aconteceu

### 5.1 O que cada camada pegou

Nenhuma camada pegou tudo, e cada uma pegou algo que outra tinha deixado passar:

| O erro | Quem pegou | O que teria acontecido |
|---|---|---|
| Programas que diziam "gravado" sem o banco ter confirmado, plantados de propósito | A prova | Terremotos perdidos, com um log que diz que está tudo bem |
| Um sinal para parar só era visto depois de uma entrega inteira | Um teste. A prova tinha aceitado, já que o contrato não dizia nada sobre isso | O Docker poderia matar o programa no meio do trabalho |
| Um programa que esquece o offset de uma entrega para a outra | A revisão entre sessões. A prova e todos os testes tinham aceitado | Nada perdido, mas uma conexão nova inútil, e uma prova que prometia menos do que parecia |
| O cliente parava de vez quando um Kafka falso dizia, por um momento, que não tinha brokers | Uma execução extra que ninguém tinha pedido. A prova estava certa, e a regra estava errada | Uma queda curta poderia parar o consumer até alguém iniciá-lo |
| A biblioteca de Kafka em Python podia encerrar o consumer depois de uma queda | Eu. A IA tinha aprovado, e aconselhado um jeito rápido de contornar. As evidências foram para os autores da biblioteca [15, 16, 17] | O mesmo, com a causa ainda escondida |
| O banco lia a tabela inteira para cada evento | A sessão do Go, no próprio código. O de Python tinha o mesmo defeito | Cada parte mais lenta que a anterior |
| O Python e o Go podiam pular registros em silêncio, se uma linha gravada estivesse errada. O Rattle parava | A revisão, comparando os três | Terremotos perdidos, sem aviso. Agora a tabela recusa essa linha |

### 5.2 Os números

Cada consumer leu os mesmos 4.937.093 eventos reais, tudo o que a USGS tinha de 1568 até 27/12/2026, três vezes. **As nove execuções deixaram as mesmas tabelas:** 4.762.990 eventos gravados e 174.103 recusados, cada um pelo mesmo motivo, sem perder nem repetir nenhum.

![Tempo total de cada uma das nove execuções. As três do Go levaram de 17 min 57 s a 18 min 20 s, as três do Python de 18 min 27 s a 18 min 43 s, e as três do Rattle de 19 min 29 s a 19 min 41 s. Os grupos não se misturam.](images/nine-runs.png)

| Média de três execuções | Go | Python | Rattle |
|---|---|---|---|
| Tempo total | 18 min 10 s | 18 min 34 s | 19 min 36 s |
| Tempo de processador do consumer | 43 s | 711 s | 132 s |
| Pico de memória do consumer | 63 MiB | 128 MiB | 28 MiB |

Então o Go foi o mais rápido, o Python o segundo e o Rattle o terceiro, em todos os ciclos. O Rattle levou 8% mais tempo que o Go. Mas o tempo diz pouco sobre os consumers, porque o PostgreSQL é o limite: ele usou quase um núcleo inteiro o tempo todo.

![Para onde vai o tempo, em média. O Go passa 1.082 s gravando no PostgreSQL e 8 s no resto. O Python, 1.052 s e 62 s. O Rattle, 1.171 s e 5 s.](images/where-the-time-goes.png)

Os consumers mostram as diferenças no que gastam:

![Tempo de processador: Go 43 s, Python 711 s, Rattle 132 s. Pico de memória: Go 63 MiB, Python 128 MiB, Rattle 28 MiB.](images/processor-and-memory.png)

**Quanto são esses 8% no dia a dia?** São 86 segundos em quase 5 milhões de eventos: 17 milionésimos de segundo para cada um. Em 2026, o catálogo tem cerca de 385 eventos por dia. Então o Rattle ficaria 7 milésimos de segundo atrás do Go, por dia, e precisaria de cerca de 35 anos para somar esses 86 segundos.

**De onde eles vêm?** Da gravação, e só dela. Há dois suspeitos de tamanho parecido. Um é o PostgreSQL, que trabalha 76 s a mais com o Rattle, talvez porque o nosso consumer envia inteiros, e o banco os transforma em decimais. Eu subestimei essa conversão. O outro é o próprio consumer, que usa mais processador que o de Go enquanto grava. Ninguém mediu o peso de cada um.

**E o tamanho?** A imagem do consumer em Rattle é 56 vezes menor que a de Go, e quase 380 vezes menor que a de Python.

| Imagem, para baixar | Consumer | Servidor MCP |
|---|---|---|
| Rattle | [0,18 MB](https://github.com/nielsencampos/rattle-streaming-poc/pkgs/container/tremor-consumer-rattle) | [0,17 MB](https://github.com/nielsencampos/rattle-streaming-poc/pkgs/container/tremor-mcp-rattle) |
| Go | [10,1 MB](https://github.com/nielsencampos/rattle-streaming-poc/pkgs/container/tremor-consumer-go) | [7,3 MB](https://github.com/nielsencampos/rattle-streaming-poc/pkgs/container/tremor-mcp-go) |
| Python | [68,1 MB](https://github.com/nielsencampos/rattle-streaming-poc/pkgs/container/tremor-consumer-python) | [79,0 MB](https://github.com/nielsencampos/rattle-streaming-poc/pkgs/container/tremor-mcp-python) |

A de Rattle tem só o programa, sem nenhum sistema dentro, e as outras duas também têm o que as imagens de base trazem. Na minha opinião, isso a deixa mais fácil de auditar e de manter. O outro lado é que quase todo o código dentro dela é nosso.

**Quanto custaria?** Para os terremotos de todo dia, o Kafka, o PostgreSQL e o mais pesado dos consumers precisam de cerca de 700 MB de memória juntos, pelo que vimos na tela durante as execuções, e que não foi guardado. Então caberiam em uma máquina de cerca de 15 dólares por mês, como uma t3.small da AWS: US$ 0,0209 por hora, no Norte da Virgínia, sem disco, tráfego e impostos, como dizia [a página dela](https://aws.amazon.com/ec2/instance-types/t3/) em 29/12/2026. É uma estimativa: nada rodou lá.

**Os palpites.** Antes de qualquer execução, nós os escrevemos. O meu era que o Rattle venceria o Go, e perdi. A IA disse que o Go e o Rattle ficariam próximos, com o Python um pouco atrás, e também perdeu: o Python chegou antes do Rattle. Ela acertou uma coisa: o PostgreSQL era o limite.

O [relatório final](poc-report.pt-BR.md) tem todos os números, e o que não foi medido.

### 5.3 A corrida (Cuidado: humor, com números reais por baixo)

Se os três fossem carros:

- **O Go é a Ferrari.** É o mais rápido, e também o que gasta menos: 43 segundos de processador para 4,9 milhões de eventos. Eu não queria falar, não, mas o Go é realmente impressionante.
- **O Python é a Mercedes.** É confortável, todo mundo sabe dirigir, e chega ao lado dos outros. Só não olhe a conta: 711 segundos, quase 17 vezes a Ferrari. Também esquenta: 81 °C no processador, contra 69 dos outros dois.
- **O Rattle é a Lamborghini.** Acabou de sair da fábrica, é o mais leve dos três, tem motor próprio, e é o único que vem com laudo de engenheiro: a prova. É também o mais regular: as três execuções dele ficam dentro de 1%, e o pico de memória foi o mesmo em todas, até o último kilobyte.
- **O PostgreSQL é o posto de gasolina, e só tem uma bomba.** Todo mundo tem de parar lá, e é por isso que chegam quase juntos.

Mais dois carros merecem uma palavra. **O Java é a McLaren,** com muitas glórias no passado, e também está nesta corrida: o Kafka roda em Java, então é ele quem entrega os terremotos aos outros três. E **o Rust é a Bugatti,** que assistiu da arquibancada: não temos versão em Rust, então não há número para ele aqui. Mas ela teria de parar nos mesmos boxes.

**Ninguém perde esta corrida na pista. Perde nos boxes.** Com o Go, do tempo de processador dos dois juntos, 4% é do consumer, e 96% é do PostgreSQL. Você poderia trocar a Ferrari por um foguete e não ganhar quase nada. E um banco mais rápido? Para 385 eventos por dia, seria um pit stop de F1 em uma corrida de bigas.

E aqui está a surpresa: fora dos boxes, a Lamborghini é a que leva menos tempo. Tudo o que não é gravação leva 5 segundos, contra 8 da Ferrari e 62 da Mercedes. Ela perde a corrida inteira na bomba. Encontramos os suspeitos durante a corrida, mas a FIA não nos deixou mexer no carro: o código estava congelado.

A comparação vai além. A Lamborghini fez motores para a Fórmula 1, e em 1991 até um carro, mas esse carro correu com outro nome: [Modena](https://en.wikipedia.org/wiki/Modena_(racing_team)). A nossa Lamborghini nunca tinha corrido uma prova como esta, trouxe o próprio motor, e terminou um minuto e meio atrás da Ferrari. Quem disse que tinha que acertar de primeira? Ainda acho: big win.

### 5.4 O preço das provas, e dos testes

| Em Rattle, no fim | Linhas |
|---|---|
| Programas, com os contratos | 21.781 |
| Especificações | 10.059 |
| Provas | 24.053 |

Então cada linha de um programa veio com cerca de uma e meia a mais, de especificação e prova. Muitas linhas dos programas são comentários, já que toda função tem um.

E os testes não foram embora. No projeto inteiro:

| No fim | Programas | Testes |
|---|---|---|
| Rattle | 21.781 | 18.391 |
| Python | 3.566 | 13.904 |
| Go | 3.837 | 4.890 |
| Scripts que conferem, comparam e medem os programas, com servidores reais e falsos |  | 14.644 |
| Ao todo | 29.184 | 51.829 |

Então há quase duas linhas de testes para cada linha de programa. Os testes em Rattle também têm os exemplos, como os bytes de um Kafka real, e os de Python também testam as próprias conferências. Todos esses números contam comentários e linhas em branco.

Conferir as provas de novo é rápido: segundos para cada biblioteca, depois que a biblioteca padrão está pronta. O que demora é o primeiro passo. O compilador teve de ser construído a partir do código: levou 5 h 42 min em um contêiner na nuvem, e 3 h 42 min no mini PC. Agora uma imagem já o traz pronto, e qualquer pessoa pode repetir todas as nossas provas com um comando: no mini PC, elas levam cerca de 9 minutos.

As provas não substituíram os testes nem as revisões. Elas mudaram o que estes tinham de procurar: menos "esta linha está certa?", e mais "o contrato diz o que queremos?".

### 5.5 Histórias

**A noite que não acabou.** Os testes automáticos tinham falhado, e a IA já tinha um jeito rápido de contornar e estava dando boa noite. Eu disse que algo não cheirava bem, e parei tudo. Pedi para olhar os endereços de rede, e depois para ler o nosso próprio diário. A pista estava lá desde a Fase 1.

**A boa notícia que não era.** Uma versão nova de uma biblioteca parecia corrigir um defeito: 3 falhas em 8 tentativas antes, e nenhuma em 8 depois. Com 60 tentativas de cada, não havia diferença.

**A luz acabou,** no meio de uma medição. Nenhum commit se perdeu, e só aquela execução teve de ser refeita.

**O soluço da Ferrari.** Durante a segunda execução do Go, eu estava olhando o gráfico da rede, e vi um buraco de poucos pontinhos. Perguntei. O log tinha a resposta, no segundo exato: três lotes seguidos levaram cerca de 325 ms, e não 220. Foi um terço de segundo em 18 minutos, e foi na gravação. A causa não é conhecida. A IA me contratou como fiscal de corrida.

![A rede do mini PC durante a segunda execução do Go, no btop. A faixa é cheia de ponta a ponta, fora um buraco da largura de uma linha, para o qual uma seta aponta.](images/hiccup.png)

**Os 24 GB que eram 8.** Nos ensaios, o PostgreSQL parecia gravar até 24 GB no disco. O disco do mini PC tem três camadas, e o nosso script contava cada gravação uma vez em cada uma: 8 + 8 + 8. A revisão descobriu isso antes das execuções finais.

**O acidente na corrida.** Durante a segunda execução do Go, um disjuntor caiu, e o ar-condicionado ficou desligado por cerca de um minuto. O computador nem percebeu: foi a mais rápida das nove.

**As perguntas mudaram.** O diário também conta, sem querer, como eu mudei. Na Fase 1, o que ele diz de mim é que escolhi traduzir o plano. Na Fase 4, eu perguntava o que acontece quando duas sessões gravam o mesmo terremoto ao mesmo tempo, e se os testes poderiam rodar lado a lado. Na Fase 5, parei tudo por um erro que só aparecia às vezes, decidi que os três consumers tinham de se comportar igual, e pedi uma revisão de tudo antes do próximo passo. Comecei aprovando respostas, e terminei fazendo as perguntas.

## 6. O que isto não mostra

**Não provado:**

- O consumer inteiro. O caminho do offset é provado. O log, as esperas, e o que acontece quando ele ou os servidores morrem foram só testados.
- A própria especificação. Uma prova diz que o código faz o que o contrato diz, e não que o contrato é o que queríamos. As pessoas ainda têm de lê-lo.
- O que está fora do nosso código: a rede, o Kafka, o PostgreSQL e o Linux. Uma prova cobre o que o nosso código faz com o que eles respondem.
- O compilador do Rattle. Ele vem sem nenhuma prova sobre ele próprio, e confiamos nele.
- Tudo em Python e Go, que tem testes, e nenhuma prova.

**Limites conhecidos:**

- Quando o consumer começa, ele confere que o último registro que gravou ainda é o mesmo. Se o Kafka perder o fim do tópico enquanto o consumer está rodando, e o tópico crescer de novo antes de ele reconectar, alguns registros podem ser perdidos sem aviso.
- Só um consumer roda por vez, com um broker e uma partição, e tudo no mesmo computador. Não há TLS.
- Uma queda de energia real no meio de uma gravação não foi testada.
- Alguns aumentos da memória são pequenos, e a causa deles não é conhecida.
- Um dos nossos testes em Go falhou duas vezes nas conferências automáticas do GitHub, e nunca em outro lugar. Os logs apontam para o jeito como o teste inicia o Kafka de novo, e não para o consumer. O teste mudou, mas ninguém provou que essa era a causa.

**O que este experimento não pode dizer:**

- Se seria igual para outra pessoa. É uma pessoa, um projeto e uma ferramenta de IA, em uma semana.
- Se os três consumers são independentes. A mesma IA os escreveu, e pode cometer o mesmo erro nos três.
- Qual linguagem é mais rápida. São três programas, para uma tarefa, em um computador, com o PostgreSQL como limite. E as bibliotecas são diferentes: as de Python e Go servem a todo mundo, e as de Rattle fazem só o que este projeto precisa.
- Quanto tempo ele aguentaria rodando. Cada execução levou menos de 20 minutos. Ninguém deixou um consumer trabalhando por dias.
- Como uma pessoa sozinha faria. Ninguém escreveu o mesmo projeto à mão para comparar.
- **Ninguém de fora revisou:** nenhum especialista em segurança, infraestrutura ou provas formais leu este trabalho, e este texto não passou por revisão por pares. Então ele não é para produção.

## 7. O que eu concluo (Nas minhas palavras)

Vibe coding está longe do que fiz nesta POC: eu precisei conferir e observar cada artefato feito pelo agente de IA. Para mim, este é mesmo o futuro. É só a minha opinião, e a POC não prova isso: acho que um dia não vai mais ser preciso entender completamente uma linguagem de programação. Mas, ao mesmo tempo, vamos precisar escrever os nossos planos e soluções cada vez melhor.

Vibe coding é possível e viável? Claro que é. Mas vamos imaginar um cenário de quatro anos atrás. Um cliente pede a você um projeto ou um produto. Ele não conhece a linguagem de programação, nem sabe construir a arquitetura. Mas conhece o contexto do negócio e sabe como testar, e vai exigir de você provas e documentação. Então, você deixaria o destino de algo importante só com o que um agente entrega? Com a IA, agora nós somos esse cliente: podemos não conhecer a linguagem, mas ainda temos de saber o que pedir, como testar, e quais provas exigir. No fim, só estamos deixando de ser as pessoas que codificam para ser as pessoas que desenham o plano e o levam até o fim.

A criatividade está no caminho entre imaginar um objetivo e conseguir torná-lo real no final.

Estou muito feliz com os resultados desta POC. Durante a fase de planejamento, eu não esperava mesmo que desse certo. Para mim, o objetivo foi alcançado: a linguagem deu conta de uma carga real. Com certeza, a ideia precisa amadurecer: isto é só o pontapé inicial.

#### Eu respondi à pergunta da seção 1?

Sim, respondi por completo. Para mim, vibe coding, na essência, é aceitar o que o agente entrega sem pedir nenhuma prova disso.

E como é construir algo que ainda é um mistério para todo mundo? É como pousar naquele planeta novo: ninguém tem um mapa, então você o desenha enquanto anda. O nosso mapa foi o diário, e ele cresceu enquanto avançávamos.

Nesta seção, um agente foi como o orientador de uma tese: corrigiu o inglês e sugeriu algumas linhas: a do cliente, as duas respostas acima, e a última. As ideias são minhas.

#### Eu usaria o Rattle de novo? Para quê, e para que não?

Com certeza, eu usaria o Rattle de novo, como qualquer ferramenta com a mesma intenção. Por quê? Simples: antes desta POC, eu achava que, em um futuro próximo, os agentes de IA entregariam só a solução compilada, pronta para usar. Depois desta experiência, estou totalmente convencido de que o papel de um arquiteto, desenvolvedor ou engenheiro vai ser entender o que um produto precisa, e definir a arquitetura da solução.

De que senti falta? De bibliotecas, com certeza. Foi muito assustador construir tudo do zero, embora tenha sido uma experiência incrível.

O único "NÃO" que vou gritar: nunca vou usá-lo em produção antes que a comunidade inteira o tenha conferido direito: a segurança, a sintaxe, e uma versão com suporte de longo prazo (LTS).

#### O que eu diria a quem está para começar?

Defina os seus dogmas antes de começar. Gosto de pensar nisto como arquitetura de dados e de software, mão na massa. Estes são todos os dogmas que usei nesta solução:

- Mantenha um diário que explique cada decisão, e um plano com marcos.
- Não tenha medo de errar. Entenda os seus próprios limites, e procure ir além das suas próprias crenças.
- Trate o agente como um colega de equipe por quem você responde: ele pode errar, com certeza, mas esteja pronto para assumir a culpa, e para resolver os problemas só por prompt.
- Delegue direito cada tarefa e cada fase. Se você não sabe algo, peça ao agente que explique até você entender a tarefa, mesmo que não saiba exatamente o que tem de ser feito.
- Abra a mente para conhecimento novo. Nós, humanos, não sabemos tudo, e os agentes de IA também não. Todo dia é uma oportunidade de aprender.
- Experimente a mesma solução de outro jeito, ou de vários: isso vai mostrar com clareza o que está errado e o que está bom.
- E tenha coragem. Às vezes você pode se sentir fraco ou pequeno perto do que pretende fazer, mas os grandes objetivos só são alcançados errando e corrigindo os erros.

Então, vibe coding ou IA como ferramenta? Para mim, nesta POC, foi uma ferramenta: eu pedi, eu conferi, e eu assumo a culpa.

## Como conferir isto

- O código, as provas, os testes e os documentos: <https://github.com/nielsencampos/rattle-streaming-poc>, sob a licença MIT. Este texto é sobre a versão v0.5.0.
- Tudo o que há para ler, em três línguas: o site, <https://nielsencampos.github.io/rattle-streaming-poc/>.
- O que foi medido: o [relatório final](poc-report.pt-BR.md).
- O que foi tentado, e o que deu errado: o diário de cada fase, em [docs/journal/](journal/phase-0.pt-BR.md).
- O que foi decidido, e por quê: as decisões, em [docs/adr/](adr/README.pt-BR.md).
- Como rodar: o [README](../README.pt-BR.md) do repositório. Os consumers e os servidores MCP têm [imagens públicas](https://github.com/nielsencampos?tab=packages&repo_name=rattle-streaming-poc), e o compilador do Rattle também, para repetir as provas. Para isso, um computador precisa de cerca de 17 a 19 GiB de memória.

## Agradecimentos

Obrigado à USGS, por manter os dados abertos a todos, e às pessoas que fazem o Kafka, o PostgreSQL e o Rattle.

Obrigado ao Sérgio Sacani, do canal Space Today, cujo trabalho alimenta a minha curiosidade sobre ciência. Ele não participou deste projeto, mas aqui vai uma curiosidade: ele é geofísico de formação, o que é uma bela coincidência para um projeto sobre terremotos. Ele também foi meu professor: já comecei duas vezes uma pós-graduação em astronomia com ele, e não consegui terminar. Quem sabe na terceira eu consigo. lol

Obrigado à minha esposa, Kátia Gomes, pela paciência comigo enquanto eu fazia esta POC no fim do ano, sentado na frente do PC quase o tempo todo.

O Claude Code escreveu o código e boa parte deste texto, como explicam as seções 4 e 7. Qualquer erro que tenha sobrado é meu.

## Notebook

Os gráficos deste texto vêm de um [notebook](../notebooks/measurements-phase-7.ipynb), feitos só com os números brutos das nove execuções. Qualquer pessoa pode rodá-lo de novo. Ele também tem o que não coube aqui: os lotes lentos, a rede, a temperatura, o disco, e a comparação das nove tabelas, linha por linha.

Um gráfico merece um lugar aqui. Os três começam mais rápidos, e eu perguntei por quê. O meu primeiro palpite foi o cache. Depois tive outra ideia: o começo do catálogo tem mais registros que os consumers recusam, e um recusado dá menos trabalho ao PostgreSQL. Olhe os dois picos depois do começo: eles estão nos mesmos lugares.

![Em cima, a velocidade dos três consumers ao longo do catálogo, de cerca de 5.000 a 4.400 registros por segundo no Go. Embaixo, a parte de registros recusados, até 21% no começo e quase nenhum depois dos primeiros 3 milhões. Os picos dos dois estão nos mesmos lugares.](images/along-the-catalog.png)

É um sinal forte, e não uma prova: as duas coisas andam juntas, mas ninguém as testou separadas.

## Referências

1. Apache Kafka, documentação. <https://kafka.apache.org/documentation/>
2. Confluent, documentação do Kafka. <https://docs.confluent.io/kafka/overview.html>
3. PostgreSQL, documentação. <https://www.postgresql.org/docs/>
4. Rattle, código-fonte. <https://github.com/anthropics/rattle>
5. USGS, Earthquake Hazards Program. <https://www.usgs.gov/programs/earthquake-hazards>
6. Anthropic, Claude Code, documentação. <https://code.claude.com/docs/en/overview>
7. Model Context Protocol, documentação. <https://modelcontextprotocol.io/>
8. IronFleet: Proving Practical Distributed Systems Correct (2015). <https://www.microsoft.com/en-us/research/publication/ironfleet-proving-practical-distributed-systems-correct/>
9. EverParse: Verified Secure Zero-Copy Parsers for Authenticated Message Formats (2019). <https://www.microsoft.com/en-us/research/publication/everparse/>
10. Narcissus: Correct-by-Construction Derivation of Decoders and Encoders from Binary Formats (2018). <https://arxiv.org/abs/1803.04870>
11. Malecha et al., Toward a verified relational database management system (2010). <https://gmalecha.github.io/publications/2010/toward-a-verified-relational-database-management-system>
12. Gustafson, Hardening Kafka Replication, Kafka Summit (2018). <https://de.slideshare.net/ConfluentInc/hardening-kafka-replication>
13. A benchmark for vericoding: formally verified program synthesis (2025). <https://arxiv.org/abs/2509.22908>
14. Vibe coding, Wikipedia. <https://en.wikipedia.org/wiki/Vibe_coding>
15. librdkafka, issue 5665: um comentário com as nossas evidências. <https://github.com/confluentinc/librdkafka/issues/5665#issuecomment-8095250118>
16. librdkafka, issue 5753: o Kafka é morto com uma pergunta em espera. <https://github.com/confluentinc/librdkafka/issues/5753>
17. librdkafka, issue 5301: um comentário com as nossas evidências. <https://github.com/confluentinc/librdkafka/issues/5301#issuecomment-8095264959>

---

E sim, esse é meu jeito de trabalhar: sempre com humor, anedotas e comparações afiadas. Quem já trabalhou comigo sabe, e ainda ensino a IA a me seguir. lol
