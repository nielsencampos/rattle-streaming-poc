# 8. As provas rodam fora do GitHub

[English](0008-proofs-run-outside-github.md) · **Português (Brasil)** · [Español (Latinoamérica)](0008-proofs-run-outside-github.es-419.md)

**Aceita**, em 23/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

O Rattle não tem binário pronto. O README dele pede 32 GiB de memória e fala em 4 a 6 horas em 12 núcleos para compilar o compilador, e pede 16 GiB para usá-lo.

## Opções

- **Compilar o compilador no CI.** Grande demais para as máquinas gratuitas.
- **Publicar o nosso binário do compilador e baixá-lo no CI.** Dá para fazer, mas todos teriam que confiar em um binário feito por nós.
- **Rodar as provas na máquina que tem o compilador** e mostrar o resultado no pull request.

## Decisão

As provas rodam onde o compilador foi compilado. O pull request traz o comando, a saída, o commit do Rattle e o SHA-256 do compilador. No GitHub, o CI confere o Python, os docs e o site.

## Consequências

- CI verde não quer dizer que as provas passaram. O README e cada pull request dizem isso.
- Quem revisa precisa confiar na saída colada ou rodar de novo.
- Qualquer pessoa pode repetir a partir do commit fixado, com memória e tempo suficientes.
- Se aparecer um binário oficial, esta decisão deve ser refeita.
- Uma imagem com o compilador pronto, para quem quer repetir as provas, veio na Fase 5: [decisão 63](0063-an-image-with-the-compiler.pt-BR.md).
- Desde a Fase 5, o CI também confere o Go, e testa as imagens públicas em Rattle. As provas continuam fora.

## Medido de novo, em 24/12/2026

No fim da Fase 2, tudo o que o `scripts/check_rattle.sh` prova e testa rodou a partir de caches vazios, com 4 processos, como um CI rodaria. Levou uns 6 minutos, com um pico de 16 GiB de memória, somando todos os processos, e 15 GiB de disco. Um `runner` padrão do GitHub para repositório público tem 16 GB de memória e 14 GB de disco, então as provas não cabem ali. O [diário da Fase 2](../journal/phase-2.pt-BR.md) tem os números.

O mantenedor manteve esta decisão. Um `runner` próprio, no mini PC que tem o compilador, caberia, mas o repositório é público: um pull request de fora poderia rodar o seu código nessa máquina.
