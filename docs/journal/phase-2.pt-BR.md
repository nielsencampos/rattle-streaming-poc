# Diário da Fase 2: o codec do Kafka

[English](phase-2.md) · **Português (Brasil)** · [Español (Latinoamérica)](phase-2.es-419.md)

O que foi tentado, o que travou, como se resolveu e quanto tempo levou. Um assistente de IA faz o trabalho, no mini PC do mantenedor, onde o compilador do Rattle foi feito na Fase 0. Então os tempos são dessa máquina. As linhas e os tempos de cada módulo estão nas [métricas](../metrics.pt-BR.md).

## Antes do primeiro pull request

23/12/2026. As verificações vieram primeiro, sem mudar nada no projeto.

- **O compilador é o da Fase 0.** O SHA-256 dele continua `f33002fb…5747e0`, e `~/rattle` está no commit fixado, sem nenhuma mudança.
- **Faltava o Bazel.** O mini PC fez o compilador com o Cargo, como o bootstrap faz, e a Fase 0 provou o `here` no contêiner. Então o mini PC nunca teve Bazel. Com a aprovação do mantenedor, o Bazel 9.3.1 oficial, a versão de `rattle/.bazelversion`, foi para `~/.local/bin`, conferido pelo SHA-256 do release.
- **A primeira prova do `here` aqui levou 5 min 41 s,** com o cache vazio. Quase tudo foi a biblioteca: só o teorema da `core` levou uns 4 minutos. A prova do `here` em si leva segundos. O Bazel baixou o Rust que o Rattle fixa, uns 800 MB, e não compilou nada com ele: as regras usam o compilador de `~/rattle` como ele está.
- **Faltava o Python do projeto.** O `.python-version` pede o 3.13.18, e o uv desta máquina, 0.12.23, não conhece essa versão. O CI usa o uv 0.14.0. As verificações locais rodaram com o Python 3.13.16, que o `pyproject.toml` aceita, e o CI verifica com o 3.13.18.

## Pull request 1: um comando para as provas

23/12/2026.

**O que foi feito.** `scripts/check_rattle.sh` prova tudo o que há em `rattle/` e escreve o resumo para colar em um pull request. Antes do Bazel, ele confere se o compilador e o commit do Rattle são os fixados. `scripts/scan_rattle.py` procura o que uma prova pronta não pode ter: um buraco, um axioma, `sorry`, ou uma prova pulada. Ele não precisa do compilador, então o CI também o roda. As duas skills de revisão agora sabem o que procurar no Rattle.

**O que travou, e como se resolveu.**

- **Com o cache, o resumo não dizia nada.** O primeiro resumo não tinha a linha do Bazel, e o script falhava sem mensagem. O Bazel escreve `1 process` quando nada rodou, e o script procurava `processes`. Agora o resumo diz quantas ações rodaram, e que o Bazel reaproveita o resultado de uma ação cujas entradas não mudaram.
- **Os tipos dos alvos têm outros nomes.** Um `rattle_binary` é uma `_binary rule` para o `bazel query`, e cada crate também cria alvos `.dev` e `.tests`. A lista de alvos do resumo deixa esses dois de fora.

**Quebrado de propósito.** O `here` foi mudado para sair com 0 com qualquer resposta. O script falhou em 2 segundos, com o erro da prova, e o arquivo voltou a ser o que era.
