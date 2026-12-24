# Diário da Fase 2: o codec do Kafka

[English](phase-2.md) · **Português (Brasil)** · [Español (Latinoamérica)](phase-2.es-419.md)

O que foi tentado, o que travou, como se resolveu e quanto tempo levou. Um assistente de IA faz o trabalho, no mini PC do mantenedor, onde o compilador do Rattle foi feito na Fase 0. Então os tempos são dessa máquina. As linhas e os tempos de cada módulo estão nas [métricas](../metrics.pt-BR.md).

## Antes do primeiro pull request

23/12/2026. As verificações vieram primeiro, sem mudar nada no projeto.

- **O compilador é o da Fase 0.** O SHA-256 dele continua `f33002fb…5747e0`, e `~/rattle` está no commit fixado, sem nenhuma mudança.
- **Faltava o Bazel.** O mini PC fez o compilador com o Cargo, como o bootstrap faz, e a Fase 0 provou o `here` no contêiner. Então o mini PC nunca teve Bazel. Com a aprovação do mantenedor, o Bazel 9.3.1 oficial, a versão de `rattle/.bazelversion`, foi para `~/.local/bin`, conferido pelo SHA-256 do release.
- **A primeira prova do `here` aqui levou 5 min 41 s,** com o cache vazio. Quase tudo foi a biblioteca: só o teorema da `core` levou uns 4 minutos. A prova do `here` em si leva segundos. O Bazel baixou o Rust que o Rattle fixa, uns 800 MB, e não compilou nada com ele: as regras usam o compilador de `~/rattle` como ele está.
- **Faltava o Python do projeto.** O `.python-version` pede o 3.13.18, e o uv desta máquina, 0.12.23, não conhece essa versão. O CI usa o uv 0.14.0. As verificações locais rodaram com o Python 3.13.16, que o `pyproject.toml` aceita, e o CI verifica com o 3.13.18.

## Pull request 1: um comando para as provas

23/12/2026.

**O que foi feito.** `scripts/check_rattle.sh` prova tudo o que há em `rattle/` e escreve o resumo para colar em um pull request. Antes do Bazel, ele confere se o compilador e o commit do Rattle são os fixados. `scripts/scan_rattle.py` procura o que uma prova pronta não pode ter: um buraco, um axioma, `sorry`, ou uma prova pulada. Ele não precisa do compilador, então o CI também o roda. As duas skills de revisão agora sabem o que procurar no Rattle.

**O que travou, e como se resolveu.**

- **Com o cache, o resumo não dizia nada.** O primeiro resumo não tinha a linha do Bazel, e o script falhava sem mensagem. O Bazel escreve `1 process` quando nada rodou, e o script procurava `processes`. Agora o resumo diz quantas ações rodaram, e que o Bazel reaproveita o resultado de uma ação cujas entradas não mudaram.
- **Os tipos dos alvos têm outros nomes.** Um `rattle_binary` é uma `_binary rule` para o `bazel query`, e cada crate também cria alvos `.dev` e `.tests`. A lista de alvos do resumo deixa esses dois de fora.

**Quebrado de propósito.** O `here` foi mudado para sair com 0 com qualquer resposta. O script falhou em 2 segundos, com o erro da prova, e o arquivo voltou a ser o que era.

## Pull request 2: os bytes na rede

23/12/2026. Notas de laboratório: cada tentativa, em ordem, com o que ela mostrou. Das 23:54 às 00:14 UTC, do primeiro arquivo ao commit, com a revisão do pull request 1 no meio.

**Estudado antes.** O guia do Rattle e o exemplo de zlib dele. Lá, um parser é uma função em AnTT dos bytes para um valor e os bytes depois dele, ou nada. Um leitor recebe `&mut &[u8]`, e o contrato dele é `result leaving input.new ≡ spec input.old`. A biblioteca já prova `split_first_chunk`, `split_at_checked` e `from_be_bytes`, então um leitor de dois bytes tem três linhas.

**As tentativas.**

| # | O quê | Resultado |
|---|---|---|
| 1 | Só `read_u8` e `read_u16` | `.dev` em 1,4 s, `build` em 2,9 s, sem nenhuma resposta à mão |
| 2 | `read_u16` com little-endian, de propósito | Recusado: o objetivo `returns` ficou aberto |
| 3 | Todos os leitores e escritores de tamanho fixo, e `read_bytes` | Um erro: uma cláusula escreveu o `none` da especificação, e não `None`. Depois, provado, de novo sem resposta à mão |
| 4 a 6 | Varints, lidos e escritos por uma recursão que segue a especificação | Três execuções para achar os nomes das medidas: `read_groups-size-type`, uma função dos argumentos |
| 7 | Os objetivos que sobraram | Dois: um limite para `128 ^ most`, e o `++` no escritor. Um lema e duas leis de listas no tactic padrão |
| 8 | O mesmo | Argumentos implícitos vão pelo nome, `{n = 128}`. Depois, provado em 3,1 s |
| 9 a 11 | Lemas em `lemmas/` | Uma linha `mod` fica no topo do arquivo. Os lemas passariam a importar o arquivo que os lista, então as definições foram para `specs/Wire.antt` antes de se tentar isso |
| 12 a 14 | Idas e voltas de tamanho fixo, com e sem sinal | O `grind` prova cada uma, uma vez para cada sinal de um número com sinal: com um número como tamanho, os bytes se calculam até o fim. A biblioteca do Rattle prova `of_big_endian (big_endian 8 n) ≡ n` com `omega`, pelo mesmo motivo |
| 15 a 17 | Ida e volta dos varints, por indução | O `omega` não via uma hipótese ligada como `_`: ela precisa de nome |
| 18 a 20 | Zigzag, e os varints como cadeias dos lemas | Provado |

