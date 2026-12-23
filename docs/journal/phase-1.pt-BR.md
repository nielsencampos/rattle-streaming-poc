# Diário da Fase 1: infraestrutura e producer

[English](phase-1.md) · **Português (Brasil)** · [Español (Latinoamérica)](phase-1.es-419.md)

O que foi tentado, o que travou, como se resolveu e quanto tempo levou. O trabalho é feito por um assistente de IA, então os tempos são os dele, em uma máquina na nuvem.

## Pull request 1: a base

23/12/2026. Cerca de 7 minutos da aprovação até o pull request.

**O que foi tentado.** As checagens de texto do Dummy User Manager, primeiro como estavam, nos docs que já existiam. Depois, as mesmas checagens adaptadas, a checagem dos docs, o projeto Python, o CI e as duas skills de revisão.

**O que travou e como se resolveu.**

- **Textos corretos foram recusados.** Sem mudança nenhuma, os scripts deram 176 avisos em 29 docs. Todos eram termos técnicos, nomes ou alarmes falsos, então nenhum texto existente precisou mudar. Os termos agora estão em `scripts/text_check.toml`.
- **Um desenho foi lido como prosa.** A árvore de pastas do plano deu 17 avisos sobre espaços. O Dummy User Manager confere os seus blocos `text` porque um deles é um prompt. Aqui nenhum é, então todo bloco de código fica de fora.
- **O artigo antes de um trecho de código.** Em inglês, ele depende do som da palavra seguinte, e o LanguageTool não sabe como o código soa. O script só pula essa regra quando há código logo depois dele.
- **O plano só existia em inglês.** O mantenedor escolheu traduzi-lo. As três versões têm o mesmo SQL, e nada impedia que uma delas envelhecesse. Por isso, a checagem dos docs agora também compara o código, não só os títulos e as tabelas.
- **Três pontos cegos.** O codespell pula pastas ocultas por padrão, então não lia `.github/` nem `.claude/`. A checagem dos docs se perdia depois de um bloco de código em uma linguagem como `c++`. Ela também aceitava um link quebrado que tivesse título. Todos foram achados na revisão, e os dois últimos têm testes.

**O que é diferente do Dummy User Manager.** O mypy no lugar do Pyright, como o plano pede. Nada de pre-commit, já que o CI roda as mesmas checagens. Uma regra do Ruff recusa arquivo, classe ou função sem docstring.
