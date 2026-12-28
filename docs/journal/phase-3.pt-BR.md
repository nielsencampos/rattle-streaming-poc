# Diário da Fase 3: o cliente Kafka

[English](phase-3.md) · **Português (Brasil)** · [Español (Latinoamérica)](phase-3.es-419.md)

O que foi tentado, o que travou, como se resolveu e quanto tempo levou. Um assistente de IA faz o trabalho, no mini PC do mantenedor, então os tempos são dessa máquina. Os experimentos desta página foram programas descartáveis, fora do projeto: o que importa deles está aqui.

## Antes do primeiro pull request: o reconhecimento

24/12/2026. Quatro perguntas, antes de qualquer código do cliente. Nada mudou no projeto.

**1. Uma única espera consegue ver o socket e o SIGTERM juntos?** Sim. Um programa se inscreve com `std::signal::Signals`, conecta sem bloquear (`EINPROGRESS`, depois `poll`, depois `SO_ERROR`) e espera até 5 segundos pelos dois em um só `poll`. Um servidor em Python fez o outro lado:

| O que aconteceu durante a espera | O que o programa viu | Tempo até sair |
|---|---|---|
| SIGTERM, 20 vezes | o sinal, sempre | no máximo 0,81 ms |
| Bytes | bytes | 0,32 ms |
| O servidor fechou | o fim da conexão | 0,46 ms |
| Os dois juntos | o sinal, que ele olha primeiro | 0,53 ms |
| Nada | nada | os 5 segundos |

Está provado que o programa nunca entra em pânico. Os tempos só foram medidos. O tactic padrão deixou dois objetivos, que cada entrada do `poll` começa sem resposta, fechados com `next_entry` e `no_entries`. A leitura do código do `Signals` mostrou uma regra: ele falha se o programa já tentou criar uma thread.

**2. Como uma biblioteca recebe uma função com contrato, e o que dá para provar de um loop que nunca termina?** Com um trait que tem um membro fantasma, um valor que só existe na prova. O loop tem um invariante, e a cada chamada a biblioteca tem de provar o que o método exige. O primeiro protótipo tinha um método que salva, uma fonte de records da qual nada se sabe e um loop sem fim. Foi provado com um lema curto. Cinco erros plantados, todos recusados.

**3. Quais erros passam sozinhos?** O código do Kafka 4.4.0 tem a resposta em dois lugares, que não concordam: a classe de cada erro, em `Errors.java`, e o que o consumidor faz, em `FetchCollector.handleInitializeErrors`. Pela classe, o erro 2, uma mensagem corrompida, pode ser pedido de novo, e o consumidor para nele. A [decisão 21](../adr/0021-how-long-to-wait-and-when-to-stop.pt-BR.md) tem a lista.

**4. E se o endereço anunciado não for 127.0.0.1?** Já não é: o nosso Compose anuncia `localhost`. [Decisão 22](../adr/0022-where-the-client-connects-and-starts.pt-BR.md).

### O que um Kafka real fez

O Kafka 4.4.0 do nosso Compose, em um projeto só dele, removido depois. Os limites do Fetch, com 15 records de 100 kB e 3 segundos de espera máxima:

| Pedido | Tempo | O que veio |
|---|---|---|
| `min_bytes` 1 MiB, `partition_max_bytes` 1 MiB | 14 ms | 1.048.576 bytes de records |
| `min_bytes` 1 MiB e 1 byte, `partition_max_bytes` 1 MiB | 3.007 ms | o mesmo |
| `min_bytes` 1 MiB, `partition_max_bytes` 2 MiB | 4 ms | 1.501.080 bytes |
| `min_bytes` 2 MiB, `max_bytes` 1 MiB, `partition_max_bytes` 4 MiB | 2 ms | 1.048.576 bytes |
| 200 kB, com 100 kB chegando em 0,5 s e 150 kB em 1 s | 1.006 ms | os dois |
| Um batch de 2,5 MB, com limites de 1.000 bytes | 4 ms | o batch inteiro |
| Um offset muito acima do fim | 4 ms | erro 1 |

A segunda linha é a armadilha de que o mantenedor desconfiava: os dados estavam lá, e o Kafka esperou o tempo todo. A quarta mostra que o Kafka baixa o `min_bytes` até o `max_bytes`, mas não até o limite da partição.

Depois o Kafka saiu do ar enquanto cinco loops perguntavam, cada um a cada 20 ms: o Metadata, o primeiro e o último offset, e o Fetch de um offset descartado e do fim.

| | `docker restart` | `docker kill`, depois `docker start` |
|---|---|---|
| Antes de fechar | erro 6 no Fetch e no ListOffsets, 5 no Metadata | nada |
| Até responder de novo | 3,2 s | 12,5 s |
| Nesse meio-tempo | conexões recusadas, e muitas aceitas e derrubadas | conexões recusadas; o filtro da saída escondeu as derrubadas |
| Um offset bom respondido com erro 1 | nunca | nunca |

**Uma rodada que não disse nada.** A primeira rodada com o `docker kill` observou por 12 segundos depois do início, e o Kafka ainda não tinha voltado. Ela rodou de novo com 28 segundos.

Cada caso rodou uma vez, então "nunca" é o que se viu, não uma regra. A porta aceita e derruba conexões porque o Docker a abre antes do Kafka. Então uma conexão não é sinal de que o Kafka voltou, e a espera só volta ao começo depois de uma resposta boa.

## Pull request 1: as decisões

24/12/2026. O mantenedor aprovou o reconhecimento e as seis decisões, com cinco mudanças, e pediu a resposta só com batches de controle no protótipo.

**O protótipo achou um buraco na própria especificação.** O primeiro contrato dizia que o que está salvo é exatamente onde os próximos records começam. Uma resposta só com batches de controle quebra isso, porque o offset avança e nada é salvo. Então "igual" virou "não depois". Foi provado na primeira rodada, e 5 de 6 erros plantados foram recusados. O sexto passou: depois de um `TryAgain`, o loop pulava para o próximo offset, e os records que faltavam sumiam em silêncio. "Não depois" aceita qualquer salto, não só por cima de batches de controle.

A correção tem duas partes:

- A fonte dos records diz quais offsets têm um record para a aplicação, e promete que cada resposta traz todos eles. Essa é a suposição sobre o Kafka, agora escrita.
- O invariante do loop diz que não há nenhum desses records entre o que está salvo e o offset atual. A função que escolhe os records tem de dar exatamente os da faixa, e não só alguns deles.

Este é o invariante do loop, com a definição que ele usa:

```antt
turns = λ now. (g.H-Handler.position now.handler.old ≡ now.saved) × (now.saved ≤ now.offset)
  × Covers g.S-Source.is_record now.saved now.offset [];

Covers is_record low high xs = (x : ℕ) → low ≤ x → x < high → is_record x ≡ true → Has x xs
```

