# Diário da Fase 7: entrega

[English](phase-7.md) · **Português (Brasil)** · [Español (Latinoamérica)](phase-7.es-419.md)

O que foi tentado, o que travou e como foi resolvido. Esta fase ainda não está aberta: só o site foi adiantado, para que o diário possa ser lido enquanto o trabalho anda.

## O site

23/12/2026. Quem faz o trabalho é um assistente de IA.

**O que foi tentado.** O site do Dummy User Manager, só com o que serve aqui, e depois a versão mais nova de cada pacote. Os textos ficam onde estão, e um script monta as páginas ([decisão 9](../adr/0009-a-site-made-from-the-texts-where-they-are.pt-BR.md)).

**O que funcionou de primeira.** Todas as páginas foram montadas e os 18 diagramas foram desenhados, sem mudar nenhum texto.

**O que travou e como foi resolvido.**

- **Um contorno preto em uma página escura.** A cobra perdia a forma, e os riscos do chocalho sumiam. No tema escuro, ela agora tem uma linha branca fina em volta.
- **Duas regras que não cabiam juntas.** A checagem do site tinha que ficar em `scripts/`, e nada em `python/` podia mudar. Mas os testes, a cobertura deles e a lista de pacotes ficam em `python/`. O mantenedor escolheu uma exceção pequena, só para as ferramentas.
- **A cobertura não via linhas que tinham rodado.** O Playwright alterna entre tarefas do jeito dele (greenlets), e a ferramenta que conta as linhas se perdia. Uma configuração avisa que eles existem.
- **Seis falhas de segurança conhecidas.** Todas vinham da `domutils`, que um pacote ainda pede em uma versão antiga. Forçar uma `css-select` mais nova, que usa a corrigida, resolveu todas.

**O que é diferente do Dummy User Manager.** O menu tem o diário perto do topo, uma página sem lugar próprio vai para "Mais", e os avisos do GitHub viram caixas. O site vai ao ar a cada merge, e não a cada versão.