**Quebrado de propósito.** Cada mudança sozinha, e depois desfeita. O build recusou as oito:

- Um lema falso: uma ida e volta de dois bytes, para valores abaixo de 2 elevado a 17.
- Um escritor que esquece o bit de cima de um grupo.
- Um varint com o sinal errado.
- Um varint sem sinal que aceita 35 bits.
- Um `read_u32` que não avança a entrada.
- Um `read_bytes` que devolve a entrada inteira.
- Um varint de até 6 bytes.
- Na primeira tentativa, little-endian.

**Erros que dizem por quê.** A sessão principal pediu erros que o log da Fase 5 possa usar: um caso para cada falha, com os valores que importam. Os leitores davam `None` para qualquer falha, então agora dão `Result<T, Error>`. A especificação diz qual erro vem, com quais valores: `Short` com os bytes pedidos e os que restavam, `VarintTooLong`, e `VarintTooLarge` com os bits. Foram três execuções, e nenhuma prova cresceu: o tactic padrão continua respondendo tudo. Os defeitos foram plantados de novo, com dois a mais sobre os erros: o caso errado, e uma contagem errada dos bytes que restavam. Os nove foram recusados.

**O formato contra o do Kafka.** As provas dizem que a leitura desfaz a escrita. Um erro feito do mesmo jeito nos dois lados passaria. Por isso, os testes usam os varints dos testes do próprio Kafka, o `ByteUtilsTest` do Kafka 4.4.0: 14 varints sem sinal, 21 varints e 43 varlongs, cada um escrito como aqueles bytes e lido de volta. Um byte trocado de propósito fez o teste falhar.

**Uma diferença do Kafka, de propósito.** O decodificador do Kafka guarda os bits de baixo do último byte de um varint e descarta o resto, então `ff ff ff ff 1f` é um varint válido para ele. Nenhum valor que o Kafka escreve tem esses bits, e o nosso os recusa. Um teste mostra isso, e a [decisão 14](../adr/0014-a-reader-that-says-why.pt-BR.md) diz por quê.

**A revisão do pull request 1.** A sessão principal achou três brechas nas verificações. Cada uma foi mostrada falhando antes da correção:

- `proved = 0`, `proved = P` e `proves_on_build = None` passavam na busca: três testes novos falharam antes da correção. Agora qualquer coisa que não seja `True` falha, também um valor entre aspas, que a busca transforma em espaços. Esse último escapou da primeira correção.
- Num arquivo `.rt`, um caractere como `b'"'` abria um texto falso e escondia o código até a próxima aspa. Dois testes novos falharam antes da correção.
- Um alvo marcado como `manual` aparecia como provado, embora o `bazel build //...` o pule. Um alvo feito para isso passou na verificação, e agora falha. No caminho: as regras do Rattle também marcam os testes de cada crate como `manual`, então eles nunca eram construídos. O script agora os constrói pelo nome.

### A revisão do pull request 2

A sessão principal aprovou o código e pediu textos antes do merge: inglês simples em cada função pública, a regra no `CLAUDE.md` e na skill de revisão, e uma leitura do pull request inteiro como se fosse de outra pessoa. Só mudaram comentários e docs. Nenhum código, contrato, especificação ou prova.

**O que cada função pública diz agora.** O que recebe, o que devolve, quando falha e com qual erro, e o que acontece com `input` ou `out`. Quem não lê AnTT consegue conferir a função por esse texto. O Rattle não tem um formato próprio para isso: a biblioteca dele escreve frases simples. Então cada função tem quatro linhas curtas: `Takes`, `Gives`, `Errors`, e `input` ou `out`.

**Duas coisas que os contratos não dizem, agora escritas.**

- Depois de um erro, o contrato de um leitor não diz nada sobre `input`. Hoje um leitor de tamanho fixo deixa `input` onde estava, e um varint o avança além dos bytes que leu, mas nada disso é provado. Os textos dizem só que nada é prometido, e que quem chama o descarta, como a decisão 14 já diz.
- No `here`, o contrato prova o que o código de saída 0 quer dizer. O que 1 a 5 querem dizer é só o código, que o `check_here.py` testa para 0, 2, 4 e 5. O texto diz isso.

**Os meus próprios erros, achados na leitura.**

- As métricas do `wire` foram contadas antes dos últimos comentários: 101 linhas de especificação, 140 de prova e 189 de testes, quando o `wc -l` dava 106, 153 e 192. A sessão principal achou primeiro.
- O diário dizia "uns 25 minutos" para o trabalho. As notas dão das 23:54 às 00:14 UTC, com a revisão do pull request 1 no meio.
- O diário dizia que os lemas não podem importar o arquivo que os lista. Isso nunca foi tentado: as definições mudaram antes.
- Dizia que cada ida e volta de tamanho fixo é uma chamada de `grind`. As com sinal levam duas, uma para cada sinal.
- Atribuía só aos caracteres os cinco testes que falharam antes da correção da busca. Três eram sobre `proved`, e dois sobre caracteres.
- Quatro comentários não eram bem verdade ou faltavam: o formato de um varint estava em cima da definição errada, o zigzag não dizia em que sentido, `varint_bytes` não dizia que um valor grande demais sai cortado, e `zigzag_fits_64` não tinha nenhum.

