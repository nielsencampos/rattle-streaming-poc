# 73. Nada que roda muda na Fase 7

[English](0073-nothing-that-runs-changes.md) · **Português (Brasil)** · [Español (Latinoamérica)](0073-nothing-that-runs-changes.es-419.md)

**Aceita**, em 29/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

A Fase 7 mede os três consumers e conta a história do projeto. Os dois ensaios passaram, as imagens são públicas, e a auditoria do fim da Fase 6 não achou nada nos consumers nem nos servidores que precise mudar. Qualquer mudança agora pediria imagens novas, provas novas ou outro ensaio.

Mas o plano ainda pedia código novo: um comando para as nove execuções, um notebook com a API da USGS, a leitura e a decodificação medidas à parte, e um artigo em LaTeX. Também pedia um PostgreSQL novo em cada ciclo.

## Opções

- **Mudar só os scripts e os notebooks.** Os programas ficariam iguais, mas cada mudança precisa dos seus testes e das suas revisões.
- **Não mudar nada que roda,** e tirar do plano o que precisa de código novo.

## Decisão

**A segunda.** Código, testes e imagens ficam como estão na `v0.4.0`. Se uma revisão achar um defeito neles, ele vai para o diário e para o mantenedor, e não é corrigido. Fora dos textos, só duas coisas podem mudar: o número da versão, em `pyproject.toml` e `uv.lock`, e as palavras em que as conferências dos textos erram, em `scripts/text_check.toml` e, para o codespell, em `pyproject.toml`. Desde 29/12/2026, o menu do site também pode mudar, por decisão do mantenedor, para que o relatório e o artigo tenham um lugar nele. Por outra decisão do mesmo dia, há um notebook novo, `notebooks/measurements-phase-7.ipynb`. Ele só lê os números brutos e as tabelas que as nove execuções deixaram, e faz os gráficos do artigo.

**As nove execuções usam um só PostgreSQL,** com um banco e nove `schemas`, para que o SQL possa comparar as suas linhas. Também usam um só Kafka, com o tópico preenchido uma vez. O `scripts/rehearse.py` faz um ciclo, sempre na mesma ordem, e cria um PostgreSQL novo a cada vez. Então um programa curto, fora do repositório, usa as funções dele como estão, e o relatório mostra o seu texto.

**Só as imagens públicas rodam,** pelos seus digests. Todas são baixadas antes da primeira execução.

**Os servidores MCP não são medidos de novo.** O relatório mostra os resultados do ensaio da Fase 6, que passou.

**Fora do plano:** o notebook com a API da USGS, a leitura e a decodificação medidas à parte, e o LaTeX com o seu PDF. O artigo é um arquivo Markdown.

## Consequências

- Os números são das mesmas imagens que qualquer pessoa pode baixar.
- Só a primeira das nove execuções, `go_1`, tem um PostgreSQL novo. Nos dois ensaios, a primeira execução em um PostgreSQL novo escreveu o dobro no disco. Com um PostgreSQL novo em cada ciclo, cada programa teria sido o primeiro uma vez. O relatório mostra os três números de cada programa, com este aviso.
- Se só o `go_1` escrever o dobro, isso aponta para o PostgreSQL novo, ou para como as suas gravações são contadas, e não para o programa. Não diz a causa. **Respondido em 29/12/2026:** está principalmente na conta ([diário](../journal/phase-7.pt-BR.md#as-nove-execuções)).
- Os defeitos que a Fase 6 [deixou como estão](../journal/phase-6.pt-BR.md#o-fim-da-fase) continuam lá.
- Ninguém confere as tabelas com a API da USGS, e ninguém sabe quanto do tempo é leitura e decodificação. O relatório diz as duas coisas.
- A demora maior de um lote do Rattle, uma [pergunta da Fase 5](../journal/phase-5.pt-BR.md#perguntas-para-a-fase-7), fica com uma suspeita e nenhuma medida.
- O programa curto não tem testes próprios no CI. Ele roda primeiro com uma carga pequena.
