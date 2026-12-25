# 43. Um ID antigo sempre aponta para o atual

[English](0043-an-old-id-points-to-the-current-one.md) · **Português (Brasil)** · [Español (Latinoamérica)](0043-an-old-id-points-to-the-current-one.es-419.md)

**Aceita**, em 25/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

A [decisão 6](0006-an-event-may-change-its-id.pt-BR.md) marca a linha de um ID antigo com o ID que tomou o lugar dele. Ela olha só para os IDs da mensagem. Se A vira B, e depois A volta em uma mensagem que não menciona B, as duas linhas seriam atuais, e o mesmo terremoto apareceria duas vezes. Um PostgreSQL 19 real mostrou isso.

Ela também não dizia o que acontece quando duas versões têm o mesmo `updated_at`.

## Opções

- **Aceitar.** Não sabemos com que frequência acontece.
- **Uma tabela de grupos de IDs.** A mais correta, e mais uma tabela com regras próprias.
- **Seguir os ponteiros que já existem.**

## Decisão

O grupo de uma mensagem é o `event_id` dela, os outros IDs, as linhas para onde eles apontam, e as linhas que apontam para qualquer um deles. No grupo, a linha com o `updated_at` mais recente é a atual, e todas as outras apontam direto para ela. No empate, ganha o menor ID, byte a byte.

É um comando para cada evento, depois do que escreve a linha dele, na mesma transação.

A migração da Fase 5 cria um índice em `superseded_by`, só para as linhas que têm um valor ali.

## Consequências

- Nenhum ponteiro vai para uma linha que também aponta para outra. Por isso, um passo basta para achar o grupo inteiro, por mais longa que seja a história.
- O resultado não depende de qual linha chegou primeiro. Em 150 histórias aleatórias, com 6 IDs e 12 mensagens cada, ele foi sempre igual ao de um modelo simples em Python.
- Um ID que uma mensagem menciona, e que ainda não tem linha, não é lembrado. Se ele chega depois em uma mensagem que não menciona nenhum outro, é um evento separado. A USGS costuma enviar todos os IDs a cada vez.
- Sem o índice, o tempo de cada 1.000 eventos cresceu de 0,26 para 0,78 s nos primeiros 6.000. Com ele, ficou entre 0,21 e 0,26 s. Foi uma rodada, com um cliente em Python.
- Nada disto é provado: é SQL. Os testes repetem as histórias aleatórias.
