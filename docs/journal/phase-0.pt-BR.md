# Diário da Fase 0: o reconhecimento

[English](phase-0.md) · **Português (Brasil)** · [Español (Latinoamérica)](phase-0.es-419.md)

O que foi tentado, o que travou, como foi resolvido e quanto tempo levou. Quem faz o trabalho é um assistente de IA, então os tempos são dele, menos os do mini PC.

## Compilando o Rattle

23/12/2026. O Rattle não tem versão publicada, nem tag, nem binário pronto: os pacotes dele são todos `v0.0.0`, e existe um único commit. Por isso, o primeiro passo é construir o compilador a partir do código, o que o README dele estima em 4 a 6 horas, com 12 núcleos e 32 GiB de memória.

Duas máquinas compilaram o mesmo commit, `3237c1496bb7566637d2bacf51c67d8c984d4e56`:

| | Contêiner na nuvem | Mini PC do mantenedor |
|---|---|---|
| Processador | 4 núcleos | Ryzen 5 7430U, 6 núcleos e 12 threads |
| Memória | 15 GiB, mais 16 GiB de swap | 61 GiB |
| Disco livre | 36 GB | mais de 300 GB |
| Processos ao mesmo tempo | 2, e 3 a partir das 18:18 UTC | 10 |
| Início | 16:21:29 UTC | 18:20:54 UTC |
| Stage 0, o build do AnTT com o Cargo | 18 min 11 s | 13 min 08 s |
| Stage 0, inteiro | cerca de 19 minutos | 13 min 44 s |
| Stage 1, sintaxe e nomes | cerca de 52 minutos | 43 min 00 s |
| Stage 1, 2.679 lotes de MIR | cerca de 2 horas | menos de uma hora |
| Stage 1, inteiro | cerca de 4 h 29 min | 2 h 17 min 32 s |
| Stage 2, o compilador inteiro pela primeira vez | cerca de 40 minutos | 54 min 13 s |
| Stage 3, esse compilador constrói um mais rápido | cerca de 7 min 30 s | 12 min 16 s |
| Stage 4, o mais rápido se reconstrói, otimizado | cerca de 5 minutos | 3 min 06 s |
| Stage 5, mais uma vez, para comparar com o stage 4 | cerca de 2 min 30 s | 1 min 57 s |
| **Tudo** | **5 h 42 min 33 s** | **3 h 42 min 48 s** |
| Maior uso de memória, com uma leitura a cada 30 segundos | 6,8 GiB, no stage 0 | não medido |

As duas terminaram com o mesmo compilador, byte a byte. Ele tem 107 MiB, e o SHA-256 dele é:

```text
f33002fbf311d44a0c1d4df229dbcbed5bdb06e401a992fb12f615fdc35747e0
```

Assim, qualquer pessoa pode compilar o commit fixado e conferir se tem o compilador usado aqui.

Os logs estão aqui como saíram, só com a pasta pessoal trocada por `~`: o build no [mini PC](logs/bootstrap-mini-pc.txt) e os [horários](logs/times-mini-pc.txt) dele, o build no [contêiner](logs/bootstrap-container.txt) e a [memória](logs/memory-container.txt) dele. Nos horários do mini PC, os stages 0 e 1 têm a hora em que o relógio foi ligado, e não a hora deles.

O mesmo build foi medido duas vezes: em uma máquina mediana e em uma com poucos recursos, abaixo do que o README pede. Não é uma comparação limpa, já que o processador, a memória e o número de processos mudam todos juntos. Ela mostra o que um desenvolvedor pode esperar de cada uma.

**No papel, o contêiner não daria conta.** O README pede 12 núcleos e 32 GiB de memória. O contêiner tinha 4 núcleos e 15 GiB, e rodou só 2 processos por vez na maior parte da compilação. Mesmo assim, terminou em 5 h 42 min, dentro das 4 a 6 horas que o README dá para a máquina maior. O maior uso de memória visto foi de 6,8 GiB. É uma compilação só, em uma máquina só, então mostra que dá para fazer, e não que sempre dá certo.

A diferença depende da etapa. Os nomes vão um módulo por vez, então mais núcleos ajudam pouco: 43 minutos contra 52. Os pedaços do primeiro executável rodam lado a lado: cerca de 22 por minuto contra 8, em leituras curtas. No stage 2, a máquina menor foi a mais rápida: 40 minutos contra 54. O Cargo demorou mais nela, 17 min 50 s contra 12 min 54 s, então ela ganhou nos módulos, com cerca de 22 minutos contra 41. O motivo não foi medido. Duas olhadas no mini PC durante o stage 3, com cinco minutos entre elas, deixam a questão aberta. O processador estava com cerca de 30% de uso, a 4,14 e depois a 3,90 GHz, o que indica um trabalho que roda quase todo em fila. Mas a temperatura ficou parada entre 84 e 85 °C enquanto a carga subia e descia, como ficaria se a máquina se segurasse em um limite. Então o calor também pode contar.

O contêiner é temporário e só serviu ao reconhecimento. O mini PC guarda o compilador para as Fases 2 a 5.

![O mini PC em pé sobre uma caixa de plástico preta, com uma tela de metal na lateral e um pequeno ventilador de mesa atrás, com o visor em 100](img/mini-pc.jpg)

