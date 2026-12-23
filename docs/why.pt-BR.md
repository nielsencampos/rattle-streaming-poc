# Por que este projeto

[English](why.md) · **Português (Brasil)** · [Español (Latinoamérica)](why.es-419.md)

Esta página é uma opinião: a aposta por trás do projeto, e não um resultado dele.

## A aposta

As linguagens de hoje foram feitas para pessoas escreverem e lerem. Quando é uma IA que escreve quase tudo, a pergunta muda. Deixa de ser "isto é fácil de escrever?" e vira "como eu confio no que foi escrito?". Um agente escreve mil linhas mais rápido do que uma pessoa revisa dez.

Uma linguagem com contratos e provas tem uma resposta. O contrato diz o que precisa acontecer, a IA escreve o código e a prova, e o compilador recusa uma prova que não se sustenta. A pessoa revisa a intenção, e não cada linha.

Isso também é bom para quem escreve código. Um contrato é uma especificação que não envelhece em silêncio, já que o código precisa concordar com ela a cada compilação.

## Por que o Rattle

O Rattle põe o código, o contrato e a prova na mesma linguagem e leva a prova até o executável. Ele é uma prévia de pesquisa, sem manutenção, e pode nunca virar um produto. A aposta é na ideia, e não nesta linguagem. Se a ideia chegar ao Rust, ao Python ou a uma linguagem que ainda não existe, saber escrever um contrato vai continuar sendo útil.

## O que pode mostrar que a aposta está errada

- **O contrato pode estar errado.** Uma prova diz que o código faz o que o contrato diz, e não que o contrato é o que a gente queria. Alguém ainda precisa ler.
- **O mundo fica do lado de fora.** Nenhuma prova cobre a rede, o disco, o Kafka ou o PostgreSQL. Ela cobre o que o nosso código faz com o que eles respondem.
- **O custo pode ser alto demais.** Construir o compilador leva horas, e uma prova pode ser bem maior que o código. Este projeto mede os dois.

Isto aqui é um laboratório. Não tem certo nem errado, tem experimento e observação. Por isso, o projeto não tenta mostrar que a aposta está certa. Ele constrói algo real, com um fluxo de dados reais, e registra o que as provas deram e quanto custaram. O [diário](journal/phase-0.pt-BR.md) conta a história de cada fase, e o [plano](plan-1.0.pt-BR.md) diz o que as provas vão e não vão dizer.

## O lema

> Em TI nada é impossível, só é demorado e com mais gambiarras.

Gambiarra, na definição formal de quem mantém o projeto, é "um artifício técnico de desvio". Aqui, cada uma que importa vira uma [decisão](adr/README.pt-BR.md), com o motivo e o preço. Daí em diante, ela é uma decisão arquitetural documentada, sob restrições conhecidas.