Com dois lemas sobre a escolha dos records, tudo foi provado. O `bazel build` levou 4 min 10 s para o protótipo antes desta correção, quase tudo na biblioteca do Rattle, com o cache vazio, e 3,5 s para o corrigido.

**Quebrado de propósito**, um de cada vez, todos os 9 recusados pela checagem rápida, `.dev`: o salto depois de um `TryAgain`; `saved_to` antes do começo; `saved_to` depois do próximo offset; o SIGTERM na espera dando o próximo offset como salvo; um batch de controle contado como salvo; uma resposta com um record tratada como controle; records antigos entregues; o primeiro record perdido; e uma função que diz que salvou menos que a posição dela.

**Ao rodar:** a função pediu outra tentativa no offset 3, passou por um batch de controle em 5 e 6, e parou no 8. Imprimiu 0, 1, 2, 3, 4 e 7, uma vez cada. Com o sinal na espera, saiu no 3 sem nova tentativa. A fonte e o sinal foram inventados dentro do programa: aqui não houve rede nem SIGTERM de verdade.

**O que isso muda daqui em diante.** Um contrato que só diz "dentro da faixa" também aceita perder records. As regras do pull request 2 têm de dizer quais records saem, e não só onde eles podem estar.

**A revisão.** O `/ponytail-review` achou dois erros nas decisões, os dois corrigidos. A regra sobre o líder na decisão 22 pararia o cliente a cada restart do Kafka, porque nessa hora o Metadata dá o erro 5 e o líder -1: agora os códigos de erro vêm primeiro. E a decisão 17 não dizia o que acontece quando o SIGTERM chega durante a função e a resposta é `TryAgain`: o cliente sai.

**Uma regra que estava errada.** O mantenedor aprovou o pull request e pediu mais uma regra na decisão 21: uma resposta que chega inteira, mas errada, para o cliente. Um dos casos era uma partição que foi pedida e falta. Antes de escrever, cada caso foi procurado no código do Kafka 4.4.0, em busca de um motivo para tentar de novo. Para os outros, nenhum foi encontrado. Mas o consumidor não falha quando falta uma partição: o `FetchSessionHandler` tem um caminho para uma resposta sem nenhum tópico, com o comentário de que isso não é um erro. No broker, o `KafkaApis` manda exatamente isso, de propósito, a um cliente que passou de uma cota.

Então a primeira regra pararia um cliente saudável no dia em que alguém configurasse uma cota. O nosso Compose não tem nenhuma, então nenhum teste com ele mostraria isso. A regra agora tem essa única exceção. Tudo isso vem da leitura do código: o pull request 6 testa com uma cota de verdade, e tem de mostrar a espera, que nenhum record se perde nem se repete, e que o cliente avança mesmo com a cota sempre estourando.

## Pull request 2: as regras, sem IO

24/12/2026. O módulo `client` começa, só com as suas regras: quais records de uma resposta chegam à aplicação, o que diz uma resposta do Fetch, os códigos de erro, as esperas e as configurações. A [decisão 23](../adr/0023-what-the-client-checks-and-hands-over.pt-BR.md) tem o que é novo.

**A especificação veio primeiro.** O mantenedor a aprovou antes de existir qualquer função. Ela tinha as definições e pequenos exemplos, que o verificador calcula. Um deles parte dos bytes de um Kafka real, pedindo do offset 2, e dá os records 2 a 7. As horas deles foram lidas à mão nos bytes. Com uma delas errada em 1 ms, o build recusou.

**O que a aprovação mudou.** Os offsets que não cabem em 64 bits ganharam erros próprios, para um record e para o próximo offset. Os erros agora dizem offsets, e não diferenças. E dois casos ganharam um exemplo: um record repetido antes do offset pedido, e um defeito no meio de um batch de controle.

**Um motivo concreto para parar em um record repetido.** A sessão do mantenedor achou que o broker não confere o `offset_delta` de um batch sem compressão. Isso foi conferido outra vez no `LogValidator`: o loop conta os records e nunca lê as diferenças deles. Nenhum Kafka real mostrou isso ainda: o pull request 6 tenta.

**As provas foram curtas.** Os invariantes dos dois loops dizem que o defeito do que falta é o defeito de tudo, e que o que já foi entregue mais o que falta é tudo. Com isso, o tactic padrão fez quase tudo: 5 respostas à mão. A que trata de uma volta do loop sobre os records tem 52 linhas, e as outras têm de 6 a 18. Os códigos de erro, as esperas e as configurações não precisaram de nenhuma. Usar `record` como nome de variável custou duas tentativas, porque é uma palavra da linguagem.

Três fatos sobre a própria regra estão provados à parte, sem código: os records saem em ordem e dentro da faixa, nenhum dos pedidos falta, e o próximo offset avança se veio algum batch.

**Quebrado de propósito**, 35 erros, cada um sozinho em uma cópia do módulo, julgados pelo `bazel build`, todos recusados. Os primeiros 33 levaram 1 min 13 s com 8 processos, e uma cópia sem quebra passou. Mas 7 das recusas diziam pouco: o erro tinha mudado o nome de um fato que a prova cita, e um nome que falta é recusado seja qual for o código. Esses foram plantados de novo, mantendo a forma do código ou adaptando a prova ao nome novo, e recusados pelo motivo certo. Os 35 são:

- **Records:** um repetido aceito, ou pulado em silêncio como o Kafka faz; um fora do seu batch aceito; o primeiro perdido; o último perdido; só o primeiro entregue; os de antes do offset entregues; cabeçalhos perdidos; chave e valor trocados.
- **Hora:** a primeira do batch no lugar da maior; a diferença ignorada; os dois tipos trocados; uma negativa tratada como nenhuma; -1 entregue; uma soma que dá a volta; uma que não cabe trocada pelo maior número.
- **Os batches:** um de controle entregue, ou que não move o offset; o próximo offset tirado do último record, ou um a menos; batches fora de ordem aceitos; um que termina antes do seu começo aceito; nenhum avanço aceito; só um batch cortado aceito.
- **Resposta:** uma partição que falta tratada como cota, e o contrário; o `correlation_id`, o tópico ou a partição sem conferir; dois tópicos ou duas partições aceitos; o código de erro -1 ignorado.
- **Regras pequenas:** uma mensagem corrompida pedida de novo; uma espera de cota sem limite; um limite de resposta sem folga.

**Testes:** 7, que rodam. Um tem um milhão de records em um batch e outro cem mil batches, porque a prova não vê a pilha.

**A revisão.** O pull request foi aberto sem o `/ponytail-review`, que as regras pedem antes. A sessão do mantenedor o revisou, não achou erro nas regras, e pediu essa revisão. Ela não achou nada errado no código nem nas regras, e achou quatro erros no texto, todos corrigidos:

