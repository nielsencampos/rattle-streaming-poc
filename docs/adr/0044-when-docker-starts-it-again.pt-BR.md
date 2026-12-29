# 44. Quando o Docker inicia o consumer de novo

[English](0044-when-docker-starts-it-again.md) · **Português (Brasil)** · [Español (Latinoamérica)](0044-when-docker-starts-it-again.es-419.md)

**Aceita**, em 25/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

O consumer roda como um serviço. Se ele morre, alguém tem de iniciá-lo de novo. Mas uma senha errada tem de pará-lo de vez, e o Docker não sabe por que um programa terminou: só vê o código de saída. Com `restart: always`, a senha errada seria tentada sem fim.

O cliente do Kafka e a função já esperam e tentam de novo sozinhos, para tudo o que passa. Então, quando o programa decide sair, iniciá-lo de novo não ajuda.

Programas que só dormem ou saem foram testados com o Docker 29.10.2, uma vez cada, com `restart: on-failure`:

| O que aconteceu | O que o Docker fez |
|---|---|
| Saiu com o código 0 | Nada |
| Saiu com o código 1 | Iniciou de novo, 6 vezes em 4 segundos |
| O Docker parou e voltou, com o programa rodando | Iniciou de novo |
| O Docker e o programa foram mortos, e o Docker voltou | Iniciou de novo |

## Opções

- **`always` ou `unless-stopped`.** Iniciam o programa de novo depois de qualquer fim.
- **`no`.** Um programa que é morto fica parado.
- **`on-failure` com um limite.** Uma senha errada ainda é tentada algumas vezes.
- **`on-failure`, com o código 0 para cada fim que o programa escolheu.**

## Decisão

`restart: on-failure`. O programa sai com o código 0 depois de um SIGTERM, e também quando para de vez: uma senha errada, uma configuração recusada, uma versão desconhecida, outro log. A última linha do log dele diz qual foi, como um erro. Qualquer outro código quer dizer que ele não escolheu sair: foi morto, ou quebrou.

**A imagem** é feita por um `Dockerfile` deste repositório, com o programa que foi compilado e provado fora do GitHub ([decisão 8](0008-proofs-run-outside-github.pt-BR.md)). No começo, ela só era usada no computador onde foi feita, e antes do fim da Fase 5 ficou [pública](../consumer.pt-BR.md). Ela roda na rede do computador, já que os clientes só se conectam a `127.0.0.1`. A configuração vem em variáveis de ambiente, sem nenhuma senha na imagem.

## Consequências

- Quem olha só o código de saída não vê que o consumer parou com um erro. O log diz, e um contêiner que não está rodando também.
- Um programa que quebra a cada início é iniciado sem fim, e o Docker espera mais a cada vez.
- Quem vê o ambiente do contêiner vê a senha. Neste computador, é quem já pode ler o `.env`.
- Os consumers da Fase 7 podem usar as mesmas variáveis, a mesma rede e a mesma regra do código de saída, para que só a imagem mude.
- A tabela acima não foi feita com o consumer, nem com um computador que reiniciou de verdade. A Fase 5 testa o próprio consumer: uma senha errada tem de dar uma conexão no log do PostgreSQL, e nenhuma a mais.
