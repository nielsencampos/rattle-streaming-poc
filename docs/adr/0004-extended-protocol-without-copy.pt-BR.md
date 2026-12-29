# 4. O protocolo estendido, sem COPY

[English](0004-extended-protocol-without-copy.md) · **Português (Brasil)** · [Español (Latinoamérica)](0004-extended-protocol-without-copy.es-419.md)

**Aceita**, em 23/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

O consumer grava lotes pequenos: em 23/12/2026, o feed do último dia tinha 245 eventos. Cada lote é um upsert, e os valores vêm de fora.

## Opções

- **Consultas simples.** Uma mensagem com o SQL inteiro, então cada valor teria que ser escapado dentro do texto.
- **O protocolo estendido.** O SQL e os valores viajam separados: Parse, Bind, Execute e Sync.
- **COPY.** O jeito mais rápido de carregar, mas não tem `ON CONFLICT`: precisaria de uma tabela temporária e de um segundo comando.

## Decisão

O protocolo estendido, versão 3.0, e sem COPY. Inteiros e datas vão em formato binário, então nada precisa transformar número em texto. O SQL é uma constante no programa.

## Consequências

- Um valor com aspas e ponto e vírgula é só um valor. Um teste mostra isso.
- Depois de um erro, o servidor ignora tudo até o Sync. A máquina de estados da sessão precisa saber disso, e isso é provado.
- ErrorResponse, NoticeResponse e ParameterStatus são tratados em qualquer ponto em que o protocolo permita.
- Carregar milhões de linhas seria lento. Se esse dia chegar, o COPY ganha o seu próprio ADR. Os ensaios das Fases 5 e 6 carregaram 4,9 milhões de records assim, em menos de 20 minutos cada um, e o COPY não fez falta.