A máquina mediana, com o seu sistema de refrigeração: um ventilador portátil de mesa. Ele ficou no nível 1 até o começo do stage 3 e no 100 dali em diante, então os tempos depois disso não são nas mesmas condições. A temperatura foi de 85 para 84 °C. Com o build terminado e o ventilador ainda no 100, ela caiu para 63 °C, a 4,34 GHz e com 7% do processador em uso.

## O que travou e como foi resolvido

- **Menos memória do que o README pede.** O contêiner tem a metade. O build foi reiniciado com 2 processos, 16 GiB de swap e nenhum outro contêiner ao lado. O swap nunca foi usado.
- **Sites bloqueados.** A rede do contêiner recusa `releases.bazel.build` e `bcr.bazel.build`. O Bazelisk aceita as cópias oficiais no GitHub no lugar deles. O feed da USGS e o site do LanguageTool precisaram ser liberados pelo mantenedor.
- **O silêncio é normal, mas não parece.** A etapa MIR levou quase 2 horas no contêiner e não escreveu nada no log enquanto andava. A barra de progresso foi feita à mão: `ls build/stage1/bootstrap.work | grep -cE '^Mir[0-9]+$'` conta os lotes prontos, de um total de 2.679.
- **Uma estimativa errada.** Com 348 lotes faltando, o assistente falou em 20 minutos, pelo ritmo até ali. Levou pouco mais de 30, porque os últimos lotes são os mais pesados.
- **Linhas que assustam e são normais.** O stage 1 imprime 146 linhas `skipped` e 10 `not compiled`. O primeiro compilador é provisório e não conhece a linguagem inteira. O Rattle guarda as listas do que espera, `bootstrap/skipped` e `bootstrap/uncompiled`, e o build para se aparecer algo fora delas.

## As primeiras provas

No contêiner, com 3 processos, a partir do compilador pronto.

**Programas do próprio Rattle.** O `tests/programs/cat`, um programa que repete o que lê, levou 8 min 20 s. Quase tudo foi a lógica e a biblioteca padrão, que só precisam ser conferidas uma vez. Depois, o programa rodou e repetiu uma linha. Três dos exemplos maiores dele, `chunks`, `rounding` e `zlib`, foram provados juntos em 2 min 36 s depois disso. Eles não foram executados.

**A nossa.** O [`rattle/here`](../../rattle/here/src/main.rt) abre uma conexão TCP, diz `I'm here, World!` e sai com 0 só se os mesmos bytes voltarem. Nada de `hello, world`: este precisou provar que estava aqui. A prova diz duas coisas:

- O programa faz essas quatro chamadas de sistema, nesse socket, nessa ordem, e nada mais. Ele nunca entra em pânico.
- Se o código de saída é 0, a resposta foi a saudação.

Levou cerca de oito rodadas e dez minutos, com poucos segundos cada uma depois da biblioteca conferida:

1. A primeira rodada parou na especificação, por um erro de sintaxe nela.
2. A segunda provou tudo sozinha, menos o significado do código de saída 0.
3. O resto foi para isso. Precisou de dois lemas curtos sobre listas e de um do próprio Rattle, `only_own`: as chamadas que a `main` conhece são todas as chamadas do programa.

No começo, a mensagem era `ping`. Trocar pela saudação mudou alguns números na prova, e nenhum passo dela.

| Parte | Linhas |
|---|---|
| Programa | 44 |
| Especificação | 51 |
| Prova | 63 |

Depois, o programa encontrou uma rede real, com o [`check_here.py`](../../scripts/check_here.py): um servidor que repete, um que mente, um que para no meio e nenhum. Os códigos de saída foram 0, 5, 4 e 2, como deviam ser.

O programa também foi quebrado de propósito, de três jeitos: código de saída 0 para qualquer resposta, outra mensagem e um `write` a mais. Com a mesma especificação e a mesma prova, nenhum passou.

O que a prova não diz: que um servidor responde, ou que uma leitura parcial é tentada de novo. Um cliente que faz isso é o trabalho da Fase 3.

Então a [decisão 1](../adr/0001-raw-system-calls-and-pure-codecs.pt-BR.md) fica de pé: dá para provar TCP com chamadas de sistema diretas.

**O que aprendemos para as próximas fases:**

- Cada módulo Bazel que usa o Rattle confere a biblioteca inteira de novo, porque a vê com outro nome. O projeto tem um só, `rattle/`. Com o cache em disco do Bazel, o build seguinte dele levou 16 segundos.
- `bazel run //here:here.dev` diz o que falta provar, em segundos. Só `bazel build //here` dá um veredito.

## O que esta compilação não dá

O script termina com `no theorem covers it`: o compilador construído assim não vem com prova sobre ele mesmo. O que as nossas provas dizem do nosso código depende de confiar nessa compilação.

## O que fica em aberto

Se vale publicar o compilador pronto, para ninguém precisar esperar horas. Ele tem 107 MiB, então cabe em uma release ou em uma imagem de contêiner. Precisa levar a licença do Rattle, e quem baixar pode comparar o SHA-256 com o do próprio build. Se uma máquina do GitHub conseguir provar o nosso código com ele, a [decisão 8](../adr/0008-proofs-run-outside-github.pt-BR.md) muda. Isso não foi testado.
