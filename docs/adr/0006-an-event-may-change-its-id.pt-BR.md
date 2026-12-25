# 6. Um evento pode trocar de ID

[English](0006-an-event-may-change-its-id.md) · **Português (Brasil)** · [Español (Latinoamérica)](0006-an-event-may-change-its-id.es-419.md)

**Aceita**, em 23/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

A USGS diz que o `id` de um evento é o preferido naquele momento e pode mudar. O campo `ids` lista todos. Em 23/12/2026, 1.370 dos 10.820 eventos dos últimos 30 dias tinham mais de um ID.

## Opções

- **Ignorar.** O mesmo terremoto apareceria de novo na tabela a cada troca de ID.
- **Um ID nosso.** O mais correto. Exige uma segunda tabela e uma fusão quando dois IDs se revelam o mesmo evento.
- **Marcar a linha antiga.** `superseded_by` diz qual ID tomou o lugar dela.

## Decisão

Marcamos a linha antiga. A mensagem leva os outros IDs. Na mesma transação do upsert, a linha com o `updated_at` mais recente é a atual, e as outras apontam para ela. As consultas leem só as linhas sem `superseded_by`.

## Consequências

- Nada é apagado, então dá para ver o histórico da troca.
- Se a USGS voltar ao primeiro ID, a linha dele volta a ser a atual.
- Se uma versão antiga chegar atrasada, ela já é gravada apontando para a linha atual.
- Toda consulta precisa deixar de fora as linhas antigas. Uma view faz isso, para ninguém esquecer.
- O feed não avisa quando um evento foi excluído. Na versão final, um evento excluído continua na tabela.
- A [decisão 43](0043-an-old-id-points-to-the-current-one.pt-BR.md) acrescenta o que acontece quando uma mensagem não menciona um ID que já estava ligado, e quando duas versões têm o mesmo horário.
