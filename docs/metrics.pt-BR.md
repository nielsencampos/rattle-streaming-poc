# Métricas das provas

[English](metrics.md) · **Português (Brasil)** · [Español (Latinoamérica)](metrics.es-419.md)

Quanto cada módulo de `rattle/` levou para ser escrito e provado. Cada pull request que muda um módulo atualiza a linha dele, e o [diário](journal/phase-2.pt-BR.md) conta a história por trás dos números.

## Como se conta

- **Programa:** as linhas de `src/`, com os contratos, que são parte do código.
- **Especificação:** as linhas de `specs/`, as definições que os contratos usam.
- **Prova:** as linhas de `proofs/` e `lemmas/`.
- **Linhas** como o `wc -l` conta, então comentários e linhas em branco também contam.
- **Programas auxiliares,** que só os testes usam, contam como linhas de teste do módulo a que servem, e as provas deles como provas dele. O `consumer/program` e o `mcp/program` são o próprio consumer e o próprio servidor MCP, então contam como programa.
- **Totais:** as linhas com o total são do fim de cada fase, e não mudam depois. A linha de um módulo é de agora, então a soma dos módulos não dá os totais.
- **Build:** o tempo do `bazel build` do módulo no mini PC, com a biblioteca padrão já no cache do Bazel. Com o cache vazio, a biblioteca soma uns 5 min 40 s ao primeiro build.
- **Tentativas:** as execuções de `bazel run //PACOTE:NOME.dev` e `bazel build` até o build passar.

## Por módulo

| Módulo | Fase | Programa | Especificação | Prova | Build | Tentativas |
|---|---|---|---|---|---|---|
| `here` | 0 | 64 | 53 | 70 | 3 s | umas 8 |
| `wire` | 2 | 632, e 253 de testes | 120 | 159 | 4 s | umas 23, e 17 quebras de propósito |
| `crc32c` | 2 | 87, e 55 de testes | 48 | 196 | 3 s | umas 20, e 11 quebras de propósito |
| `codec` | 2 | 2.494, e 1.957 de testes | 1.389 | 2.500 | 17 s | umas 165, e 73 quebras de propósito |
| Fase 2, no total | 2 | 2.406, e 2.041 de testes | 1.517 | 2.809 | 5 min 56 s com caches vazios, com 4 processos | umas 200, e 95 quebras de propósito |
| `client` | 3 | 2.693, e 1.210 de testes | 1.190 | 2.896 | 13 s | umas 168, e 195 quebras de propósito |
| Fase 3, no total | 3 | 2.538, e 968 de testes | 1.670 | 4.979 | 6 min 21 s com caches vazios, com 4 processos, e com a Fase 2 | umas 160, e 182 quebras de propósito |
| `line` | 4 | 848, e 30 de testes | 533 | 2.163 | 4 s | 3, e 6 quebras de propósito |
| `pg_codec` | 4 | 1.104, e 721 de testes | 653 | 513 | 7 s | umas 27, e 24 quebras de propósito |
| `session` | 4 | 1.154, e 1.094 de testes | 500 | 1.500 | 9 s | umas 34, e 40 quebras de propósito |
| `pg_client` | 4 | 1.194, e 529 de testes | 650 | 1.606 | 5 s | umas 50, e 61 quebras de propósito |
| Fase 4, primeira parte, no total | 4 | 2.813, e 1.695 de testes | 2.110 | 4.972 | 7 min 24 s com caches vazios, com 4 processos, e com as Fases 2 e 3 | umas 70, e 72 quebras de propósito |
| `scram` | 4 | 1.035, e 479 de testes | 430 | 1.115 | 12 s | umas 37, e 66 quebras de propósito |
| Fase 4, no total | 4 | 3.827, e 2.431 de testes | 2.732 | 6.739 | 7 min 33 s com caches vazios, com 4 processos, e com as Fases 2 e 3 | umas 140, e 173 quebras de propósito |
| `log` | 5 | 394, e 799 de testes | 245 | 745 | 4 s | umas 18, e 31 quebras de propósito |
| `event` | 5 | 780, e 3.708 de testes | 507 | 1.277 | 4 s | umas 34, e 105 quebras de propósito |
| `consumer` | 5 | 3.771, e 2.503 de testes | 997 | 2.482 | 11 s | umas 116, e 177 quebras de propósito |
| Fase 5, no total | 5 | 4.938, e 7.010 de testes | 1.744 | 4.445 | 7 min 42 s com caches vazios, com 12 processos, e com as Fases 2 a 4 | umas 157, e 311 quebras de propósito |
| `json` | 6 | 1.316, e 1.708 de testes | 792 | 4.295 | 9 s | umas 100, e 103 quebras de propósito |
| `tremor_mcp` | 6 | 934, e 2.854 de testes | 584 | 391 | 6 s | umas 20, e 96 quebras de propósito |
| `mcp` | 6 | 3.281, e 491 de testes | 1.368 | 2.145 | 10 s | umas 111, e 110 quebras de propósito |
| Fase 6, no total | 6 | 5.531, e 5.053 de testes | 2.744 | 6.831 | 8 min 52 s depois de um `bazel clean`, com 12 processos, e com as Fases 2 a 5 | umas 231, e 309 quebras de propósito |

Até a Fase 4, `line` era uma parte de `client`, então a linha da Fase 3 conta os dois, como eram no fim dela. As tentativas que `line` levou naquela época estão nas de `client`. A linha da primeira parte da Fase 4 também conta `line`, e 4 quebras de propósito que estão nas de `client`. A linha da Fase 4 conta tudo das duas partes, e cada quebra de propósito uma vez só, mesmo quando ela está nas linhas de dois módulos. As linhas das Fases 5 e 6 são a soma dos três módulos de cada uma: o que uma fase mudou nos mais antigos está nas linhas deles.
