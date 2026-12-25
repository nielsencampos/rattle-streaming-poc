# Diário da Fase 4: o cliente PostgreSQL

[English](phase-4.md) · **Português (Brasil)** · [Español (Latinoamérica)](phase-4.es-419.md)

O que foi tentado, o que travou, como se resolveu e quanto tempo levou. Um assistente de IA faz o trabalho, no mini PC do mantenedor, então os tempos são dessa máquina. Os experimentos desta página foram programas descartáveis, fora do projeto: o que importa deles está aqui.

## Antes do primeiro pull request: o reconhecimento

25/12/2026. Um cliente de umas 60 linhas em Python, que escreve à mão os bytes do protocolo, fez perguntas a um PostgreSQL 19.0 real, em um contêiner descartável. Cada caso rodou uma vez, exceto onde o texto diz mais.

**O que confirmou o plano.** Depois de um erro, tudo até o `Sync` é ignorado, e cada `Sync` recebe um `ReadyForQuery`. O `COMMIT` em uma transação que falhou responde `ROLLBACK`. Um texto com aspas e `drop table` foi só um valor. Um texto com o caractere zero dá o erro `22021`. Uma latitude enviada como inteiro de 4 bytes, e multiplicada por `0.000001` no SQL, foi salva como exatamente `-90.000000`.

**O que surpreendeu:**

- **O `COMMIT` sem transação aberta responde `COMMIT`,** com um aviso. Então essa palavra sozinha não diz que algo foi salvo.
- **Quando outro consumer mudou o offset antes, a resposta é `UPDATE 0`,** que não é um erro. Um `COMMIT` enviado junto salvaria os eventos sem o offset. Os dois viraram a [decisão 28](../adr/0028-commit-goes-alone.pt-BR.md).
- **Enviar sem ler trava tudo,** depois de 194.000 linhas. E um comando só, com arrays, o jeito mais rápido, recusa um lote que tem o mesmo terremoto duas vezes. É a [decisão 29](../adr/0029-one-command-per-row-in-groups.pt-BR.md), com os tempos.

**O PostgreSQL saiu do ar:**

| | `docker restart` | `docker kill`, depois `docker start` |
|---|---|---|
| O que uma conexão parada viu | O erro `57P01`, e depois o fim | O fim, sem mensagem |
| Até responder de novo | 1,3 s | 1,3 s |
| No meio | `57P03`, conexões derrubadas e recusadas | Conexões derrubadas e recusadas |

É muito mais rápido que o Kafka, que levou 12,5 s depois de uma morte. Em 3 mortes logo depois da resposta ao `COMMIT`, a linha estava lá nas três. Em 3 conexões perdidas antes dessa resposta, uma fechada por nós e duas por uma morte, a linha também estava lá. Isso é sorte, e não uma regra: o cliente não tem como saber.

**Não foi tentado:** uma queda de energia real, um disco cheio, um deadlock, e o que o PostgreSQL faz com uma transação quando o cliente some.

## Pull request 1: as decisões

O mantenedor aprovou sete decisões, que são os ADRs [28](../adr/0028-commit-goes-alone.pt-BR.md) a [32](../adr/0032-no-password-in-the-tests-until-scram.pt-BR.md). O primeiro tem três delas: quando o `COMMIT` vai, o que "salvo" quer dizer, e quem o escreve.

Outras duas mudanças que o mantenedor pediu vieram no mesmo pull request:

- **Python 3.15.3,** no lugar do 3.13.18. Os pacotes são os mesmos, todos com arquivos prontos para ele. Todos os testes passaram na primeira vez. O Ruff pediu uma mudança, tirar as aspas em volta de um tipo, das quais o Python não precisa mais.
- **O plano não tem mais número de versão.** O projeto deve terminar abaixo da v1.0. O arquivo agora é `docs/plan.md`, então o endereço dele no site também mudou. A primeira migration ainda cita o arquivo antigo no texto, já que uma migration que está na `main` nunca muda.