- Este diário dizia que as 5 respostas à mão tinham poucas linhas cada uma. Uma tem 52.
- Ele também dizia que a aprovação acrescentou o exemplo de uma resposta em que não veio nada. Esse já existia.
- 30 definições e provas não tinham um comentário próprio, que as regras do projeto pedem.
- 21 nomes importados não eram usados.

Nenhuma função, contrato ou regra mudou. A sessão do mantenedor também achou um comentário quebrado no meio de uma frase, agora corrigido.

## Pull request 3: uma mensagem inteira, na ida e na volta

24/12/2026. O cliente manda um pedido e recebe a resposta, ou diz por que não. A [decisão 24](../adr/0024-how-the-bytes-of-a-message-move.pt-BR.md) tem as regras: as voltas, o limite de tempo, o que quer dizer cada resposta do `poll`, e quais erros do Linux são uma conexão perdida.

**A especificação veio primeiro**, e a aprovação mudou quatro pontos dela: a espera arredondada para cima, as respostas que o `poll` dá sem ninguém pedir, uma espera longa demais para o `poll`, e a lista dos erros. Uma quinta mudança, um tipo para a conexão que se fecha sozinha quando há erro, vai para o pull request 4, com o `connect`.

**As provas levaram 15 minutos**, do commit da especificação até o primeiro build que passou. O contrato segue as chamadas: cada uma só pode vir onde a especificação diz. O invariante do envio tem uma linha que importa: o que já saiu, seguido do que falta, é a mensagem. O tactic padrão fez as funções puras, e 33 objetivos sobre as chamadas precisaram de uma resposta à mão. Três fatos sobre as regras estão provados sem código:

- A qualquer momento, também depois de um erro, o que o Linux levou é o começo da mensagem: nada repetido, nada pulado.
- Uma espera tem pelo menos 1 ms, fica abaixo de 2 ^ 31 e nunca passa do limite.
- Depois de uma resposta do `poll` que traz algo, o próximo passo nunca é outra espera.

**Cada pergunta, e o que a responde.** Os testes são os 34 casos de `scripts/check_client.py`, um servidor falso na mesma máquina:

| Pergunta | Provado | Só testado | Suposição sobre o Linux |
|---|---|---|---|
| Envios e leituras parciais | cada byte uma vez, em ordem, e tantos quantos foram pedidos | respostas de um byte por vez, em pedaços ímpares e de 5 MiB; um pedido de 20 MiB lido devagar | que ele levou ou escreveu os bytes que diz |
| SIGPIPE | todo envio tem `MSG_NOSIGNAL`, e o erro 32 é uma conexão perdida | o `strace` não vê nenhum SIGPIPE | que essa opção impede o sinal |
| Um só limite de tempo | calculado uma vez, nunca renovado, e nenhuma espera começa depois dele | um byte a cada 20 ms, um servidor que nunca lê e um que nunca responde: todos acabam em 1 s | que o `poll` acorda na hora |
| O relógio | é sempre o `CLOCK_MONOTONIC` | nada: a hora desta máquina não foi mudada | que ele nunca volta |
| O tamanho | só de 4 até o limite segue em frente, e nada é pedido depois de um recusado | -1, 0, 3, 4, o limite, um a mais, o menor int32; conexão fechada depois de 0, 2 e 4 bytes e no meio | nada |
| SIGTERM | com um sinal na resposta do `poll`, nenhum outro byte se move | sai em menos de 5 ms, em um envio, em uma leitura e com bytes chegando sem parar; o sinal continua lá depois | que o `poll` mostra o sinal |

Outras duas coisas são só testadas. A memória cresce com o que chega, e não com o tamanho que o servidor anuncia: com 2 GiB anunciados e 512 MiB permitidos, o programa vive. E o programa termina: uma prova disso precisa de um relógio que anda.

**Voltas à toa.** A sessão do mantenedor tinha visto 1.033 voltas no último milissegundo de uma espera arredondada para baixo. Com o arredondamento para cima, um servidor em silêncio custa três chamadas a `poll`, `sendto` e `recvfrom` no total, com limites de 1 ms a 1 s. As chamadas ao relógio não entram no kernel, então o `strace` não as conta.

**Quebrado de propósito**, 36 erros, cada um sozinho em uma cópia do módulo, julgados pelo `bazel build`, todos recusados. Uma cópia sem quebra passou. Cinco das recusas vinham só de um nome que tinha mudado, então esses erros foram plantados de novo mantendo a forma do código, e recusados pelo motivo certo. Os 36 são:

- **Chamadas:** sem `MSG_NOSIGNAL`; sem `MSG_DONTWAIT`, no envio ou na leitura; o relógio que se pode acertar; uma chamada a mais ao relógio.
- **Tempo:** a espera arredondada para baixo; uma espera acima de 2 ^ 31; o próprio limite não tratado como o fim; o limite renovado depois do tamanho; um limite mais tarde para o tamanho; uma leitura sem limite; segundos que dão a volta.
- **`poll`:** bytes que escondem um sinal; um sinal ignorado; `POLLNVAL` ignorado; uma resposta vazia que segue em frente; `POLLERR` sozinho esperando de novo; todo movimento tratado como certo.
- **Erros:** `EAGAIN` que sempre espera de novo, ou nunca; `EINTR` que encerra; `EBADF` como conexão perdida; `EPIPE` como defeito.
- **Bytes:** os mesmos enviados de novo; um envio parcial, ou uma leitura parcial, tratado como inteiro; mais bytes pedidos do que faltam; o último byte de cada parte perdido; o fim da conexão tratado como o fim da resposta; um byte a menos que o anunciado.
- **Tamanho:** de 0 a 3 aceito; um negativo lido como um número grande; o próprio limite recusado; um byte acima dele aceito; o limite ignorado; os quatro bytes lidos ao contrário.

**Quebrando também os testes.** Quatro erros foram plantados na especificação e no código ao mesmo tempo, ou onde a prova não diz nada, para que só o teste pudesse vê-los. Isso mostrou que dois dos testes não valiam nada:

- **SIGPIPE.** Sem o `MSG_NOSIGNAL`, todos os casos ainda passavam. Os primeiros davam o erro 104, que vem sem sinal. Com um caso para o erro 32, passaram outra vez: todo programa em Rattle começa ignorando o SIGPIPE, como em Rust. Então essa opção é uma segunda tranca. Agora o teste falha se o `strace` vir o sinal.
- **O arredondamento.** Com a espera arredondada para baixo, um silêncio de 1 s passava, porque o Linux termina tarde uma espera longa, e isso esconde o último milissegundo. Agora o teste tem limites de 1 a 5 ms, e falha com qualquer espera de 0. Em 6 rodadas, pegou o erro em todas.

Os outros dois, memória reservada pelo tamanho anunciado e um envio que bloqueia, foram pegos na hora.