**A disposição de `rattle/`.** A sessão principal pediu 100 colunas, como no Python, com os formatadores do próprio Rattle. Só a disposição podia mudar, nunca o que o código diz.

- O `rattle_format`, do `tools/format` do Rattle, é construído a partir do nosso módulo, sem mudar nada em `~/rattle`. Ele já estava no cache do Bazel. Formatou os três arquivos `.rt` em 3 milissegundos e não recusou nenhum. A largura dele é 100, mas ele quebra algumas chamadas antes, como o `rustfmt`: os vetores longos dos testes viraram quatro linhas cada, e cada `if` de uma linha se abriu.
- O `antt fmt` leu só 4 dos 8 arquivos `.antt`. Ele quebra as linhas pelas fixidades dos operadores, que lê em cada módulo importado. As nossas provas importam `RattleGenerated.Prelude` e `Rattle.CRATE.crate.needs`, e a especificação do `wire` importa `Rattle.wire.types`, e esses módulos o compilador cria: nenhum arquivo os tem. Nos 4 que leu, ele tirou três linhas em branco e ordenou uma lista de importações.
- No começo havia 88 linhas acima de 100 caracteres, e não as 42 da revisão: 46 a mais vinham dos meus próprios comentários, que eu tinha quebrado em 110. Depois dos dois formatadores, 20 linhas de código foram quebradas à mão.
- Sem espaços e comentários, cada arquivo é igual ao de antes, fora a ordem dos nomes naquela lista de importações. Depois, as provas e os testes passaram de novo.
- O `scan_rattle.py` agora falha com uma linha acima de 100 caracteres. Ele conta caracteres, não bytes, e um teste tem uma linha de 100 caracteres, quase todos `ℕ`, que ocupa três bytes. O `check_rattle.sh` também confere a disposição, em menos de um segundo. Um `.rt` e um `.antt` dispostos errado de propósito fizeram o script falhar.
- Erro meu: primeiro eu quebrei os comentários linha a linha, o que deixou pedaços como "end too" sozinhos numa linha. Refiz por parágrafo. Depois, uma busca por linhas com um número ímpar de crases achou dois trechos de código partidos ao meio, e dois intervalos partidos de um jeito que "- 1" parecia um item de lista.

A revisão disso tudo achou duas coisas no meu próprio script. Sem o `antt` que o Rattle compilou, a conferência da disposição lia 0 de 8 arquivos e passava: mostrado ao rodar a função dela com uma pasta que não existe. Agora ela para com uma mensagem clara. E quando a disposição estava errada, o script parava antes de apagar a sua cópia dos arquivos, que ficava em `/tmp`: a do teste anterior ainda estava lá. Agora a cópia some sempre que o script termina.

As linhas foram contadas de novo no fim de tudo, depois dos textos e da disposição: o `wire` tem 459 linhas de programa e 238 de testes, 120 de especificação e 159 de prova, e o `here` tem 57, 53 e 70. Os comentários e as linhas mais curtas explicam o aumento.

## Pull request 3: CRC32C

23/12/2026. Notas de laboratório, em ordem.

**A definição primeiro, conferida antes de qualquer código.** O RFC 3720, na seção 12.1, define o CRC32C como uma divisão de polinômios sobre GF(2) por 0x1_1EDC_6F41, e o apêndice B.4 tem 5 exemplos. O texto diz que o bit 7 de cada byte vem primeiro. Um programa curto em Python leu a definição dos dois jeitos: com o bit 7 primeiro, nenhum dos 5 exemplos sai, e com o bit 0 primeiro saem os 5, e E3069283 para "123456789". Então a especificação segue os exemplos, como o Kafka, e o comentário dela diz isso. A especificação é essa divisão, um coeficiente por vez, como um registrador de 32 bits.

- O `lemmas/Vectors.antt` faz o verificador calcular os 6 exemplos só a partir da definição, sem nenhum código. A primeira execução recusou o `bit_xor` de `native.Bits`, onde ele é privado: ele vem de `Prim.Native.Nat`. Dois exemplos precisaram de `unfolding replicate`.
- Quebrado de propósito: com o gerador do CRC32 comum, `0xEDB88320`, os 6 exemplos falharam. Com E3069284 como esperado, o build recusou.
- O mantenedor aprovou a especificação. A sessão principal a tinha comparado com uma divisão de polinômios independente e com a biblioteca do Google, em 5.000 mensagens aleatórias. Daí em diante, só o primeiro comentário dela mudou, para citar a seção 12.1 e o apêndice B.4. Sem os comentários, o texto dela é igual ao aprovado.

**A tabela, e a prova que a liga à definição.**

| # | O quê | Resultado |
|---|---|---|
| 1 | O código: uma tabela de 256 números, e um laço de um byte por vez | O tactic padrão provou o laço e o resultado, com o invariante. Sobrou um objetivo: que a tabela faz o que 8 passos da divisão fazem |
| 2 | O plano, com buracos: um passo é linear para o xor, e 8 passos sobre um múltiplo de 256 só dividem por 256 | Os buracos mostraram do que cada parte precisava |
| 3 | Os quatro lemas | Todos passaram na primeira execução: o `grind` provou a linearidade de um passo, com as leis do xor |
| 4 a 8 | Dar nome à tabela numa prova | Ela é `TABLE-value`, em `Rattle.crc32c.crate.contracts`. Outros quatro módulos foram tentados antes. O arquivo precisa do cabeçalho do alvo, e o nome leva um nível |
| 9 | As 256 entradas contra a definição | `table_is`, por `refl`: o verificador calcula as 256 entradas |
| 10 a 14 | Ler uma entrada, e a resposta ao último objetivo | Um erro: o nível de `table_is` precisava ser escrito. Depois, provado em 2,6 s |

