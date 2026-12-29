# 9. Um site feito dos textos, onde eles estão

[English](0009-a-site-made-from-the-texts-where-they-are.md) · **Português (Brasil)** · [Español (Latinoamérica)](0009-a-site-made-from-the-texts-where-they-are.es-419.md)

**Aceita**, em 23/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

Os textos se leem bem no GitHub, mas lá não há menu nem busca, e o diário é difícil de achar. Um site dá tudo isso. Ele também pode trazer uma segunda cópia de cada texto, e um dia as duas discordam.

## Opções

- **Não ter site.** Nada para manter, e o diário continua escondido em uma pasta.
- **Outro gerador**, como o Docusaurus ou o Hugo. O primeiro quer cada idioma na sua pasta. O segundo deixa o visual por nossa conta.
- **Starlight.** Feito para documentação: o menu, a busca, os idiomas e o tema escuro vêm prontos. Quer um título no formato dele e uma pasta por idioma, e traz uns 300 pacotes do npm.

Quando publicar era a outra pergunta: a cada versão, como faz o Dummy User Manager, ou a cada merge.

## Decisão

Starlight, a partir do site do Dummy User Manager, com a versão mais nova de cada pacote nesta data, sempre exata.

Os textos ficam onde estão e não são copiados para o Git. Um script, [`site/prepare.mjs`](../../site/prepare.mjs), monta as páginas durante o build, e o Git as ignora. Um texto não tem nada que só o site entenda.

O site é publicado a cada merge na `main`, depois que todas as checagens passaram. O Dummy User Manager é um programa que as pessoas instalam, então o site dele descreve a versão que elas conseguem baixar. Aqui, naquela data, não havia o que instalar nem versão: o que importa é a história, e ela muda a cada pull request.

## Consequências

- Uma página nova em `docs/` aparece no site sozinha, e um erro de digitação corrigido também.
- O site pode descrever algo que não está em nenhuma versão. A página inicial diz o que existe e o que não existe, e alguém precisa atualizá-la no fim de cada fase.
- O Node e os seus pacotes entram no projeto. As versões são exatas, e eles só montam o site. Ainda assim, cada um é código de outra pessoa rodando no nosso CI.
- O job que monta o site só pode ler o repositório. Só o que publica pode escrever no GitHub Pages, e ele não roda nenhum desses pacotes.
- Cada pull request monta o site, segue os links e desenha os diagramas em um navegador. O GitHub os desenha com a versão dele do Mermaid, que pode ser diferente.
- O script é nosso: se o Starlight mudar o jeito de ler uma página, quem conserta somos nós.