**A revisão.** O `/ponytail-review` rodou antes do pull request, e achou quatro coisas, todas corrigidas:

- O contrato do `ask` só falava do fim dele. Um corpo que mandava o pedido para sempre, sem nunca voltar, era aceito. Agora o contrato também vale a cada chamada, o que o loop sem fim do pull request 5 também vai precisar. O mesmo corpo é recusado. A especificação só ficou mais forte.
- Este diário dizia que nada se move depois do limite de tempo. O limite é conferido antes de cada espera, então uma última chamada pode vir logo depois dele.
- 39 provas não tinham um comentário próprio, o mesmo erro do pull request 2.
- Uma opção do teste e alguns nomes importados não eram usados.

**O que travou.** A primeira versão do teste ficou parada: um servidor que nunca lê não vê o cliente sair. Ela foi interrompida depois de 3 min 33 s. Agora os 34 casos levam menos de 3 segundos, quatro por vez. E a primeira medida de memória media o Python, e não o cliente, porque um processo começa com o pico daquele que o criou.

Na última rodada das verificações, um caso falhou: um servidor que nunca lê acabou depois de 1,1 s. Com a máquina ocupada, falhou 10 vezes em 10, e com ela livre, nenhuma em 8. O cliente estava certo: da primeira chamada até o fim, levou 1,0 s em todas. O teste contava também o tempo que o programa leva para montar um pedido de 20 MiB, antes de o limite começar. Agora conta a partir da primeira chamada.

O CI recusou o primeiro envio: o `check_client.py` não tinha teste próprio, e a cobertura caiu para 84%. Os testes em Python não tinham rodado nesta máquina antes do envio. Agora um cliente pequeno em Python toma o lugar do provado. O certo passa nos 34 casos, e nove errados são recusados, cada um pelo seu motivo.

## Pull request 4: conectar, e as primeiras perguntas

24/12/2026. O cliente conecta, confere se o broker pode servir a partição, e pergunta onde o log começa e termina. A [decisão 25](../adr/0025-how-a-connection-opens-and-closes.pt-BR.md) tem as regras.

**A especificação veio primeiro**, e a aprovação mudou cinco pontos dela: o `RST` depois de um socket conectado a ele mesmo, a lista vazia de um broker antigo com o erro 35, a porta 0, as três respostas de um `connect` que não espera, e erros que dizem em que passo foi. O último veio de uma pergunta do mantenedor: recusada, sem resposta, e "abre e cai" têm causas diferentes.

**As provas, as leis e o programa de teste levaram 22 minutos**, do commit da especificação até o seguinte. Dos objetivos, 41 precisaram de uma resposta à mão. Cinco fatos sobre as regras estão provados sem código, e todos contam chamadas a `close`: uma conexão que abre não tem nenhuma, e todo caminho que falha tem exatamente uma, ou nenhuma se o Linux não deu um socket. O `locate`, que sempre encerra a conexão, também tem uma.

**Cada pergunta, e o que a responde.** Os testes são os 51 casos de `scripts/check_connect.py`, um broker falso na mesma máquina. O `strace` dá as respostas do Linux que nenhum servidor consegue provocar, e o `gdb` muda a resposta de um `connect` de verdade:

| Pergunta | Provado | Só testado | Suposição |
|---|---|---|---|
| O `connect` nunca trava | o socket tem `SOCK_NONBLOCK`, `connect` é chamado uma vez, e nenhuma espera começa depois dos 10 segundos | pronto na hora, em andamento, `EINTR`, e um servidor que nunca aceita: sai em 10 s | que o `poll` acorda na hora |
| Que passo falhou | cada erro tem o seu passo e a sua API | recusada, sem resposta, aberta e derrubada, e fechada ou cortada em cada um dos três pedidos | que o `SO_ERROR` é como terminou |
| Um `close` em cada erro | exatamente um, como última chamada; um programa que esquece a conexão não compila | 14.000 conexões, 5.000 delas recusadas, com lugar para 32 descritores: nenhum ficou aberto | que o `close` o libera também com erro |
| Conectado a ele mesmo | o próprio endereço é comparado, e o `SO_LINGER` vem antes do `close` | provocado de verdade, e um servidor pegou a porta na hora | que o `SO_LINGER` com 0 libera a porta |
| O número da resposta | comparado em todo pedido, a partir de 1, um a mais por vez | um número errado em cada um dos três | nada |
| Versões | as quatro são conferidas, e o erro diz a API e as versões | nova demais, ausente, erro 35 com versões e sem nenhuma | o que um Kafka antigo manda |
| Metadata | os códigos de erro vêm antes da regra do líder | códigos 3 e 5 com dois brokers e sem líder; dois brokers, nenhum, outro líder | que o único broker da lista é o nosso |
| ListOffsets | que offset é pedido, e que a segunda pergunta só vem depois de uma primeira boa | o começo, o fim, um negativo, um erro em cada | que o offset é o do log |

Como antes, que o cliente termina é só testado: uma prova precisa de um relógio que anda.

**Com um Kafka 4.4.0 de verdade**, em um contêiner feito para isso e removido: um tópico que não existe dá o código 3, um log com 4 records apagados começa em 4, um offset abaixo dele dá "4 to 10: 1 gone", e 2.000 conexões seguidas não deixaram nenhum descritor aberto. A resposta a uma versão desconhecida do ApiVersions agora está em `testdata/`: erro 35, com as versões de 0 a 5.

**O caso estranho, conectado a ele mesmo.** Dá para provocar: um cliente que tenta uma porta da faixa do Linux, sem ninguém lá, consegue isso depois de centenas ou milhares de tentativas. Só aconteceu em portas pares, porque o `connect` usa essas primeiro.

**Quebrado de propósito**, 51 erros, cada um sozinho em uma cópia, julgados pelo `bazel build`, todos recusados, e uma cópia sem quebra passou. Onde a recusa vinha só de um nome que tinha mudado, o erro foi plantado de novo com outra forma. Um deles continua assim: uma espera que ignora que o socket está pronto. Os 51 são:

- **Conectar:** um `connect` que espera; sem `SOCK_CLOEXEC`; `EINTR` que encerra, ou que chama `connect` de novo; um sucesso imediato tratado como erro; uma recusa que segue para a espera; sem limite de tempo; esperar por bytes e não pela conexão; um erro sozinho esperando de novo; tentar para sempre.
- **Depois da espera:** `SO_ERROR` não pedido, pedido duas vezes ou ignorado; o nome não pedido, nunca igual, igual para qualquer endereço, ou comparado com outra porta.
- **Fechar:** nenhum `close` depois de um `connect` que falhou, de um pedido que falhou ou de uma resposta recusada; dois deles; um depois de uma resposta boa; fechar para sempre; um `close` que não faz nada; sem `SO_LINGER`, ou com ele desligado.
- **Erros:** um pedido contado como `connect`, e o contrário; outra API; o número da resposta não conferido; o mesmo número em todos os pedidos.
- **Perguntas:** ApiVersions não perguntado; Fetch não conferido; uma versão acima da maior aceita; uma faixa que ninguém disse; dois brokers aceitos; outro líder; o líder antes do código; um código abaixo de 0 aceito; outra partição; o offset -1; o começo perguntado duas vezes; 100 segundos em cada passo; a porta 0.
- **O segundo decoder:** a menor e a maior trocadas; um byte sobrando no fim; uma API deixada de fora; uma lista vazia como erro.

