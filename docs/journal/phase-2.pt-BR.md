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

23/12/2026. Notas de laboratório: cada tentativa, em ordem, com o que ela mostrou. Uns 25 minutos do primeiro arquivo à última prova.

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
| 9 a 11 | Lemas em `lemmas/` | Uma linha `mod` fica no topo do arquivo, e os lemas não podem importar o arquivo que os lista. Então as definições foram para `specs/Wire.antt` |
| 12 a 14 | Idas e voltas de tamanho fixo, com e sem sinal | Cada uma é uma chamada de `grind`: com um número como tamanho, os bytes se calculam até o fim. A biblioteca do Rattle prova `of_big_endian (big_endian 8 n) ≡ n` do mesmo jeito |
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

- `proved = 0` e `proved = P` passavam na busca. Agora qualquer coisa que não seja `True` falha, também um valor entre aspas, que a busca transforma em espaços. Esse último escapou da primeira correção.
- Num arquivo `.rt`, um caractere como `b'"'` abria um texto falso e escondia o código até a próxima aspa. Cinco testes novos falharam antes da correção.
- Um alvo marcado como `manual` aparecia como provado, embora o `bazel build //...` o pule. Um alvo feito para isso passou na verificação, e agora falha. No caminho: as regras do Rattle também marcam os testes de cada crate como `manual`, então eles nunca eram construídos. O script agora os constrói pelo nome.
