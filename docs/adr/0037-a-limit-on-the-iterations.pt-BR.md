# 37. Um limite para as iterações, e a chave feita uma vez

[English](0037-a-limit-on-the-iterations.md) · **Português (Brasil)** · [Español (Latinoamérica)](0037-a-limit-on-the-iterations.es-419.md)

**Aceita**, em 25/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

O SCRAM repete um cálculo sobre a senha, e assim adivinhar a senha custa mais. O servidor diz quantas vezes: 4.096 por padrão, e de 1 a 2.147.483.647. Nada no cálculo olha o relógio ou ouve o SIGTERM, então um servidor falso poderia prender o cliente por uns 40 minutos nesta máquina.

Um número pequeno também é um risco. Um servidor falso recebe a prova que o cliente envia, e depois pode testar senhas contra ela no próprio computador. Com 1 iteração, cada tentativa não custa quase nada.

Um protótipo em Rattle, com os mesmos resultados do Python, nesta máquina. A mediana de 9 execuções, ou de 3 a partir de 100.000, do programa inteiro:

| Iterações | A chave feita uma vez | A chave refeita a cada vez |
|---|---|---|
| 4.096 | 4,6 ms | 9,7 ms |
| 100.000 | 107 ms | 216 ms |
| 1.000.000 | 1.079 ms | Não medido |

## Opções

Para o número:

- **Sem limite.**
- **Só um máximo.**
- **Um mínimo e um máximo.**
- **Olhar o relógio durante o cálculo.** Mantém o tempo limite do `open`, mas o cálculo deixa de ser código puro.

Para a chave:

- **Refazer a cada vez.** O código fica mais perto do texto do padrão, e leva o dobro do tempo.
- **Fazer uma vez, e guardar o resultado enquanto o cálculo dura.**

## Decisão

**De 4.096 a 100.000.** Qualquer outro número é um erro que o informa, e nenhuma prova é enviada. O 4.096 é o menor número que a RFC 7677 recomenda.

**A chave é feita uma vez.** Os dois resultados dela ficam só na memória, durante o cálculo, e nunca vão para um arquivo. A prova tem de mostrar que isso dá o mesmo que o texto do padrão.

## Consequências

- Um servidor configurado abaixo de 4.096 ou acima de 100.000 é recusado, mesmo um honesto. O administrador dele muda o `scram_iterations` e define a senha de novo.
- O `open` pode terminar depois do seu tempo limite, pelo tempo do cálculo: aqui, uns 0,1 s no máximo, e mais em um computador mais lento.
- A memória não é limpa depois, e nada é afirmado sobre ela.
