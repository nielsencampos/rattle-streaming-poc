# 63. Uma imagem com o compilador, para repetir as provas

[English](0063-an-image-with-the-compiler.md) · **Português (Brasil)** · [Español (Latinoamérica)](0063-an-image-with-the-compiler.es-419.md)

**Aceita**, em 28/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

O Rattle não tem binário pronto. Construir o compilador levou 3 h 42 min no mini PC, então quase ninguém repete as nossas provas. O [diário da Fase 0](../journal/phase-0.pt-BR.md#o-que-fica-em-aberto) deixou aberta a pergunta de publicar o compilador.

## Opções

- **Não publicar nada.** Quem quer conferir as provas constrói o compilador antes.
- **Um arquivo em uma release.** É só o compilador: ainda falta juntar o resto do Rattle, o Bazel e as ferramentas, nas versões certas.
- **Uma imagem só com o compilador.** O mesmo problema, em outro pacote.
- **Uma imagem com tudo o que as provas precisam.** Um comando roda o `scripts/check_rattle.sh`.

## Decisão

**Uma imagem com tudo o que as provas precisam.** Ela tem o compilador pronto, o Rattle no commit fixado, o Bazel, as ferramentas e as licenças do que vai dentro. O nosso código não está nela: ele entra na hora de rodar.

A publicação no registro do GitHub é do mantenedor, depois do merge do pull request que a traz, com uma tag fixa. As imagens dos três consumers eram para a Fase 7, mas o mantenedor as publicou no mesmo dia. A Fase 7 publica outras, se algo mudar.

**Há dois `antt`, e eles não são o mesmo.** O `antt` é o programa que confere a lógica do Rattle.

| Qual | De onde vem | O que faz |
|---|---|---|
| O pronto, na imagem | Refeito dentro do Docker, a partir do commit fixado | Só confere o formato dos nossos arquivos `.antt` |
| O das provas | O Bazel o constrói a partir do código do Rattle, na máquina de quem roda | Participa das provas: 53 ações o usam para conferir as bibliotecas de lógica |

O pronto do mini PC não entra, porque o Cargo gravou nele a pasta pessoal de quem o construiu. O da imagem foi feito em uma pasta que não é de ninguém. O compilador não tem esse caminho: é o mesmo arquivo, com o mesmo SHA-256.

## O que ela não prova

**Que o compilador é honesto.** Quem roda a imagem confia em um binário feito por nós. Quem não confia em nós constrói o seu, a partir do mesmo commit, e compara o SHA-256. O compilador também vem sem prova sobre ele próprio, como diz o [diário da Fase 0](../journal/phase-0.pt-BR.md#o-que-esta-compilação-não-dá).

## Consequências

- A [decisão 8](0008-proofs-run-outside-github.pt-BR.md) continua valendo: as provas oficiais são as do mini PC, e o CI não usa esta imagem.
- Uma imagem que foi pública não volta a ser privada: quem a baixou fica com ela.
- Ela pede cerca de 17 GiB de memória com 4 processos, ou 19 GiB com 12, 15 GB de disco e um processador x86-64 com AVX2.
- Cada contêiner novo precisa de internet, porque o Bazel baixa o Rust, cerca de 800 MB, e as regras dele.
- Outro commit do Rattle, ou outro compilador, pede outra imagem, com outra tag.