**Quebrado de propósito**, cada mudança sozinha, todas recusadas: uma entrada errada (a primeira que não é zero, e a última), duas entradas trocadas, um deslocamento de 7, um índice módulo 255, um registrador que começa em 0, sem o complemento no fim, e um laço que pula os bytes zero.

**Testado no código compilado**, 5 testes: os 5 exemplos do RFC 3720, "123456789", nenhum byte, que dá 0, e o exemplo do `Crc32CTest` do próprio Kafka 4.4.0, "Some String", que dá 608512271. Um valor errado, de propósito, fez o teste falhar.

**Kafka.** O Kafka 4.4.0 calcula o CRC32C com o `java.util.zip.CRC32C` do Java, sobre os bytes de um batch do campo `attributes` até o fim. O pull request 6 precisa disso.

## Pull request 4: cabeçalhos e ApiVersions v3

23/12/2026. Notas de laboratório, em ordem.

**O código-fonte primeiro.** O site do Kafka agora monta as páginas com JavaScript, então cada regra veio do repositório, na tag 4.4.0: os esquemas JSON das mensagens, o `Type.java` para os textos e arrays compactos, o `TaggedFields.java` e o gerador dos leitores, `MessageDataGenerator.java`, para os tagged fields, e o `ApiVersionsResponse.parse` para um broker que não aceita a versão 3.

**Bytes reais.** O `scripts/capture_kafka.py` monta a requisição à mão a partir dos esquemas e a envia ao Kafka do nosso Compose, num projeto separado, derrubado depois. O Compose pede as senhas do PostgreSQL até para subir só o Kafka, então valores descartáveis foram no ambiente daquele único comando. A resposta tem 734 bytes: 77 APIs, Fetch de 4 a 18, Metadata de 0 a 13, ListOffsets de 1 a 11 e ApiVersions de 0 a 5, como no plano, e os tagged fields 0, 1 e 2, que este cliente não conhece.

**A especificação, mostrada antes da prova.** O mantenedor a aprovou com duas mudanças, ambas conferidas no código-fonte: o código de erro 35 para o leitor com `UnsupportedVersion`, e o comentário sobre as tags em ordem diz que o leitor que o Kafka gera para esta mensagem não as confere.

**As provas.**

| # | O quê | Resultado |
|---|---|---|
| 1 a 3 | Tamanhos compactos e tagged fields, com as tags em ordem crescente | O tactic padrão os provou sozinho. Três defeitos plantados: todos recusados |
| 4 a 6 | A requisição | Duas leis de listas no tactic padrão, depois provada sozinha |
| 7 a 9 | A resposta | Cada leitor precisava de "tamanho da entrada no máximo o total". Calcular a posição como o total menos o tamanho, ou 0, como faz a subtração da especificação, tirou isso. Depois sobrou um objetivo: a recursão que junta as APIs |
| 10 a 13 | Esse objetivo | Um lema, `after_one`, e uma resposta de oito passos |
| 14 a 25 | A ida e volta da resposta | O `grind` falhou seis vezes. A causa: no AnTT, o `++` agrupa à esquerda, `a ++ b ++ c` é `(a ++ b) ++ c`. Com peças que se calculam, como o `big_endian`, isso não importa. Com peças que não se calculam, como os bytes de uma contagem, importou. Todos os enunciados agrupados à direita, e um lema que reagrupa, resolveram. Uns 45 minutos |
| 26 | A ida e volta da requisição | Agrupada à direita desde o começo: passou na primeira execução |

**O ponto cego dos 24 GiB.** O mantenedor pediu que uma contagem enorme de APIs não reservasse memória, e que um teste mostrasse isso. O decodificador usava `Vec::new()` e um `push` para cada API, e um teste com uma contagem de 2^32 - 2 passou. Então o código foi mudado de propósito para `Vec::with_capacity(count)`, que pede uns 24 GiB. A prova passou, já que o contrato não diz nada sobre memória. O teste passou também, já que o Linux reserva sem reclamar memória que ainda não é usada, então o teste só mostrava que o leitor para rápido. Os leitores gerados do Kafka recusam uma contagem acima dos bytes que restam, antes de reservar memória, e o mantenedor escolheu essa regra: `TooMany`, para a contagem de APIs e de tagged fields, depois da conferência do `null`. Agora está provado que uma contagem acima dos bytes que restam é recusada. Que nada mais é reservado é só a leitura do código: um `Vec::with_capacity(count)` antes dessa conferência ainda passaria na prova. A mesma regra vale para as próximas mensagens da fase.

**Quebrado de propósito**, cada mudança sozinha. Com as provas ligadas, 17 mudanças, todas recusadas: 3 nas peças compactas; versão 2 na requisição, o `client_id` como compacto, sem tags depois do cabeçalho, um tamanho errado; o erro 35 não conferido, bytes sobrando aceitos, as tags de uma API não puladas, a versão mais baixa trocada com a mais alta, o campo errado num erro, um array `null` lido como vazio; e quatro no `TooMany`, sem a conferência ou recusando uma contagem igual aos bytes que restam. Com as provas desligadas, o cabeçalho lido como versão 1: o teste com a resposta real falhou, com outros 6.

