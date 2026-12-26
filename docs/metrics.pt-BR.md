# Métricas das provas

[English](metrics.md) · **Português (Brasil)** · [Español (Latinoamérica)](metrics.es-419.md)

Quanto cada módulo de `rattle/` levou para ser escrito e provado. Cada pull request que muda um módulo atualiza a linha dele, e o [diário](journal/phase-2.pt-BR.md) conta a história por trás dos números.

## Como se conta

- **Programa:** as linhas de `src/`, com os contratos, que são parte do código.
- **Especificação:** as linhas de `specs/`, as definições que os contratos usam.
- **Prova:** as linhas de `proofs/` e `lemmas/`.
- **Linhas** como o `wc -l` conta, então comentários e linhas em branco também contam.
- **Build:** o tempo do `bazel build` do módulo no mini PC, com a biblioteca padrão já no cache do Bazel. Com o cache vazio, a biblioteca soma uns 5 min 40 s ao primeiro build.
- **Tentativas:** as execuções de `bazel run //PACOTE:NOME.dev` e `bazel build` até o build passar.

## Por módulo

| Módulo | Fase | Programa | Especificação | Prova | Build | Tentativas |
|---|---|---|---|---|---|---|
| `here` | 0 | 57 | 53 | 70 | 3 s | umas 8 |
| `wire` | 2 | 459, e 238 de testes | 120 | 159 | 4 s | umas 23, e 17 quebras de propósito |
| `crc32c` | 2 | 69, e 55 de testes | 48 | 196 | 3 s | umas 20, e 11 quebras de propósito |
| `codec` | 2 | 1.936, e 1.815 de testes | 1.389 | 2.500 | 17 s | umas 165, e 71 quebras de propósito |
| Fase 2, no total | 2 | 2.406, e 2.041 de testes | 1.517 | 2.809 | 5 min 56 s com caches vazios, com 4 processos | umas 200, e 95 quebras de propósito |
| `client` | 3 | 2.076, e 968 de testes | 1.189 | 2.896 | 13 s | umas 168, e 195 quebras de propósito |
| Fase 3, no total | 3 | 2.538, e 968 de testes | 1.670 | 4.979 | 6 min 21 s com caches vazios, com 4 processos, e com a Fase 2 | umas 160, e 182 quebras de propósito |
| `line` | 4 | 588 | 533 | 2.163 | 4 s | 3, e 6 quebras de propósito |
| `pg_codec` | 4 | 807, e 688 de testes | 653 | 513 | 7 s | umas 27, e 24 quebras de propósito |
| `session` | 4 | 919, e 984 de testes | 500 | 1.506 | 9 s | umas 34, e 40 quebras de propósito |
| `pg_client` | 4 | 832, e 354 de testes | 629 | 1.442 | 5 s | umas 41, e 50 quebras de propósito |
| Fase 4, primeira parte, no total | 4 | 2.813, e 1.695 de testes | 2.110 | 4.972 | 7 min 24 s com caches vazios, com 4 processos, e com as Fases 2 e 3 | umas 70, e 72 quebras de propósito |
| `scram` | 4 | 712, e 461 de testes | 430 | 1.115 | 12 s | umas 37, e 66 quebras de propósito |
| Fase 4, no total | 4 | 3.827, e 2.431 de testes | 2.732 | 6.739 | 7 min 33 s com caches vazios, com 4 processos, e com as Fases 2 e 3 | umas 140, e 173 quebras de propósito |
| `log` | 5 | 295, e 751 de testes | 245 | 740 | 4 s | umas 18, e 31 quebras de propósito |
| `event` | 5 | 610, e 3.616 de testes | 507 | 1.279 | 4 s | umas 34, e 105 quebras de propósito |
| `consumer` | 5 | 2.819, e 2.004 de testes | 972 | 2.330 | 11 s | umas 100, e 153 quebras de propósito |

Até a Fase 4, `line` era uma parte de `client`, então a linha da Fase 3 conta os dois, como eram no fim dela. As tentativas que `line` levou naquela época estão nas de `client`. A linha da primeira parte da Fase 4 também conta `line`, e 4 quebras de propósito que estão nas de `client`. A linha da Fase 4 conta tudo das duas partes, e cada quebra de propósito uma vez só, mesmo quando ela está nas linhas de dois módulos.
