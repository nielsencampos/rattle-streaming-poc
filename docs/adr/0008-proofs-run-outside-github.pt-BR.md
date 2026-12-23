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