**Testado**, 12 testes: a requisição é, byte a byte, a que o broker respondeu; a resposta real; cada um dos seus 734 prefixos é um erro; os bytes do erro 35 que a sessão principal deu; uma tag desconhecida; tags repetidas ou menores; os dados de uma tag longos demais; um array `null`; uma contagem enorme; os dois lados do limite, para as APIs e para as tags; e um byte depois do fim.

**O furo da pilha.** A sessão principal achou um segundo ponto cego, e este era um furo de verdade no decodificador. As APIs e os tagged fields eram lidos por recursão, uma chamada para cada, e cada chamada gasta pilha. Uma resposta válida com 60.000 APIs, de 7 bytes cada, esgotou a pilha no teste, "ran out of room"; com 40.000, passou. A prova não viu isso, e não podia: o `THREAT_MODEL.md` do Rattle diz que um programa provado ainda pode ficar sem pilha. As tags passaram com 3 milhões, mas só porque o compilador trocou a última chamada por um salto, o que nada promete. Então as duas agora são laços com invariante: o que foi lido, mais o que falta a partir daqui, dá o que ler tudo desde o começo dava. A especificação não mudou. O tactic provou quase tudo sozinho. Respondidos à mão: a volta do laço das APIs, com o `after_one` de novo, e o erro nos dados de uma tag, por meio de três lemas pequenos, já que o `grind` parou no próprio limite com todos os fatos do laço ao alcance. Os testes com um milhão de APIs e com um milhão de tagged fields passam em 0,2 s. Rodados sobre o código recursivo antigo, o milhão de APIs falhou com "ran out of room", e o milhão de tags passou. Quatro defeitos plantados nos laços, todos recusados. Agora está provado que o decodificador nunca entra em pânico. Que ele não fica sem pilha são os testes e a leitura do código. A regra está no `CLAUDE.md` e na skill de revisão: nenhuma recursão cuja profundidade venha da entrada. A recursão de um varint, de no máximo 10 chamadas, fica.

**Para a Fase 5.** O `tools/stack-depth` do Rattle confere, sem rodar nada, que a pilha de um programa tem limite, seja qual for a entrada. Ele precisa de um programa provado e construído com `baseline = True`, e de uma lista de cada ciclo de recursão com o seu limite. O consumer da Fase 5 é um programa assim, então pode usá-lo. Ele não foi usado aqui: o codec é uma biblioteca, e a ferramenta lê um programa inteiro.

## Pull request 5: Metadata v4 e ListOffsets v1

24/12/2026. Notas de laboratório, em ordem.

**As fontes primeiro.** Os esquemas JSON das duas mensagens na tag 4.4.0, e o `MessageDataGenerator.java` para as versões que não são flexíveis: cabeçalho de requisição v1, cabeçalho de resposta v0, strings com tamanho `int16`, arrays com contagem `int32`, e nenhum tagged field. Qualquer tamanho negativo é `null`, e num campo que não pode ser `null` é um erro. Um `BOOLEAN` é verdadeiro para qualquer byte diferente de 0.

**Bytes reais.** O `scripts/capture_kafka.py` agora também manda Metadata v4 para `earthquakes` e para um tópico que não existe, que o broker não deve criar, e ListOffsets v1 para o offset mais antigo e o mais novo da partição 0. O Kafka do nosso Compose rodou num projeto próprio, com o tópico e 3 mensagens mandadas pelo produtor de console do Kafka, e foi derrubado depois, com os volumes. Só os 4 arquivos novos ficaram: a nova resposta do ApiVersions era diferente da guardada, como esperado. Um leitor independente em Python leu os 4 sem sobrar nada: broker 1 em localhost:19092, o tópico com a partição 0 liderada pelo broker 1, código de erro 3 para o tópico que não existe, offset 0 para o mais antigo e 3 para o mais novo.

**A especificação, mostrada antes da prova.** O mantenedor aprovou sem mudanças. A sessão principal tinha conferido cada campo, os valores especiais e as regras de `null`, `BOOLEAN` e `TooMany` no código do Kafka 4.4.0.

**As provas.**

| # | O quê | Resultado |
|---|---|---|
| 1 a 2 | As especificações: as peças das versões que não são flexíveis, depois as duas mensagens | Um erro: faltava um `import` |
| 3 a 6 | As especificações nas 4 respostas reais, calculadas pelo verificador sem código | Dão o que o leitor em Python leu. Duas mudanças de propósito, recusadas: a porta 19093, e uma especificação sem o campo `is_internal`, que então achou bytes sobrando |
| 7 a 10 | O código: strings, arrays, `BOOLEAN`, as duas mensagens | A tática provou tudo menos a volta dos 5 laços que juntam uma `struct` cada. Um lema genérico, `turn`, responde os 5, cada um de primeira |
| 11 a 18 | As idas e voltas: as peças, as duas respostas, as duas requisições | Todas de primeira menos uma: na requisição do ListOffsets contei 8 peças onde há 7 |
| 19 | Os testes, com índice numa lista | Cada índice pede a prova de que o item existe. Uma função auxiliar que devolve `None` tirou essa necessidade |