**Quebrando também os testes.** Três erros foram plantados na especificação e no código ao mesmo tempo, para que só o teste pudesse vê-los: sem `RST`, `EINTR` que encerra o `connect`, e 5 segundos no lugar de 10. Ele pegou os três.

**A revisão.** O `/ponytail-review` rodou antes do pull request, e não achou nenhuma regra errada. Achou 19 definições sem comentário próprio e umas 30 importações sem uso, os mesmos erros de antes, agora corrigidos. Achou também que um erro da lista, tentar para sempre, tinha sido recusado por um engano na hora de plantá-lo. Ele foi plantado de novo, e recusado pelo motivo certo.

**O que travou.**

- O caso do socket conectado a ele mesmo falhou uma vez: o servidor não conseguiu pegar a porta. O cliente estava certo. Um cliente de outro caso tinha essa porta por acaso, e a deixou ocupada por um minuto, como é normal. Agora o caso roda primeiro, em uma porta livre.
- O teste dizia que o cliente fechava duas vezes. Ele estava contando o socket que o programa de teste abre no fim, para ver se o descritor é o mesmo.
- Uma captura nova em `testdata/` quebrou um teste da ferramenta de captura, que sabia quantas eram. A suíte inteira, rodada antes de publicar, mostrou isso.

## Pull request 5: o loop

24/12/2026. O cliente lê, entrega os records, espera, tenta de novo e termina. A [decisão 26](../adr/0026-the-loop-tries-again-tells-and-ends.pt-BR.md) tem as regras.

**A especificação veio primeiro**, e a aprovação somou quatro coisas: um teste do maior risco, de ponta a ponta; uma espera interrompida que continua; o SIGTERM na espera de um `TryAgain`; e uma cota que diz que é uma cota.

**A prova levou 12 minutos**, do commit da especificação ao seguinte, e ainda não servia para nada. O contrato do loop dizia quais chamadas de sistema ele faz. Em Rattle, isso proíbe qualquer função que faça outras, como uma que grava em um arquivo, e nenhum programa de teste podia ser escrito. Mais dez minutos deram a cada função que chama o Linux um segundo contrato, sem lista de chamadas. O loop usa esse. Ele diz menos do que parecia, como conta o fim desta seção.

**O que responde cada pergunta.** Os testes são os 40 casos de `scripts/check_run.py`, um broker falso na mesma máquina:

| Pergunta | Provado | Só testado | Suposto |
|---|---|---|---|
| Nenhum record é pulado | cada entrega é exatamente o que uma resposta bem formada, a um pedido a partir daquele offset, daria, e o offset salvo só anda com uma resposta da função | que a resposta é a que o Kafka mandou; nada perdido, repetido ou fora de ordem, com o programa morto | que o Kafka manda tudo o que tem, e que a função salvou o que diz |
| Quanto duram as esperas | a regra, para cada falha | de 100 ms a 5 s em sequência; de volta a 100 ms só depois de um Fetch bom; uma cota de 1,5 s, e uma de 90 s que espera 30 | que o `poll` acorda na hora |
| Os 60 segundos de "não existe" | a regra, para uma hora que o relógio poderia dar | que a hora é a que o relógio deu; parou em uns 61 s, e não parou quando uma conexão perdida ou um Fetch bom veio no meio | que o relógio anda |
| O SIGTERM é visto | uma espera termina com o sinal, se o `poll` o mostra | nove momentos, do `connect` à espera de um `TryAgain` | que o `poll` o mostra |
| O programa fica sabendo | que a espera de cada evento segue a regra, para algum ritmo | que é essa a espera que vem depois; um `close` e um evento para cada conexão | nada |
| Por que terminou | só para a configuração recusada | o motivo, em cada caso | nada |

**O maior risco: um offset à frente dos dados.** O programa de teste grava os records e o offset em um arquivo novo, e depois o renomeia por cima do antigo, então o arquivo tem os dois ou nenhum. Um broker derruba duas de cada três conexões, com batches de controle no log e um `TryAgain` no meio dos records. O programa é morto com `kill -9` e recomeça do offset que está no arquivo:

- **Ao acaso:** 977 mortes em uma execução, em 135 logs inteiros e 1.192 conexões, com a máquina ocupada.
- **Antes de cada chamada de sistema:** 52 delas, uma por vez, do primeiro `socket` ao último `rename`.

Nada foi perdido, repetido ou saiu de ordem. Quem morre é o programa, e não o computador: o que uma queda de energia deixa no arquivo não foi testado.

**O teste estava errado, e um erro plantado mostrou isso.** A primeira versão dizia que matava o programa antes de cada uma de 21 chamadas. Um programa que gravava o offset antes dos records passou. O `strace` conta as chamadas de cada nome em separado, então pedir a 5ª de qualquer nome matava no primeiro nome que chegasse a 5, e nunca no `rename`. Agora cada morte tem um nome e um número, e o mesmo erro aparece em 18 delas.

**Quebrado de propósito**, 42 erros, cada um sozinho em uma cópia, julgados pelo `bazel build`, todos recusados no fim. Onde a recusa vinha só de um nome, o erro foi plantado de novo com outra forma. Um deles passou no começo: um erro do relógio tomado como 0. A regra dos 60 segundos aceitava qualquer hora. Agora ela aceita uma que o relógio poderia dar, e o erro é recusado, mas só porque a prova escrita não fecha mais. O contrato não o proíbe: outra prova poderia inventar a resposta do relógio. Os erros são:

- **Offsets:** o salvo ou o pedido anda sem resposta; é o de todos os records depois de um `Stop` ou de um `TryAgain`; fica para trás depois de um `Saved`; se perde depois de um `Stop`; o próximo pedido sai do antigo, ou de outro número; o fim do log no lugar do começo; o começo esquecido.
- **Records:** o que sobrou de um `TryAgain` pulado, ou tudo entregue de novo; o primeiro perdido; um a mais pulado; uma lista vazia; um começo errado.
- **Configuração:** partição -1 e offset -1 aceitos.
- **Esperas:** 50 segundos no lugar de 5; uma que nunca cresce; nenhuma; uma cota com a espera usual, ou com metade do tempo, ou que para o cliente; 6 segundos ou dois minutos no lugar dos 60; uma contagem que segue depois de outra falha; meio segundo, ou até 60, para a função.
- **Fins:** um sinal ignorado em uma espera ou tentado de novo; um erro da espera ignorado; um erro do relógio tomado como 0, ou outra hora no lugar da que ele deu; um defeito tentado de novo; o socket conectado à própria porta como fim; o erro 1 como outro código qualquer; um Fetch sem mais tempo do que o Kafka pode levar.
- **A própria especificação, mais fraca de cinco jeitos:** records permitidos entre o que está salvo e o próximo pedido; um passo por cima de uma resposta que começa depois; um offset que outra resposta deu; uma entrega com records faltando, ou de uma resposta que começa depois dela. Um desses tinha sido recusado só por um nome quando a especificação foi mostrada.

**Quebrando também os testes.** O que a prova não diz foi quebrado em sete programas que ela aceita, e o teste pegou todos: a espera de volta a 100 ms depois da conexão, do ApiVersions, do Metadata, do ListOffsets e de uma cota; o fim contado duas vezes; e o offset gravado antes dos records.

**A revisão.** O `/ponytail-review` rodou antes do pull request. Ele achou que o texto de `run` prometia o motivo do fim como se fosse provado. O contrato só tem isso para a configuração recusada, e agora o texto diz isso. A arrumação de sempre veio antes: comentários que faltavam e nomes importados sem uso.

**A revisão tentou enganar a prova, e conseguiu.** As provas passaram, os testes passaram, 42 erros plantados foram recusados, e o pull request estava aberto. Então a revisão do mantenedor não quebrou o código. Ela pegou o contrato e procurou uma mentira que ele aceitasse. Achou uma resposta que nunca existiu.

- **Como.** O contrato sem a lista diz que pode haver chamadas ao Linux que dão aquele resultado. Ele não diz que elas foram feitas. Então a revisão as inventou: um relógio, uma espera, um `sendto`, e um `recvfrom` com os bytes de uma resposta escrita em Python, com um batch de controle no offset 7. A prova aceitou, e o offset 7 foi pulado sem nada do Kafka.
- **O que isso quebrou.** Duas leis diziam que nenhum record é pulado se o Kafka for honesto. "Honesto" falava de toda resposta que o contrato permite, também das inventadas, então era falso para qualquer log com um record naquele offset. Uma lei que parte de algo falso não prova nada. O build passava mesmo assim.
- **O que mudou.** Honesto agora fala de cada resposta que foi usada, uma por uma, e as duas leis foram provadas de novo. Os textos prometiam que os records vieram do Kafka e que a hora veio do relógio. Agora eles dizem o que está provado, e deixam o resto para os testes e para a leitura do código. O código não mudou.
- **O que fica.** `a_clock_that_nobody_read`, em `lemmas/LineLaws.antt`, prova que um relógio que ninguém leu pode dar 0. Está lá para mostrar o limite desse contrato.

Um erro plantado pergunta se esta prova ainda serve para outro programa. Ele não pergunta se o contrato aceita uma mentira. Para isso, alguém tem que tentar provar a mentira.

**O que travou.**

- O `strace` não conseguia fazer o relógio falhar: o programa o lê de uma memória que o Linux compartilha, o `vDSO`, sem chamada de sistema. O `gdb` esconde essa memória no começo, e então o relógio é uma chamada como as outras.
- Um cliente que esquece a conexão não pôde ser plantado: ele não compila.
- Com a máquina muito ocupada, um caso com uma porta em que ninguém escuta falhou: outro programa pegou a porta entre dois passos do teste. Agora é um passo só.
- Depois de um log que termina em um batch de controle, o teste esperava para sempre: a função nunca recebe esse batch, então o offset do arquivo fica antes dele, como diz a decisão 17.

## Pull request 6: um Kafka real

24/12/2026. Nenhuma prova diz que as respostas vieram do Kafka: o contrato do loop não promete isso. É neste pull request que isso é visto. O `scripts/check_kafka.py` sobe cinco brokers do Kafka 4.4.0 só dele, roda o programa de teste contra eles, e compara o que ele salvou com o que outro leu: o `librdkafka`, o cliente em C por trás do pacote Python. Offset, hora, chave, valor e cabeçalhos têm que ser iguais, e cada valor tem um número sorteado naquela execução. A biblioteca do cliente não mudou, só dois dos seus textos.

**Um reconhecimento veio antes da especificação**, com um Kafka descartável. Ele mudou a especificação em três pontos: um batch maior que a janela da cota nunca vem; um broker real aceita um batch com a diferença 0 em todos os records; e os records de uma transação abortada são entregues, o que nenhuma decisão dizia. O mantenedor aprovou a especificação com cinco acréscimos. A [decisão 27](../adr/0027-records-of-aborted-transactions-come-too.pt-BR.md) é nova, e as decisões [21](../adr/0021-how-long-to-wait-and-when-to-stop.pt-BR.md) e [23](../adr/0023-what-the-client-checks-and-hands-over.pt-BR.md) agora dizem o que foi testado onde diziam o que foi lido no código. O Kafka real não contrariou nenhuma decisão.

**O que foi visto**, em 14 casos e uns 80 segundos:

| Caso | Resultado |
|---|---|
| Um tópico inteiro de 3.000 records, e um de 600 com a hora do log | Iguais, com um batch acima de `partition_max_bytes` em cada um. 5 de 7 respostas, e 1 de 3, acabaram no meio de um batch |
| O Kafka parado ou morto, com o cliente lendo ou esperando | Iguais depois de oito quedas, com um producer que nunca parou |
| O cliente morto ao acaso enquanto o log cresce | 689 mortes, em 461 offsets, sobre 20.613 records: nada perdido, repetido ou fora de ordem |
| Uma cota de 10 kB por segundo | 300 kB em batches pequenos chegaram em 47 segundos. Um batch de 200 kB não veio em 60, e veio depois que a cota aumentou |
| Uma mensagem de versão 2 | Os bytes vêm como são, a função para nela, e uma nova execução para no mesmo offset |
| Todo `offset_delta` em 0 | O cliente para, e segue do próximo offset à mão |
| Um offset apagado, um que a retenção levou, e um depois do fim | Erro 1, com os números certos. O próprio fim não é erro |
| Um tópico que não existe | É lido se nascer depois de 20 segundos. Se não, o cliente para depois de 61, e não cria nenhum tópico, em um broker que cria um para quem pedir |
| Transações, e um tópico compactado | Records abortados e abertos vêm, batches de controle não. Buracos e um batch vazio não mudam nada |
| SIGTERM com o Fetch no broker, 20 vezes | O programa termina em no máximo 4 ms, com o offset certo |
| `gzip`, `snappy`, `lz4` e `zstd` | O cliente para e diz que o batch é comprimido. Com `compression.type=uncompressed` no tópico, o broker descomprime, e tudo chega |

