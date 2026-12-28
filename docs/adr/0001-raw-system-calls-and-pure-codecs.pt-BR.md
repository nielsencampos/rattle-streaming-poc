# 1. Chamadas de sistema diretas e codecs puros

[English](0001-raw-system-calls-and-pure-codecs.md) · **Português (Brasil)** · [Español (Latinoamérica)](0001-raw-system-calls-and-pure-codecs.es-419.md)

**Aceita**, em 23/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

Os clientes precisam de TCP. No Rattle, uma chamada a C é um axioma, e um axioma falso anula todas as garantias. A biblioteca padrão tem o `TcpStream`, mas nenhum contrato diz quais bytes ele transporta.

## Opções

- **Sockets em C.** Todo mundo conhece, e nada sobre eles é provado.
- **`std::net::TcpStream`.** Confortável, mas suas funções precisam ser `#[unconfined]`, e qualquer afirmação sobre os bytes para ali.
- **`std::os::linux`.** Uma função por chamada de sistema. Cada contrato diz quais bytes foram enviados e recebidos.

## Decisão

Usamos `std::os::linux`, em uma camada fina que só abre, lê, grava e fecha. O resto, os codecs e o estado de cada sessão, é código puro: entram bytes, saem bytes. Código puro pode ser `#[total]`, ou seja, nunca entra em pânico e sempre termina.

## Consequências

- As provas difíceis nunca tocam na rede, e os codecs podem ser testados sem servidor.
- Leituras parciais, gravações parciais e chamadas interrompidas ficam por nossa conta.
- Código que faz E/S não pode ser total. Nada prova que a rede responde.
- A [decisão 26](0026-the-loop-tries-again-tells-and-ends.pt-BR.md) mudou uma parte disto: os loops acima da camada fina também são `#[unconfined]`, e as provas deles não dizem nada das chamadas.
- O exemplo mínimo, [`rattle/here`](../../rattle/here/src/main.rt), foi provado em 23/12/2026.