**As cópias dos bytes.** O Rattle não tem `include_bytes!`, então os bytes de `testdata/kafka-4.4.0/` tinham uma cópia em `src/captured.rt`, para os testes, e mais uma, escrita uma vez à mão, em `lemmas/Captured.antt`, para os lemas sobre as especificações. O mantenedor pediu que a segunda cópia também fosse conferida. Agora o `scripts/rattle_testdata.py` escreve as duas: `lemmas/CapturedBytes.antt` guarda os bytes, no formato do `antt fmt`, e o `Captured.antt` os usa pelo nome. Um teste em Python falha se qualquer cópia for diferente do que o script escreve.

**O que os valores especiais querem dizer.** A documentação das funções diz, e diz que isso vem do Kafka e não está provado: `leader_id` −1 é uma partição sem líder; offset e `timestamp` só valem com código de erro 0, e vêm −1 com erro; e o offset mais novo é o da próxima mensagem, não o da última. Com 3 mensagens, a captura deu 3.

**Quebras de propósito**, uma de cada vez, com as provas ligadas. 13 mudanças, todas recusadas: `AllowAutoTopicCreation` verdadeiro, versão 5, `replica_id` 0; tamanho negativo lido como string vazia; sem `TooMany`, e contagem igual aos bytes que restam recusada; só o byte 1 lido como verdadeiro; o `rack` lido como string que não pode ser `null`; réplicas e réplicas em sincronia trocadas; `timestamp` e offset trocados; cada partição guardada duas vezes, que o verificador de empréstimos recusou antes da prova; uma partição a menos; um byte a mais aceito. E as 2 nos bytes reais, acima.

**Testado**, 19 testes: as duas requisições de cada mensagem são, byte a byte, as que o broker respondeu; as 4 respostas reais; todo prefixo de cada uma delas é erro; um byte depois do fim; tamanhos negativos onde `null` não é permitido; os dois lados do limite do `TooMany` para cada um dos 7 arrays: brokers, tópicos, partições, réplicas e réplicas em sincronia na Metadata, tópicos e partições na ListOffsets; e um milhão de itens de quatro jeitos: um milhão de brokers, um milhão de réplicas numa partição, e 250.000 tópicos de 4 partições cada, na Metadata e na ListOffsets, para testar também listas dentro de listas. Todos passam em 0,6 s. A revisão pediu o byte depois do fim, o limite dos 5 arrays que não tinham teste dele e a quarta resposta cortada em cada tamanho.

## Pull request 6: record batch v2

24/12/2026. Notas de laboratório, em ordem. O mantenedor permitiu dividir o Fetch em dois: este pull request lê os batches de records, e o próximo lê o Fetch v4 em volta deles.

**As fontes primeiro.** Na tag 4.4.0 as classes dos records foram para `common/record/internal`. O `ByteBufferLogInputStream.nextBatch` divide os bytes em batches e para sem erro num cortado. O `DefaultRecordBatch` dá a posição de cada campo, os bits dos `attributes` e o CRC32C, que cobre os bytes dos `attributes` até o fim. O `DefaultRecord.readFrom` lê um record, e o `CompletedFetch` é o consumidor que pula records e batches de controle. O `Utils.readBytes` dá `null` para qualquer tamanho negativo.

**Bytes reais.** Um tópico `batches` com 2 batches, mandados pelo produtor de console do Kafka: 5 records (`key = null`, `key` vazia, `value = null`, `value` vazio, um `header` com `value = null` e um com `value` vazio), depois 3. O produtor de console exige um `header` em toda linha quando lê `headers`, então a primeira tentativa mandou um record só, e o tópico foi refeito. Foram capturadas cinco respostas do Fetch v4: a partir do offset 0, a partir do offset 2, do fim do log, com no máximo 184 bytes, e para um tópico que não existe. O primeiro limite, 240, não cortava nada, porque os dois batches somam 234 bytes. No tópico que não existe, `aborted_transactions` vem vazio, e não `null`. As capturas da Metadata e da ListOffsets saíram idênticas às guardadas, então o script é reproduzível. A docstring dele agora diz o que precisa existir antes: os tópicos e as mensagens.

**A especificação, mostrada antes da prova.** O mantenedor aprovou com as duas propostas: num batch cortado, o tamanho declarado tem de ser pelo menos 49, e o cliente da Fase 3 pula os records antigos e esconde os batches de controle. O [ADR 16](../adr/0016-the-codec-reads-all-the-client-chooses.pt-BR.md) registra as duas.

**As provas.**

| # | O quê | Resultado |
|---|---|---|
| 1 a 5 | A especificação | `data` e `record` são palavras reservadas no AnTT; uma definição tem de vir antes do uso; um parâmetro chamado `records` escondia o nome do módulo da especificação |
| 6 | O código | A tática provou sozinha os leitores, o batch com o CRC, o record, o `header` e a olhada no que vem depois |
| 7 a 8 | Os laços dos records e dos `headers` | Respondidos com `turn`, como no pull request 5 |
| 9 a 13 | O laço dos batches | O invariante guarda um limite de passos pelo menos do tamanho dos bytes que restam, então nenhum lema sobre esse limite é preciso. Seis lemas pequenos passaram de primeira; as quatro respostas levaram três rodadas |
| 14 a 20 | As idas e voltas: `header`, record, batch com o CRC, e o conjunto | Todas de primeira menos duas. O passo da indução sobre os batches passou da profundidade do `grind`, e um lema próprio resolveu. O CRC32C de bytes cabe em 32 bits, o que o `bit_xor-lt-two-pow` prova |
| 21 a 23 | Um batch com CRC errado é sempre recusado | `crc_checked`: quaisquer bytes que o leitor de batch aceite têm, nos 4 bytes depois do magic, o CRC32C dos bytes depois deles |
| 24 | As especificações nos records reais | O verificador calcula o CRC32C dos dois batches reais e os lê. Um corte de 51 em vez de 50, e um `value` vazio em vez de `null`, foram recusados |

