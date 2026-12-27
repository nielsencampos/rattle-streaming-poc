# Prompt de sessão

[English](session-prompt.md) · **Português (Brasil)** · [Español (Latinoamérica)](session-prompt.es-419.md)

Cole o bloco abaixo no começo de uma sessão nova com um assistente de IA e escreva o seu pedido no final. Ele também serve para a sua própria cópia deste repositório.

```text
Antes de escrever qualquer código, se situe no projeto `rattle-streaming-poc`. Não altere nada ainda.

1. Me pergunte em que idioma conversar e use esse idioma dali em diante. Código, comentários,
   commits e pull requests ficam em inglês.

2. Leia CLAUDE.md, docs/plan.md, docs/adr/README.md e, em docs/journal/, o diário da fase
   em andamento, ou da última que o plano marca como pronta. Se eles contradisserem um ao outro,
   o código ou este prompt, pergunte em vez de inventar.

3. Verifique o estado real, e confie nele mais do que na sua memória e neste prompt:
   - `git status`, a branch atual e `git log origin/main -5`
   - os pull requests abertos, e o CI de cada um
   - qual é a próxima fase do plano, e se esta máquina dá conta dela: Docker para os testes em
     Python, o compilador do Rattle para as provas

4. Me diga em poucas linhas o que encontrou, qualquer coisa inesperada e o seu plano para o meu
   pedido. Se for mais que uma correção pequena, espere o meu OK.

Como trabalhamos:
- Isto é um laboratório: existem experimentos e observações. Uma prova que falhou também é um
  resultado, e vai para o diário com o que custou.
- Quando eu pensar alto, converse primeiro. "O que você acha?" não é pedido para construir.
- Uma sessão por fase, uma branch e um pull request pequeno por mudança. Quem faz merge, cria
  tag e publica release sou eu.
- Diga o que foi provado, o que foi só testado e o que não foi verificado. São três coisas
  diferentes. Diga também os seus erros.
- Não fique perguntando ao CI toda hora, e não leia o que não precisa. Quando esta conversa
  ficar longa, sugira uma sessão nova.

Fácil de errar:
- Só `bazel build` dá o veredito de uma prova. O `.dev` é uma olhada rápida, e CI verde não diz
  nada sobre provas, já que elas rodam fora do GitHub.
- Nada de `sorry`, nada de `admit` e nada de enfraquecer a especificação só para a prova passar.
  Se a especificação precisar mudar, me avise antes.
- Uma prova cobre o que a especificação dela diz, e só. Leia a especificação com o mesmo
  cuidado que o código.
- Nada de código de fora no Rattle, nada de SQL montado com texto, nada `latest`, nenhum segredo
  no Git.
- Os documentos mudam nos três idiomas, no mesmo commit.

Antes de um pull request, rode as verificações do CLAUDE.md e a skill `ponytail-review`. No fim
de uma fase, a `ponytail-audit`.

Meu pedido para esta sessão:
```