**De quem é o erro?** Depois de uma queda, o cliente vê o erro 104, uma conexão que é derrubada. O mantenedor achou que ele vinha do proxy do Docker, que aceita a conexão antes de o Kafka estar de pé. Então cada queda rodou duas vezes, uma pelo proxy e uma na rede do host:

| | Pelo proxy | No host |
|---|---|---|
| Primeiro erro, depois de uma parada limpa | Código 6 no Fetch, ou conexão fechada, do Kafka | o mesmo |
| Primeiro erro, depois do `kill -9` | Conexão fechada, porque o Kafka morreu | o mesmo |
| Enquanto o Kafka está fora e voltando | 111 com o broker parado, depois 104 ou fechada, do proxy | só 111 |

A hipótese estava certa. Um cliente na mesma máquina que o Kafka, sem o Docker entre os dois, não veria o 104 enquanto o Kafka volta. No momento da morte, uma conexão ainda pode ser derrubada pelo próprio Kafka. Todos esses erros são tentados de novo, como diz a decisão 21.

**Em um batch comprimido, qual é o offset certo?** Se os records bons antes dele já estavam salvos, o cliente para exatamente no batch. Se veio tudo em uma resposta só, nada dela é entregue, e o erro tem o offset do pedido, não o do batch ruim. É a regra da decisão 23, "um defeito, nenhum record", e nada se perde. Quem procura o batch tem que olhar daquele offset em diante.

**Os records de uma resposta vêm juntos.** Com as mensagens de versões 1, 2 e 1 em três batches, a função ainda recebeu as três em uma chamada, porque vieram em uma resposta. Ela para na segunda, não salva nada da terceira, e não é chamada de novo.

**O teste estava errado, mais uma vez.** A primeira versão dizia que o Kafka caía com o cliente lendo, e passava. Ele não estava lendo: os 300 records tinham saído em um batch só, então o cliente já tinha todos. Quem entregou foi o tempo, 173 segundos no lugar de 60, à espera de chamadas que nunca vinham. Agora os records vão em batches de 5, e o próprio caso confere que o cliente estava no meio deles.

**Quebrado de propósito.** Quatro erros no programa de teste, que a prova aceita, e todos foram pegos: um record perdido, um repetido, um byte trocado na chave de um cabeçalho, e o offset gravado antes dos dados. O formato do arquivo mudou, então o `check_run.py` rodou de novo: 40 de 40 casos, e os sete programas quebrados do pull request 5 continuam sendo pegos. A CI não consegue compilar o cliente. Ela roda os mesmos 14 casos, com brokers reais e um cliente pequeno em Python, e 11 cópias erradas desse cliente, que têm que ser recusadas uma a uma.

**A revisão.** O `/ponytail-review` achou que o caso das mortes podia passar sem mostrar nada: com um cliente que levava 1,4 segundo para abrir, quase metade das mortes vinha antes de ele salvar algo. Agora o teste conta os offsets em que o cliente morreu, e não as mortes. A revisão também achou que o script deixava os seus brokers rodando quando recebia um SIGTERM.

**Uma mudança na especificação.** Ela dizia que o `strace` confirmaria que o Fetch tinha saído e que nada tinha voltado. Quem faz isso é um intermediário: um programa pequeno entre o cliente e o Kafka, que não muda nada e guarda os bytes de cada lado. Ele não atrasa o cliente, mostra os batches cortados, e funciona na CI.

**O que travou.** A primeira execução na CI falhou no caso das quedas, pelo proxy, depois de uma parada limpa. O cliente tinha salvado exatamente o que estava no log. Quem não mandou todos os records em 60 segundos foi o producer do teste. Isso não aconteceu de novo em 24 quedas no mini PC, 14 delas com pouca CPU, então a causa ainda não era conhecida: ela está na próxima seção. O `librdkafka` espera 60 segundos por um pedido perdido, o mesmo tempo que o teste, então agora ele espera 10. Se falhar de novo, o teste diz quantos records sobraram, e os erros.

**O que isto não mostra.** É um teste, não uma prova. Não foi testado: uma queda de energia, no cliente ou no broker, que pode perder records que o cliente já leu e dar os offsets deles a outros; outras versões do Kafka; mais de um broker; uma rede de verdade; um disco cheio; e dias de execução.

## Depois do pull request 6: o producer que ficou mudo

2026-12-24. **O teste do nosso cliente achou um defeito no nosso producer.** A CI da `main` falhou logo depois do merge do pull request 6, no mesmo caso da primeira vez: o Kafka parado de forma limpa, 302 records no log, e 324 que o producer do teste nunca mandou.

**A hipótese estava errada.** No pull request 6, culpamos um pedido perdido no proxy do Docker, pelo qual o `librdkafka` espera 60 segundos. Desta vez não havia proxy, porque o caso estava na rede do host, e a espera já era de 10 segundos. A lista de erros estava vazia.