**Sem `break`.** Não apareceu exemplo de `break` num laço com invariante, então o laço dos batches usa o `ahead`, que olha o que vem depois sem ler: o tamanho de um batch inteiro, ou 0. O laço continua enquanto não for 0.

**Quebras de propósito**, uma de cada vez, com as provas ligadas. 16 mudanças, todas recusadas: sem conferir o CRC; o CRC sobre os bytes errados; magic 1 aceito; a compressão lida de 2 bits; o bit de controle lido do bit 16; `key` negativa lida como vazia; `key` de `header = null` aceita; tamanho de record igual aos bytes que restam recusado; o tamanho do record não conferido; bytes depois dos records aceitos; sem `TooMany` nos `headers`; corte com tamanho 48; o magic de um batch cortado não conferido; um batch inteiro bem no fim lido como cortado; contagem negativa de records lida como 0; o delta do `timestamp` lido como varint. E as 2 nos records reais, acima.

**Testado**, 16 testes: os dois batches reais, com cada caso de `null` e vazio; os records antes do offset pedido; nenhum record; um batch cortado; um bit trocado de cada vez em cada uma das 113 posições sob o CRC de um batch real, 904 trocas, todas `BadCrc`; um batch bom e depois um ruim, que dá erro e nenhum record; o menor batch; outro magic, inteiro e cortado; os `attributes`; as contagens de records e `headers` no limite; o tamanho de um record; bytes depois dos records; um milhão de records num batch, um milhão de `headers` num record e um milhão de batches sem records. Todos passam em 1,4 s.

## Pull request 7: Fetch v4

24/12/2026. Notas de laboratório, em ordem. A especificação foi aprovada com o pull request 6, e nada nela mudou, então não foi mostrada de novo.

**As peças.** A requisição: cabeçalho v1, `replica_id` −1, o tempo máximo de espera, o mínimo e o máximo de bytes, o nível de isolamento 0, e uma partição de um tópico com o seu offset e o seu máximo de bytes. A resposta: cabeçalho v0, o `throttle_ms`, e para cada partição o código de erro, o `high_watermark`, o `last_stable_offset`, as transações abortadas, um `ARRAY` que pode ser `null`, e os records, NULLABLE_BYTES que o `records.rt` lê. Um leitor novo no `classic.rt`: a contagem de um `ARRAY` que pode ser `null`, também com `TooMany`. Os records são lidos com posições contadas do início da resposta: o leitor deles recebe como `total` a posição em que eles terminam.

**As provas.**

| # | O quê | Resultado |
|---|---|---|
| 1 a 2 | A especificação | Faltava um `import`, e uma definição vinha depois do uso |
| 3 | O código | A tática provou sozinha a requisição, os leitores, os records e a partição |
| 4 | Os três laços: transações abortadas, partições, tópicos | Respondidos com `turn`, como antes: todos de primeira |
| 5 a 6 | As idas e voltas da resposta | Dois lemas gerais, para arrays cujos itens voltam como uma visão do que foi escrito, já que batches inteiros voltam com corte 0. Um acerto: uma subtração onde o certo era `at` |
| 7 | A ida e volta da requisição | De primeira, com um `grind` sobre doze peças |
| 8 | As especificações nas 5 respostas reais | O verificador as lê inteiras, com records e CRC. Uma lista vazia de transações abortadas trocada por `null` foi recusada |

**Quebras de propósito**, uma de cada vez, com as provas ligadas. 12 mudanças, todas recusadas: versão 5, nível de isolamento 1 e `replica_id` 0 na requisição; os dois limites de bytes trocados; transações abortadas `null` lidas como vazias; sem `TooMany` nelas; tamanho −1 dos records não lido como `null`; as posições dos records contadas a partir do lado errado; o `high_watermark` trocado com o `last_stable_offset`; os dois campos de uma transação abortada trocados; um byte a mais aceito; uma partição a menos. E a das respostas reais, acima.

**Testado**, 12 testes: as cinco requisições são, byte a byte, as que o broker respondeu; as cinco respostas reais; todo prefixo de cada uma delas é erro; records com tamanho −1 são `null`, e com mais bytes que os que restam são erro; um bit trocado num batch real dá `BadCrc` na sua posição na resposta; as contagens de transações abortadas, partições e tópicos no limite; um byte depois do fim; 250.000 tópicos de 4 partições cada, um milhão de partições em listas numa lista; e um milhão de transações abortadas. Os 61 testes do codec passam em 1,6 s.

## Pull request 8: o fim da fase

24/12/2026. Notas de laboratório, em ordem.

**As provas podem rodar no CI?** Tudo o que o `scripts/check_rattle.sh` prova e testa rodou com 4 processos, `--jobs=4`, a partir de caches vazios: um `--output_base` novo e um `--disk_cache` novo, numa pasta temporária no disco, já que aqui o `/tmp` fica na memória. Os caches que existem ficaram como estavam. Um script somou, a cada quarto de segundo, a memória do servidor do Bazel, de todos os processos abaixo dele e do cliente.

