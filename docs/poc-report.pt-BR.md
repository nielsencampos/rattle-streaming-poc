# Relatório final

[English](poc-report.md) · **Português (Brasil)** · [Español (Latinoamérica)](poc-report.es-419.md)

Dá para confiar no código que uma IA escreve? Este projeto tentou descobrir com uma tarefa real: terremotos que vêm do Kafka e vão para o PostgreSQL, sem perder nem repetir nenhum. Um assistente de IA escreveu o mesmo consumer três vezes, em Rattle, Go e Python. O de Rattle carrega uma prova. Esta página tem o que foi medido, o que cada conferência pegou, e o que ainda não se sabe.

O assistente de IA escreveu este relatório, a partir dos números brutos e dos [diários](journal/phase-7.pt-BR.md). As conclusões do mantenedor estão no [artigo](poc-article.pt-BR.md), com as palavras dele.

## A resposta curta

- **Os três fizeram o mesmo trabalho.** Em nove execuções, com 4.937.093 registros reais cada uma, eles deixaram as mesmas tabelas, linha por linha. Nada se perdeu nem está lá duas vezes.
- **O Go foi o mais rápido, o Python o segundo e o Rattle o terceiro:** 18 min 10 s, 18 min 34 s e 19 min 36 s em média. O PostgreSQL é o limite para os três, então os tempos são próximos.
- **O Rattle usou menos memória e menos rede,** e tem a menor imagem. O Go usou menos processador.
- **A prova sozinha não basta, e os testes também não.** Cada camada deixou passar algo que outra pegou.
- **É um laboratório.** Ninguém deve levá-lo para produção como está.

## As nove execuções

29/12/2026, no mini PC, das 16:27 às 19:18. Três ciclos, com a ordem trocada em cada um: Go, Python, Rattle; Python, Rattle, Go; Rattle, Go, Python. Todas em um só PostgreSQL e um só Kafka, com um schema para cada execução.

| Tempo total | Ciclo 1 | Ciclo 2 | Ciclo 3 | Média | Entre a mais rápida e a mais lenta |
|---|---|---|---|---|---|
| Go | 18 min 11 s | 17 min 57 s | 18 min 20 s | 18 min 10 s | 2,1% |
| Python | 18 min 27 s | 18 min 43 s | 18 min 33 s | 18 min 34 s | 1,4% |
| Rattle | 19 min 37 s | 19 min 29 s | 19 min 41 s | 19 min 36 s | 1,0% |

