# 31. Uma biblioteca só para o socket dos dois clientes

[English](0031-one-library-for-the-socket.md) · **Português (Brasil)** · [Español (Latinoamérica)](0031-one-library-for-the-socket.es-419.md)

**Aceita**, em 25/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

O cliente Kafka tem uma camada fina que conecta, envia, recebe, espera com limite de tempo e ouve o SIGTERM. Ela está provada, e testada com um servidor falso e um Kafka real. O cliente PostgreSQL precisa do mesmo.

## Opções

- **Copiar.** O cliente Kafka não muda. Mas umas 600 linhas e as provas delas passam a existir duas vezes, e uma correção em uma pode nunca chegar à outra.
- **Compartilhar.** O código vai para uma biblioteca própria, e o cliente Kafka é provado e testado de novo.

## Decisão

Compartilhar, em um pull request próprio, antes de qualquer código do cliente PostgreSQL. O que se muda é o que não diz nada sobre o Kafka: as esperas, os bytes, e como uma conexão abre e fecha. O tamanho na frente da mensagem e os números dos pedidos ficam no cliente Kafka.

Nenhuma regra muda, e nenhum contrato fica mais fraco. As regras são as das decisões [24](0024-how-the-bytes-of-a-message-move.pt-BR.md) e [25](0025-how-a-connection-opens-and-closes.pt-BR.md).

## Consequências

- Todas as verificações da Fase 3 rodam de novo, também as que usam um Kafka real.
- Uma mudança nesta biblioteca passa a ter de ser testada nos dois clientes.
- Um contrato pode precisar de outra forma para servir aos dois. Se uma regra tivesse de mudar, o trabalho para e o mantenedor decide.