| | Na `main`, antes das correções | Depois das correções |
|---|---|---|
| Tempo total | 5 min 52 s | 5 min 56 s |
| O build, que prova | 5 min 42 s, dos quais 5 min 35 s na cadeia mais longa | 5 min 46 s, dos quais 5 min 17 s na cadeia mais longa |
| Os testes | 2 s | 2 s |
| Pico de memória, todos os processos | 16,0 GiB (7 processos) | 15,1 GiB (7 processos) |
| Disco | 15 GiB: 7,7 GiB de saída, 7,3 GiB de cache | 15 GiB: 7,7 GiB de saída, 7,3 GiB de cache |

Quase todo o tempo é a biblioteca padrão do Rattle: só o teorema do `core` leva minutos, e as provas deste projeto levam segundos. Um `runner` padrão do GitHub para repositório público tem 4 CPUs, 16 GB de memória e 14 GB de disco. As duas rodadas diferem em quase 1 GiB no pico, conforme as ações que calham de rodar juntas. Os dois picos ficam em 16 GiB ou logo abaixo, sem sobra para o sistema, e o disco passa de 14 GB, então as provas, como estão, não cabem ali. O mantenedor manteve o [ADR 8](../adr/0008-proofs-run-outside-github.pt-BR.md): as provas ficam fora do GitHub, e o CI não mudou. Um `runner` próprio, no mini PC, caberia, mas o repositório é público, e um pull request de fora poderia rodar o seu código nessa máquina.

**A auditoria.** A `/ponytail-audit` do projeto inteiro achou 5 coisas, todas corrigidas aqui:

1. Os READMEs e a página inicial diziam que a Fase 2 não tinha começado. Agora dizem o que está provado e o que só foi testado.
2. A arquitetura punha os clientes de Kafka e PostgreSQL nas Fases 2 a 4. São as Fases 3 a 4.
3. A captura, rodada como a docstring dizia, sobrescrevia o `api_versions_v3.json` com outros bytes, já que essa resposta muda a cada cluster novo. Agora ela recebe `--out`, e a docstring diz para copiar só os arquivos novos.
4. Três funções auxiliares dos testes do codec se repetiam em quatro arquivos. Agora estão no `tests_common.rt`, com 25 linhas a menos no total. Um teste quebrado de propósito continuou falhando.
5. Catorze lemas que reagrupam o `++` estavam espalhados em cinco arquivos, alguns com o mesmo nome para formas diferentes. Agora estão no `lemmas/Regroup.antt`, um para cada forma, onde `regroupN` sempre quer dizer N peças e o que vem depois delas. São 12 linhas a mais, com um comentário em cada: o ganho é ter um lugar só, não ter menos linhas.

## A fase inteira

Do merge anterior a cada pull request até o último commit dele. O tempo inclui a espera pela aprovação de cada especificação pelo mantenedor, e a Fase 2 parou durante a noite depois do pull request 4.

| # | O quê | Início, UTC | Último commit | Tempo |
|---|---|---|---|---|
| 1 | Um comando para as provas | 23/12 23:21 | 23:38 | 17 min |
| 2 | Os bytes na rede | 23/12 23:49 | 24/12 00:42 | 53 min |
| 3 | CRC32C | 00:46 | 01:03 | 17 min |
| 4 | Cabeçalhos e ApiVersions v3 | 01:11 | 02:10 | 58 min |
| 5 | Metadata v4 e ListOffsets v1 | 12:48 | 13:45 | 58 min |
| 6 | Record batch v2 | 13:55 | 14:37 | 42 min |
| 7 | Fetch v4 | 14:50 | 15:14 | 24 min |
| 8 | O fim da fase | 15:22 | | |

No total, umas 4 h 30 min de trabalho, do pull request 1 ao 7.

| | `wire` | `crc32c` | `codec` | Fase 2 |
|---|---|---|---|---|
| Programa | 459 | 69 | 1.878 | 2.406 |
| Testes | 238 | 55 | 1.748 | 2.041 |
| Especificação | 120 | 48 | 1.349 | 1.517 |
| Prova | 159 | 197 | 2.453 | 2.809 |
| Quebras de propósito, todas recusadas | 17 | 11 | 67 | 95 |

**O que as provas não pegaram.** Dois pontos cegos, ambos achados pela revisão enquanto o decodificador do ApiVersions era escrito, e nenhum por uma prova. Só o segundo estava no decodificador real:

- **24 GiB de memória.** O decodificador real usava `Vec::new()` e não reservava nada. Então, uma contagem de 2^32 menos 2 APIs, e o decodificador mudado de propósito para `Vec::with_capacity(count)`, que pede uns 24 GiB. A prova passou, já que o contrato não diz nada sobre memória, e o teste também, já que o Linux reserva sem reclamar memória que ainda não é usada. Agora toda contagem acima dos bytes que restam é recusada, e isso está provado. Que nada é reservado antes dessa conferência é só a leitura do código.
- **A pilha.** Uma resposta válida com 60.000 APIs estourou a pilha, lida por recursão. O `THREAT_MODEL.md` do Rattle diz que um programa provado ainda pode ficar sem pilha. Toda contagem que vem da rede agora é lida por um laço com invariante, e a regra está no `CLAUDE.md`. Que a pilha fica do mesmo tamanho são testes com um milhão de itens, e a leitura do código.

As provas dizem o que as especificações dizem. O que os valores do Kafka querem dizer, como um offset −1 com erro, vem do Kafka, e a documentação de cada função diz isso.