**Em cada ciclo, a ordem de chegada foi a mesma:** Go, Python, Rattle. Além disso, a execução mais lenta do Go foi 7 segundos mais rápida que a mais rápida do Python, e a mais lenta do Python foi 47 segundos mais rápida que a mais rápida do Rattle. Com três execuções de cada um, os 2% entre o Go e o Python são poucos, e perto do que o mesmo programa muda de uma execução para outra. Os 8% entre o Go e o Rattle não são. No [ensaio da Fase 6](journal/phase-6.pt-BR.md#o-ensaio-a-carga), no mesmo dia e com as mesmas imagens, o Go levou 18 min 46 s, mais do que qualquer execução do Go ou do Python aqui. Então a variação pequena é destas nove execuções, uma depois da outra, e não de qualquer dia.

**O lugar na fila não importou.** O Rattle foi o terceiro, o segundo e o primeiro a rodar nos ciclos, e os tempos dele ficam dentro de 1%. Os `schemas` das execuções anteriores, já no banco, também não importaram.

|  | Go | Python | Rattle |
|---|---|---|---|
| Registros por segundo | 4.525; 4.582; 4.487 | 4.460; 4.398; 4.437 | 4.195; 4.222; 4.180 |
| Tempo de processador do consumer | 43; 43; 43 s | 705; 706; 721 s | 131; 133; 131 s |
| O mesmo, para cada milhão de registros | 8,7; 8,6; 8,7 s | 142,8; 143,1; 146,0 s | 26,6; 27,0; 26,6 s |
| Tempo de processador do PostgreSQL | 1.068; 1.055; 1.073 s | 1.041; 1.057; 1.050 s | 1.143; 1.135; 1.148 s |
| Pico de memória do consumer | 65; 62; 61 MiB | 128; 128; 127 MiB | 28; 28; 28 MiB |
| Tempo de um lote, mediana | 222; 219; 223 ms | 213; 217; 215 ms | 239; 238; 241 ms |
| 99 lotes em 100 levam até | 239; 237; 244 ms | 234; 235; 241 ms | 258; 256; 260 ms |
| O lote mais lento | 0,4; 0,3; 1,0 s | 0,8; 0,8; 0,7 s | 1,2; 1,2; 1,1 s |
| Lotes | 5.011 | 4.938 | 5.011 |
| Espaço das tabelas, com os índices | 1,77 GB | 1,77 GB | 1,77 GB |

Cada célula com três números tem os dos ciclos 1, 2 e 3. O pico de memória do Rattle foi o mesmo nos três: 28.288 KiB.

### As tabelas são iguais

Cada execução leu 4.937.093 registros, salvou 4.762.990 e recusou 174.103: 171.360 sem magnitude, 1.948 sem profundidade e 795 com a magnitude fora dos limites. O PostgreSQL procurou cada registro do tópico nas tabelas de cada execução, e cada um está lá uma vez. Depois comparou todas as linhas de `go_1` com as das outras oito, e nenhuma é diferente. Só os horários da gravação ficaram de fora, porque mudam em cada execução. O log de cada execução também tem as mesmas contas do PostgreSQL, então nenhuma linha se perdeu.

### Para onde vai o tempo

O log diz quanto tempo cada lote levou para ser salvo. O resto é o tempo em que nada estava sendo salvo: esperar o Kafka, decodificar e conferir. Uma parte da leitura também pode acontecer enquanto se salva, então esta não é a velocidade da decodificação.

|  | Salvar | O resto |
|---|---|---|
| Go | 1.083; 1.070; 1.092 s | 8; 8; 8 s |
| Python | 1.045; 1.061; 1.051 s | 62; 62; 62 s |
| Rattle | 1.172; 1.164; 1.177 s | 5; 5; 5 s |

- **O limite é o PostgreSQL.** Ele usou quase um núcleo inteiro em todas as execuções. Para este trabalho, os três programas ficam no máximo a 8% um do outro, em média.
- **O Rattle perde o tempo dele ao salvar, e só ali.** No resto, é ele que leva menos tempo. Então nada diz que a memória pequena o segura.
- **É tempo de relógio, e não de processador.** No processador, quem gasta menos é o Go, com folga.

**Por que salvar demora mais com o Rattle?** O PostgreSQL usa uns 76 segundos a mais de processador com ele do que com o Go, e a diferença inteira é de 86. O próprio consumer também usa uns 89 segundos a mais que o de Go, e quase tudo isso é enquanto salva, já que fora dali só há 5 segundos. Então há dois candidatos mais ou menos do mesmo tamanho, o trabalho do PostgreSQL e o trabalho do próprio consumer. Os dois podem se sobrepor, e ninguém mediu o peso de cada um. Para o lado do PostgreSQL há uma suspeita, e nenhuma medida: o consumer em Rattle envia números inteiros, como vêm na mensagem, e o SQL os transforma em decimais ([decisão 56](adr/0056-the-proof-says-the-commands-the-tables-test-the-sql.pt-BR.md)). Nas palavras do mantenedor: "Subestimei a conversão para decimais. Talvez usaria mais memória e processador, porém ficaria mais rápido." Para saber, alguém tem que escrever código novo e uma prova nova, e o código está congelado ([decisão 73](adr/0073-nothing-that-runs-changes.pt-BR.md)). Fica como pergunta em aberto.

**Quanto é essa diferença no uso real?** São 86 segundos em 4.937.093 registros: 17 milionésimos de segundo para cada um. O catálogo tem uns 385 eventos para cada dia de 2026. Então o Rattle ficaria uns 7 milésimos de segundo atrás do Go, **por dia**. Levaria uns 35 anos para somar aqueles 86 segundos. E cada consumer espera até 5 segundos para juntar registros antes de salvá-los, então ninguém veria.

### O começo é mais rápido, e tem mais registros recusados

Os três andam mais rápido nos primeiros minutos. Em `go_1`, os primeiros 3 minutos tiveram 4.864 registros por segundo, e os últimos, 4.423. Dos registros recusados, 67% estão no primeiro quinto do catálogo, e menos de 1% nos últimos quatro décimos. Um registro recusado vai para uma tabela pequena, e um terremoto vai para duas grandes. As duas coisas andam juntas, mas ninguém as testou em separado. A velocidade cai até uns dois terços do catálogo, onde os registros recusados quase acabam, e depois fica quase a mesma.

### A rede

|  | Go | Python | Rattle |
|---|---|---|---|
| Bytes na rede da máquina, para cada registro | 784; 784 | 738; 737 | 562; 561 |

É tudo o que passa dentro da máquina, quase tudo entre o Kafka, o consumer e o PostgreSQL. Um comando à parte, e não o programa abaixo, leu o contador do Linux a cada 30 segundos, com a temperatura do processador. Ele começou no meio de `rattle_1`, então aqui só estão os ciclos 2 e 3. O Rattle usa 28% menos que o Go. O motivo não foi procurado. A temperatura ficou em 69 °C em média com o Go e com o Rattle, e em 81 °C com o Python.

### Os bytes gravados no disco

| GB | Go | Python | Rattle |
|---|---|---|---|
| Pelo PostgreSQL, como o Docker conta | 8,0; 3,7; 3,8 | 3,8; 3,8; 3,8 | 3,8; 3,8; 3,8 |
| Pela máquina inteira | 8,4; 7,4; 7,4 | 7,4; 7,4; 7,4 | 7,5; 7,3; 7,4 |

**Só `go_1` rodou em um PostgreSQL novo,** então nenhum outro programa teve a chance de ser o primeiro. Mesmo assim, os três tempos do Go são próximos.

**O dobro de `go_1` é principalmente um erro de conta.** Nos dois ensaios, o primeiro consumer a rodar parecia gravar o dobro dos outros. Provavelmente era o mesmo erro, mas ninguém leu o contador do disco lá. Aqui, o Docker diz o mesmo de `go_1`. Mas o próprio disco diz que cada execução gravou entre 7,3 e 8,4 GB. Depois da primeira execução, o Docker só vê cerca da metade. Não se sabe o motivo de ele não ver o resto, e `go_1` ainda gravou cerca de 1 GB a mais que as outras.

**Os ensaios tinham outro erro.** O `rehearse.py` contou cada gravação três vezes, uma em cada camada deste disco, então 8 GB viraram 24 ([diário](journal/phase-7.pt-BR.md#o-que-as-revisões-acharam)).

### Lotes lentos no começo

Em seis das nove execuções, alguns lotes levaram até 1,2 segundo, a cada 30 segundos, mais ou menos, de 31 a 128 segundos depois do início: nas três do Rattle, em duas do Python e em uma do Go. Eles custaram cerca de 2 segundos em cada execução. `python_3` não teve nenhum ali, e teve três perto do fim. A primeira ideia foi a limpeza automática do PostgreSQL, mas ela rodou 14 ou 15 vezes em cada execução, também nas que não os tiveram. Quem disse foi o PostgreSQL, no fim, e isso não está nos números brutos. **A causa não é conhecida.**

### Como foi medido

- **A máquina:** um mini PC com um Ryzen 5 7430U, de 6 núcleos e 12 threads, 61 GiB de memória e Linux 7.0. O consumer teve 2 processadores e até 16 GiB, e o Kafka e o PostgreSQL dividiram outros 8.
- **O mesmo para todos:** os registros, as regras, o limite dos lotes, os comandos do SQL, e tabelas vazias. Os três usam [um só texto](adr/0058-one-command-for-the-rule-of-the-ids.pt-BR.md) para o comando mais delicado, e só o Rattle transforma inteiros em decimais dentro do SQL. O PostgreSQL reiniciou antes de cada execução. Ele usa planos gerais para os três, por uma [configuração do projeto](adr/0062-general-plans-for-the-consumers.pt-BR.md). Sem ela, cerca de um terço da velocidade vai para fazer planos.
- **O tempo total:** do início do contêiner ao último `COMMIT`. No Python, ele tem 1 segundo de espera pelos últimos registros, e quase nada nos outros dois.
- **Os lotes:** no máximo 1.000 registros. O Python enche quase todos. O Go e o Rattle também terminam um lote onde uma resposta do Kafka termina, então fizeram 73 a mais.
- **As bibliotecas:** o Go usa `franz-go` 1.22.5 e `pgx` 5.14.0. O Python usa `confluent-kafka` 2.16.2, que por baixo é escrita em C, e `psycopg` 3.3.11. O Rattle usa os clientes que este projeto escreveu.
- **O que estava aberto:** a área de trabalho, o aplicativo do assistente de IA e o `btop`, que o mantenedor usou para acompanhar as execuções. O assistente leu os números algumas vezes.
- **O que aconteceu enquanto isso:** o Ubuntu procurou atualizações por 23 segundos, no fim de `rattle_1` e no começo de `python_2`. Um disjuntor desarmou e o ar-condicionado, ajustado para 23 °C, ficou desligado por cerca de um minuto durante `go_2`. O computador não parou, e `go_2` foi a mais rápida de todas.
- **Só o caminho inteiro foi medido.** Ninguém mediu a leitura e a decodificação sozinhas, o que pediria código novo.

Os números brutos e os nove logs inteiros estão em [`measurements/phase-7/`](../measurements/phase-7).

### Os palpites

Foram escritos em 25/12/2026, antes de qualquer execução. **Os dois estavam errados.**

- **O mantenedor:** o Rattle ganha do Go. Ele foi o terceiro.
- **O assistente de IA:** Go e Rattle próximos, e o Python atrás, mas não longe. O Python foi o segundo. Ele acertou uma coisa: o limite é o PostgreSQL.

## O tamanho das imagens

|  | Para baixar | No disco |
|---|---|---|
| Rattle | 0,18 MB | 1,31 MB |
| Go | 10,1 MB | 30,4 MB |
| Python | 68,1 MB | 283 MB |

A imagem do Rattle só tem o programa: nenhum sistema, e só a biblioteca padrão do Rattle. Então ela baixa em um instante, tem menos coisa dentro que possa dar errado, e é mais fácil de auditar e de manter. O outro lado: quase todo esse código é nosso, com os clientes, em uma linguagem que pouca gente lê. Que é mais fácil é uma opinião, e ninguém mediu. As imagens do Go e do Python também têm o que as imagens de base trazem.

## Os servidores MCP

Eles não foram medidos de novo na Fase 7. Estes números são do [ensaio da Fase 6](journal/phase-6.pt-BR.md#o-ensaio-os-servidores-sem-ia), sempre na mesma ordem. Os servidores e as imagens deles não mudaram depois dele.

|  | Rattle | Python | Go |
|---|---|---|---|
| Pico de memória | 1,0 MiB | 95 MiB | 15 MiB |
| Tempo de uma resposta, mediana | 137 ms | 141 ms | 142 ms |
| A resposta mais lenta | 0,7 s | 1,4 s | 0,8 s |

Os três deram os mesmos bytes, e nenhuma resposta errada. O tempo é quase todo do PostgreSQL, então alguns milissegundos não dizem qual é o mais rápido. Um assistente de IA também respondeu a [8 perguntas por cada um](journal/phase-6.pt-BR.md#o-ensaio-com-um-assistente-de-ia). Todo número que ele tirou das tabelas estava certo, e ele avisou quando não tinha como saber. Outros assistentes e modelos não foram testados.

## O que cada camada pegou

"Quebrar de propósito" quer dizer que alguém pôs um erro no código para ver se alguma conferência notaria. As [métricas](metrics.pt-BR.md) contam uns 1.070 deles em `rattle/`, da Fase 2 à Fase 6. A prova recusou a maioria, e alguns só foram vistos pelos testes. Ninguém os contou por camada para o projeto inteiro.

| Camada | O que pegou | O que deixou passar |
|---|---|---|
| As provas | Erros postos de propósito, no que a especificação cobre. Um programa que esquece uma conexão [nem compila](journal/phase-4.pt-BR.md) | Uma especificação que estava errada. O cliente Kafka [parava de vez](journal/phase-5.pt-BR.md#o-caso-que-ninguém-tinha-previsto) quando nenhum broker era listado: "A prova estava certa, e a regra não" |
| Quebrar de propósito | Um [teste de mortes](journal/phase-3.pt-BR.md) que nunca matava onde dizia. Um limite de 60 bytes no lugar de 64, que [a prova e os exemplos oficiais aceitaram](journal/phase-4.pt-BR.md#pull-request-3-hmac-e-pbkdf2) | 42 erros foram recusados, e o contrato ainda aceitava [uma resposta do Kafka que nunca existiu](journal/phase-3.pt-BR.md) |
| Os testes, com servidores de verdade | Um defeito do [nosso producer](journal/phase-3.pt-BR.md#depois-do-pull-request-6-o-producer-que-ficou-mudo), que podia ficar mudo depois que o Kafka parava. Um sinal de parada que o consumer em Rattle [via tarde demais](journal/phase-5.pt-BR.md#o-programa-do-consumer-em-rattle), com a prova passando | O consumer em Go [ficava mais lento a cada parte](journal/phase-5.pt-BR.md#o-consumer-em-go-a-gravação-no-postgresql), e só uma medida viu |
| A revisão por outra sessão | Um pedido [enviado para sempre](journal/phase-3.pt-BR.md), que a prova aceitava. Três programas quebrados que [passavam na prova e em todos os testes](journal/phase-5.pt-BR.md#o-programa-do-consumer-em-rattle) | Duas decisões que [podiam parar o serviço](journal/phase-5.pt-BR.md) depois de um reinício, e uma linha que podia mostrar uma senha dos testes |
| O mantenedor | Que três tabelas iguais [podiam esconder a mesma perda](journal/phase-5.pt-BR.md#o-programa-do-ensaio). Um desvio de um erro que [ia deixá-lo escondido](journal/phase-5.pt-BR.md#isso-ia-ficar-mascarado) | Aprovou as especificações que depois se mostraram erradas, assim como as revisões |
| O CI | Um script sem testes, e uma [imagem](journal/phase-5.pt-BR.md) que só era construída com sucesso onde foi escrita | O producer mudo: ele passou quatro vezes seguidas com o defeito lá |
| Os ensaios | Que o primeiro a rodar, e não o Go, parecia gravar o dobro | Que cada gravação no disco era contada três vezes |

**A prova diz que o código faz o que está escrito. Alguém ainda tem que notar o que não foi escrito.** Neste projeto, isso veio de testes com servidores de verdade, de uma revisão que tentou enganar a prova, e de uma pessoa que fez perguntas.

**Achado e deixado como está,** já que o código está congelado: a lista está no [diário da Fase 6](journal/phase-6.pt-BR.md#o-fim-da-fase).

## O preço das provas

|  | Programa | Especificação | Prova | Código de fora |
|---|---|---|---|---|
| Consumer em Python | 1.580 linhas | nenhuma | nenhuma | os clientes do Kafka e do PostgreSQL |
| Consumer em Go | 2.663 linhas | nenhuma | nenhuma | os clientes do Kafka e do PostgreSQL |
| Consumer em Rattle | 16.179 linhas | 7.289 linhas | 16.999 linhas | só a biblioteca padrão do Rattle |

As linhas foram contadas no [fim da Fase 5](journal/phase-5.pt-BR.md#quanto-custou-cada-um), com os comentários e sem os testes, e mudaram pouco desde então. O de Python também usa dois arquivos do producer, com 383 linhas na época e 431 agora, que o de Go tem no próprio código. Não é uma comparação de linguagens. O de Rattle tem os próprios clientes, escritos do zero, e boa parte da diferença é isso.

**O tempo que o assistente de IA levou,** como está nos diários:

| Parte | Tempo |
|---|---|
| As mensagens do Kafka, em Rattle | cerca de 4 h 30 min |
| O cliente Kafka, em Rattle | cerca de 7 h 15 min, dos quais 48 min por um defeito do producer em Python |
| O cliente PostgreSQL, em Rattle, sem senha e depois com senha | cerca de 2 h 20 min para cada metade |
| O consumer em Rattle | só três partes foram cronometradas: 20, 20 e 50 min |
| O consumer em Python | partes de 22, 3, 20 e 35 min |
| O consumer em Go | partes de 15, 40 e 90 min |
| Os servidores MCP | não foram cronometrados |

**Não some para comparar.** Alguns contam a espera pelo mantenedor, e outros não. As especificações do consumer em Rattle não foram cronometradas, nem a maioria das partes dele. As correções posteriores não estão aqui. O mesmo assistente escreveu os três consumers, a partir das mesmas decisões, quando os clientes em Rattle já estavam prontos.

**Para conferir todas as provas de novo** são 8 min 52 s no mini PC, com o cache do projeto vazio. Um módulo sozinho leva de 3 a 17 segundos.

## A linguagem, vista deste projeto

O Rattle é uma prévia de pesquisa, e só tinha um commit quando o projeto começou. Isto é o que um projeto viu, e não um veredito.

| | O que ajudou | O que atrapalhou |
|---|---|---|
| Aprender | A primeira prova passou depois de umas oito rodadas, em dez minutos | Alguns nomes só se acham tentando, como o que uma fatia emprestada tem em uma especificação |
| Escrever provas | No servidor MCP, "a tática padrão provou quase tudo" | Uma ordem de parênteses custou 45 minutos, e um lema com casos demais teve que ser cortado em três |
| Tempo de compilação | Um comando diz em segundos o que falta provar | Cada pasta nova prova a biblioteca padrão inteira de novo, em quase 6 minutos |
| Erros do compilador | Uma vez, uma definição errada de propósito fez ele dizer um nome que nenhum documento tinha | Um nome que falta é recusado, não importa o que o código faça, então 7 dos erros postos de propósito diziam pouco, e foram refeitos |
| Bibliotecas | A biblioteca padrão já escreve um número em decimal, com a prova | Não há Kafka, PostgreSQL, JSON, SHA-256 nem Base64: este projeto os escreveu |
| O programa | 28 MiB de memória, 0,18 MB de imagem, e o menor tempo fora de salvar | O triplo do processador do Go |

**O que ainda falta nela, para um projeto como este:** uma versão com número e um programa pronto para baixar, mais bibliotecas, e um jeito de provar quanta memória e quanta pilha um programa usa. Um programa provado ainda pode ficar sem pilha.

## O que é preciso para repetir isto

**O compilador.** O README do Rattle pede de 4 a 6 horas em 12 núcleos com 32 GiB de memória. Na Fase 0, duas máquinas o construíram:

|  | Contêiner na nuvem | Mini PC |
|---|---|---|
| Processador | 4 núcleos | 6 núcleos, 12 threads |
| Memória | 15 GiB, e 16 de swap | 61 GiB |
| Tempo | 5 h 42 min | 3 h 42 min |

A da nuvem tinha um terço dos núcleos e menos da metade da memória que o README pede. As duas fizeram o mesmo compilador, byte por byte. Para conferir as provas sem ter que construir o compilador, há uma [imagem pública com o compilador](adr/0063-an-image-with-the-compiler.pt-BR.md).

**As nove execuções.** Qualquer pessoa pode refazê-las com as imagens públicas e o programa abaixo. Mas as imagens são para x86-64, outra máquina dá outros números, e o catálogo tem que ser baixado de novo, com o `scripts/capture_catalog.py`. A USGS o corrige o tempo todo, então a carga não vai ser idêntica. O programa precisa de Linux com systemd e GNOME, para manter o computador acordado, e de `--sums` com um arquivo que tenha o SHA-256 do catálogo novo. As imagens, em `ghcr.io/nielsencampos/`, com a tag `phase6-pre-rehearsal`:

```text
tremor-consumer-go      sha256:eb12331037733e068db5ea0ca5610000454717b14289168420db59c4590d322f
tremor-consumer-python  sha256:86fe11f38db9a7f3a53629a4a6d6166ba31c46c509e65673ef3e20c8c3be5b71
tremor-consumer-rattle  sha256:f0e08f6b77cdddf08e027063e455e74f5b39456366ae363fc5e93afeb08c00c7
```

**Com uma execução de cada um, quanto daria para ver?** Que o Rattle é o terceiro, e pouco mais. Nos dois ensaios, com uma execução de cada um, a ordem foi a mesma daqui: Go, Python, Rattle. Mas os 2% entre o Go e o Python são o que o Go muda sozinho, então uma execução de cada um não basta para confiar nessa parte. O tamanho também mudou: o Rattle levou 9% mais que o Go no primeiro ensaio, com imagens anteriores, 5% mais no segundo, e 8% mais aqui. Isso vale para esta máquina e esta carga.

## O que isto não é

- **Não é para produção.** É um laboratório, sem promessa de estabilidade nem de segurança. Nenhum especialista em infraestrutura, DevOps ou segurança o revisou, então ninguém deve usá-lo em produção sem isso.
- **Não está provado por inteiro.** As provas cobrem o que os contratos dizem, em `rattle/`. O [README](../README.pt-BR.md) tem a lista. O que o PostgreSQL faz com o SQL, e o que vai para o log, só é testado.
- **Não é uma comparação de linguagens.** São três programas, para uma tarefa, do mesmo autor. Go e Python são o que o mantenedor usaria para entregar um serviço como este. Rust e Java também servem, e ficaram de fora para caber em uma pessoa e um mini PC.

**O que nunca foi testado:** um consumer que trabalha por dias, uma queda de energia, mais de um broker do Kafka, uma rede entre máquinas, e o tempo do Kafka até a tabela com o producer ao vivo. Ninguém comparou as tabelas com a API da USGS também: "nada se perdeu" é sobre o que estava no Kafka.

## O programa das nove execuções

Ele ficou fora do repositório, já que [nada do que roda muda](adr/0073-nothing-that-runs-changes.pt-BR.md). Ele usa o `scripts/rehearse.py` como está. Este é o texto inteiro:

```python
"""The nine runs of Phase 7: three cycles of the three public images, in one Kafka and one
PostgreSQL, each run with a schema of its own. The parts come from `scripts/rehearse.py`, unchanged.

What is different from it: the order changes in each cycle, a write counts once, and not once in
each layer of the disk, and the computer cannot go to sleep. In `python/` of the repository:

    PYTHONPATH=../scripts uv run --env-file ../.env python nine_runs.py CATALOG --out FOLDER

The folder has to be empty. PostgreSQL stays there at the end, with the nine schemas. It leaves with
1 if something is wrong in any run, or if the tables of two runs are not equal.
"""

import argparse
import contextlib
import json
import re
import signal
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg

import rehearse
from compare_consumers import Failed
from real_kafka import COMPOSE, broker, docker, image

ORDER = ("go", "python", "rattle"), ("python", "rattle", "go"), ("rattle", "go", "python")
NAME = "tremor-nine-runs"
SECTOR = 512


def written_once(container: str) -> tuple[int, int]:
    """
    Asks Docker what a container has used, as `used` of the rehearsal, but takes only the layer of
    the disk with the most writes: the layers have the same bytes.

    Args:
        container (str): Its name.

    Returns:
        tuple[int, int]: The time of processor, in ns, and the bytes written to disk.

    Raises:
        OSError: If Docker does not answer.
        KeyError: If the container is not running.
    """
    with contextlib.closing(rehearse.DockerSocket("localhost", timeout=30)) as line:
        line.request("GET", f"/containers/{container}/stats?stream=false&one-shot=true")
        found = json.loads(line.getresponse().read())
    layers = Counter[tuple[int, int]]()
    for one in found["blkio_stats"]["io_service_bytes_recursive"] or []:
        if one["op"].lower() == "write":
            layers[one["major"], one["minor"]] += one["value"]
    return found["cpu_stats"]["cpu_usage"]["total_usage"], max(layers.values(), default=0)


def disk() -> Path:
    """
    Finds the disk where Docker keeps its files, under all the layers.

    Returns:
        Path: The file where Linux counts what is written in it.

    Raises:
        RuntimeError: As in `docker`.
        CalledProcessError: If Linux does not know the folder.
        Failed: If there is not exactly one disk.
    """
    root = docker("info", "--format", "{{.DockerRootDir}}").strip()
    place = subprocess.check_output(["findmnt", "-no", "SOURCE", "--target", root], text=True)
    layers = subprocess.check_output(["lsblk", "-nslo", "NAME,TYPE", place.strip()], text=True)
    disks = [line.split()[0] for line in layers.splitlines() if line.split()[1] == "disk"]
    if len(disks) != 1:
        raise Failed(f"the files of Docker are in {disks}, and not in one disk")
    return Path("/sys/block") / disks[0] / "stat"


@dataclass
class OneOfNine(rehearse.Run):
    """One run, which knows its cycle and the disk of the machine."""

    cycle: int
    counter: Path

    @property
    def schema(self) -> str:
        """
        Names its schema, which also names its files.

        Returns:
            str: The name.
        """
        return f"{self.consumer}_{self.cycle}"

    def on_disk(self) -> int:
        """
        Reads what the whole machine has written to the disk.

        Returns:
            int: The bytes, since the machine started.
        """
        return int(self.counter.read_text().split()[6]) * SECTOR

    def watch(self, admin: psycopg.Connection) -> dict[str, int]:
        """
        Measures as the rehearsal does, and also what the whole machine wrote meanwhile.

        Args:
            admin (psycopg.Connection): The connection of the administrator.

        Returns:
            dict[str, int]: The last measure.

        Raises:
            Failed: As in `Run.watch`.
            OSError: As in `Run.watch`.
        """
        before = self.on_disk()
        last = super().watch(admin)
        return last | {"machine_written_bytes": self.on_disk() - before}


@contextlib.contextmanager
def awake() -> Iterator[subprocess.Popen[bytes]]:
    """
    Keeps the computer from going to sleep, for `systemd` and for GNOME. It ends with this program,
    also if it is killed, since `cat` ends when nobody holds its input.

    Yields:
        subprocess.Popen[bytes]: What keeps it awake.

    Raises:
        Failed: If one of them does not have it in its list after 10 seconds.
    """
    system = ["systemd-inhibit", "--what=sleep:idle", f"--who={NAME}", "--why=it measures"]
    desktop = ["gnome-session-inhibit", "--inhibit=suspend", f"--app-id={NAME}"]
    command = [*system, "--mode=block", *desktop, "--reason=it measures", "cat"]
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL) as holder:
        lists = (["systemd-inhibit", "--list", "--no-pager"], ["gnome-session-inhibit", "--list"])
        end = time.monotonic() + 10
        while not all(NAME in subprocess.check_output(one, text=True) for one in lists):
            if time.monotonic() > end or holder.poll() is not None:
                raise Failed("nothing keeps the computer awake")
            time.sleep(0.2)
        yield holder


def one_run(run: OneOfNine, holder: subprocess.Popen[bytes]) -> dict[str, Any]:
    """
    Does one run. A problem in it does not stop the next ones.

    Args:
        run (OneOfNine): The run.
        holder (subprocess.Popen[bytes]): What keeps the computer awake.

    Returns:
        dict[str, Any]: Its numbers, and under `wrong` what is wrong with them.
    """
    print(f"{run.schema} starts. Its log: docker logs -f {run.container}", flush=True)
    started = datetime.now(UTC).isoformat(timespec="seconds")
    try:
        found = run.go()
    except Exception as error:  # whatever it is, it goes to the results
        found = {"wrong": [f"{type(error).__name__}: {error}"]}
    if holder.poll() is not None:
        found["wrong"].append("the computer was free to go to sleep")
    return {"cycle": run.cycle, "started": started} | found


def compare(place: rehearse.Database, schemas: list[str]) -> dict[str, list[str]]:
    """
    Compares the tables of the first run with the ones of each other.

    Args:
        place (rehearse.Database): PostgreSQL.
        schemas (list[str]): The runs, in their order.

    Returns:
        dict[str, list[str]]: The rows that only one of the two has, for each pair.

    Raises:
        psycopg.Error: If a schema is not whole.
    """
    first, *others = schemas
    with place.admin() as admin:
        admin.execute("SET work_mem = '1GB'")
        return {f"{first} and {one}": rehearse.differences(admin, first, one) for one in others}


def nine(options: argparse.Namespace, holder: subprocess.Popen[bytes]) -> dict[str, Any]:
    """
    Downloads the images, fills the topic, does the nine runs and compares them. The results are
    written after each run.

    Args:
        options (argparse.Namespace): The options of the command line.
        holder (subprocess.Popen[bytes]): What keeps the computer awake.

    Returns:
        dict[str, Any]: The results.

    Raises:
        Failed: As in `check_sum` and `disk`, and if Docker does not count the bytes written.
        Exception: As in `rehearse`, before the first run.
    """
    consumer, servers = rehearse.split_processors()
    found: dict[str, Any] = {
        "catalog": {
            "file": options.catalog.name,
            "sha256": rehearse.check_sum(options.catalog, options.sums),
        },
        "machine": rehearse.machine()
        | {"consumer_processors": consumer, "server_processors": servers},
        "order": ORDER,
        "runs": {},
    }
    counter = disk()
    postgres = re.findall(r"image: (postgres:\S+)", COMPOSE.read_text(encoding="utf-8"))
    for one in (*rehearse.IMAGES.values(), image(), *postgres):
        docker("pull", "--quiet", one)
    with broker("nine", host=True) as kafka, rehearse.database(servers) as place:
        docker("update", f"--cpuset-cpus={servers}", kafka.name)
        with place.admin():
            if not rehearse.used(place.name)[1]:
                raise Failed("Docker does not count the bytes written here")
        records, malformed = rehearse.fill(kafka, options.catalog)
        found["catalog"] |= {"records": records, "malformed": malformed}
        place.stays = True
        for cycle, names in enumerate(ORDER, 1):
            for name in names:
                run = OneOfNine(name, kafka, place, records, consumer, options.out, cycle, counter)
                found["runs"][run.schema] = done = one_run(run, holder)
                keep(found, options.out)
                print(f"{run.schema}: {json.dumps(done, indent=1)}", flush=True)
        found["differences"] = compare(place, list(found["runs"]))
        keep(found, options.out)
    return found


def keep(found: dict[str, Any], out: Path) -> None:
    """
    Writes the results as they are now.

    Args:
        found (dict[str, Any]): The results.
        out (Path): The folder.
    """
    (out / "results.json").write_text(json.dumps(found, indent=1) + "\n", encoding="utf-8")


def main() -> int:
    """
    Does it all, and says if something is wrong.

    Returns:
        int: The exit code: 0, or 1 if something is wrong.

    Raises:
        Failed: As in `nine` and `awake`, and if the folder of the results is not empty.
        Exception: As in `nine`.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--sums", type=Path, default=rehearse.SUMS)
    options = parser.parse_args()
    options.out.mkdir(parents=True, exist_ok=True)
    if any(options.out.iterdir()):
        raise Failed(f"{options.out} has results already, and nobody writes over them")
    with awake() as holder:
        found = nine(options, holder)
    wrong = [f"{name}: {one}" for name, run in found["runs"].items() for one in run["wrong"]]
    wrong += [f"{pair}: {one}" for pair, rows in found["differences"].items() for one in rows]
    print("\n".join(f"WRONG: {one}" for one in wrong) or "ok: the nine left the same tables")
    return 1 if wrong else 0


if __name__ == "__main__":
    # The parts of the rehearsal ask this module for it, so they count each write once too.
    rehearse.used = written_once
    # So that a SIGTERM to this program also takes away the containers.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    sys.exit(main())
```