**A causa.** Um Kafka que está parando pode responder Metadata sem nenhum broker, e sem ninguém que lidere o tópico. O `librdkafka` 2.16.0 toma isso como uma resposta boa e remove o único broker que conhece. Depois, dependendo de uma corrida, nunca mais conecta. O log interno dele repete `no usable brokers`, e o programa não fica sabendo de nada. É a [issue 5301](https://github.com/confluentinc/librdkafka/issues/5301) da biblioteca, ainda aberta.

**O que se viu**, em duas máquinas:

| Onde | Quantos ficaram mudos |
|---|---|
| Outra máquina, um Kafka real | 1 de cerca de 680 |
| Outra máquina, um broker falso que dá essa resposta, CPU ocupada | 17 de 80, e nenhum voltou em uns 6 minutos |
| O mini PC, um broker falso, CPU ocupada | 23 de 24, sem nenhuma conexão em 75 segundos |
| O mini PC, o mesmo, CPU livre | 0 de 24 |

O primeiro broker falso do mini PC saía na primeira pergunta de um producer novo, e não mostrou nada, 0 de 80. O producer tinha que já estar escrevendo, e receber antes o erro 6, como com um Kafka real. A opção da biblioteca para esse caso, `metadata.recovery.rebootstrap.trigger.ms`, não ajudou. Um `Producer` novo no mesmo processo sempre ajudou.

**O que isso queria dizer para o projeto.** O producer dos terremotos podia ficar mudo depois de um reinício do Kafka até alguém o reiniciar, só com uma linha no log dizendo que o Kafka ainda não tinha todos os eventos. Agora ele troca para um `Producer` novo quando passam 30 segundos sem resposta ([decisão 11](../adr/0011-confluent-kafka-for-the-producer.pt-BR.md)). No mini PC, na mesma corrida, 20 de 24 ficaram mudos. Os 20 mandaram tudo na leitura seguinte, cada mensagem uma vez. A revisão do mantenedor fez o mesmo em outra máquina: 16 de 80 ficaram mudos, e os 16 mandaram tudo na leitura seguinte.

Isso desfaz uma escolha da [Fase 1](phase-1.pt-BR.md): uma mensagem sem resposta continuava a caminho, para não ir duas vezes. Agora ela pode ir duas vezes, e o consumer tem que ignorar a segunda, como já tinha depois de um reinício.

**Os testes.** Ficar mudo é uma corrida, então nenhum teste espera por ela. Um broker falso recusa tudo até haver um segundo producer, e outro guarda a resposta até o primeiro ter ido embora. Os dois testes falham com o código de antes. No `check_kafka.py`, se o producer do teste fica mudo, um novo escreve e o caso diz isso. O log ainda tem que terminar com um record escrito depois da queda, e o cliente ainda tem que ter exatamente o que está no log.

**O que não está provado.** A CI não guarda o log interno da biblioteca. Lá os sinais são os mesmos, mas ninguém viu a causa. Nada sobre o producer tem prova, e a corrida só foi vista em testes.

## Pull request 7: o fim da fase

2026-12-24. Notas de laboratório, em ordem.

**O ponto cego é maior do que escrevemos.** A [decisão 22](../adr/0022-where-the-client-connects-and-starts.pt-BR.md) falava de um tópico apagado e refeito. A revisão do mantenedor no pull request 6 viu o mesmo quando o Kafka perde o fim do log. Os dois foram repetidos aqui antes de escrever qualquer palavra, três vezes cada, sempre com o mesmo resultado:

| | Enquanto o log é menor que o offset salvo | Depois que ele cresce além |
|---|---|---|
| Tópico refeito, offset salvo 5 | 3 records: erro 1, `out of range 0 to 3` | 8 records: só vieram os do 5, do 6 e do 7, sem aviso |
| Log cortado de 10 records para 8, offset salvo 10 | Erro 1, `out of range 0 to 8` | Mais 4: vieram os do 10 e do 11. Os novos do 8 e do 9 nunca vieram |

O log foi cortado à mão, com o Kafka morto, e o Kafka aceitou o arquivo. Parece uma queda de energia, mas não é uma.

**Fica para a Fase 5.** O consumer tem de decidir o que faz com esse ponto cego, já que o offset dele fica no PostgreSQL e pode sobreviver a um Kafka que foi refeito. O producer também tem uma parte nisso: ele lembra, na memória, do que o Kafka confirmou. Se o Kafka depois perde o fim do log, o producer não manda esses eventos de novo até ser reiniciado. Isso vem da leitura do código dele. Ninguém testou.

**A auditoria.** A `/ponytail-audit` do projeto inteiro não achou nenhum bug no cliente, e achou outras oito coisas, todas corrigidas aqui:

1. As decisões 19 e 20 falavam em valores padrão. O cliente não tem nenhum: quem usa escreve todos. As decisões agora os chamam de recomendados. O código não mudou.
2. A decisão 17 dizia que o loop nunca termina. Desde a decisão 26, ele termina.
3. Os READMEs, a página inicial e a arquitetura diziam que ainda não havia cliente.
4. O texto de `ask` esperava por um tipo que existe desde o pull request 4.
5. Trinta e um nomes importados nas provas da Fase 2 não eram usados. Sem eles, tudo continua provado.
6. Cinco definições do codec não tinham um comentário próprio.
7. As métricas tinham 10 linhas a menos nas provas do cliente, e uma soma de erros plantados que não fechava. Agora ela é a soma das listas desta página.
8. O `check_kafka.py` dizia que leva dois minutos. Ele leva uns 80 segundos.

**Um teste que deixou passar um erro.** A revisão da correção do producer plantou mais um: um segundo `Producer` criado só com o endereço, sem idempotência. Os testes passaram. Agora o teste compara as configurações dos dois, e o recusa.

**Com caches vazios,** com 4 processos, tudo o que há em `rattle/` levou 6 min 19 s para provar, e 2 s para testar. As duas pastas ocuparam 16 GiB. Na Fase 2 foram 5 min 46 s e 2 s, sem o cliente.

## A fase inteira

Do merge anterior a cada pull request até o último commit dele. O tempo inclui a espera pela aprovação de cada especificação pelo mantenedor.

| # | O quê | Início, UTC | Último commit | Tempo |
|---|---|---|---|---|
| 1 | O reconhecimento e as decisões | 16:11 | 17:05 | 54 min |
| 2 | As regras, sem IO | 17:09 | 17:46 | 37 min |
| 3 | Uma mensagem inteira, de ida e volta | 17:50 | 18:42 | 52 min |
| 4 | Conectar, e as primeiras perguntas | 18:49 | 19:44 | 55 min |
| 5 | O loop | 20:03 | 22:06 | 2 h 04 min |
| 6 | Um Kafka real | 22:17 | 23:23 | 1 h 06 min |
| | O producer que ficou mudo | 00:55 | 01:43 | 48 min |
| 7 | O fim da fase | 01:46 | | |

No total, umas 7 h 15 min nas sete primeiras linhas.

| | `client` |
|---|---|
| Programa | 2.538 |
| Testes em Rattle, e os três programas para os testes | 968 |
| Especificação | 1.670 |
| Prova | 4.979 |
| Quebras de propósito, recusadas pela prova | 164 |
| Quebras de propósito onde a prova não diz nada, pegas pelos testes | 18 |

**O que as provas não pegaram**, e quem pegou:

- **Records pulados depois de um `TryAgain`.** O primeiro contrato do protótipo só pedia offsets dentro dos limites. Um erro plantado mostrou isso.
- **Um pedido enviado para sempre.** O contrato de `ask` só falava do fim, e um corpo que nunca termina passou. Quem achou foi a revisão.
- **Uma resposta que nunca existiu.** O contrato do loop aceita uma que a prova inventou, e duas leis partiam de algo falso, então não provavam nada. Quem achou foi a revisão do mantenedor. As leis foram corrigidas, e o limite do contrato fica, por escrito.
- **Um tópico refeito, ou um log cortado.** O cliente não consegue ver isso, e nenhum contrato conseguiria: é sobre o Kafka, e não sobre o nosso código. O reconhecimento leu o primeiro no protocolo, e a revisão achou o segundo.
- **Um producer que fica mudo.** Ele é em Python e não tem prova. Os testes do cliente o acharam, ao falhar pelo motivo errado.

E os testes também erraram, pelo menos cinco vezes: uma morte antes de cada chamada que não era antes de todas, uma espera arredondada para baixo que ninguém via, um cliente parado quando deveria estar lendo, mortes antes de algo ser salvo, e configurações que ninguém comparava. Quem os mostrou foi um erro plantado contra o teste, a revisão, ou um tempo que não fazia sentido.
