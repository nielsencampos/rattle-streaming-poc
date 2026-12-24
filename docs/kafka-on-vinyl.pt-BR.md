# Kafka em um disco de vinil

[English](kafka-on-vinyl.md) · **Português (Brasil)** · [Español (Latinoamérica)](kafka-on-vinyl.es-419.md)

Para quem nunca trabalhou com TI. É assim que o mantenedor deste projeto explica o Kafka.

## Lado A: como funciona

**O problema.** Imagine uma banda que nunca para de tocar e um monte de gente que quer ouvir. Uns chegam atrasados, outros saem para almoçar, outros querem ouvir de novo. A banda não pode parar e repetir para cada um. A solução é gravar: ela toca uma vez, e cada pessoa ouve no seu tempo.

**A agulha que grava.** Pense em um disco virgem e uma agulha abrindo o sulco. Ela só escreve na ponta, nunca volta e nunca apaga. Se a banda errou uma nota, não dá para raspar o disco: ela toca a parte certa mais adiante. Quem grava se chama *producer*.

**A agulha que ouve.** É a da vitrola. Ela pode começar do início, pousar direto na faixa 2 ou ir para o fim e esperar a próxima música. Só não pode passar da agulha que grava, porque ali ainda não existe som. Quem ouve se chama *consumer*.

**Onde pousar a agulha na primeira vez?** Quem chega sem saber onde parou precisa escolher:

- **Do começo do disco.** Você ouve tudo o que continua gravado, desde a primeira música, até alcançar a banda. Demora mais, mas não perde nada do que está lá. No Kafka, isso se chama *earliest*, "o mais antigo".
- **Do ponto em que a banda está agora.** Você ignora o que já tocou e ouve só o que vier dali em diante. É como ligar o rádio no meio do programa. No Kafka, isso se chama *latest*, "o mais recente".

Nenhum dos dois é o certo: depende do que você quer. Para montar a coleção completa, *earliest*. Para saber só o que está acontecendo agora, *latest*.

**Ouvir não gasta o disco.** Dez vitrolas podem tocar o mesmo vinil, cada uma em um ponto. Uma pode estar na primeira faixa e outra quase no fim, e nenhuma atrapalha a outra. A banda nem sabe quantas são.

**Estar atrasado é normal.** A distância entre as duas agulhas é o atraso. Se quem ouve parou uma hora, continua de onde estava e vai alcançando. Nada se perdeu: estava gravado.

**O disco não é infinito.** Quando é hora de abrir espaço, o começo é descartado para caber música nova. Quem demorou demais perdeu aquela parte. Por isso se decide antes quanto tempo guardar.

**Quando um disco só não basta.** Se a banda toca rápido demais, gravam-se vários discos ao mesmo tempo, e várias pessoas dividem a escuta. O preço é a ordem: dentro de cada disco ela é certa, mas entre um disco e outro, não.

## Lado B: e se faltar luz?

**O bilhete.** Cada ouvinte tem um papel ao lado da vitrola: "parei aqui". Quando a luz volta, basta pousar a agulha naquele ponto. O bilhete é de quem ouve, e não do disco.

Quem tem bilhete não precisa escolher entre *earliest* e *latest*: continua de onde parou. A exceção é o bilhete velho demais, que aponta para um pedaço já descartado. Aí é preciso escolher de novo.

**O perigo.** Imagine que você copia cada música para um caderno. São duas tarefas: copiar e atualizar o bilhete. E a luz pode acabar bem no meio:

- Se você **atualizou o bilhete antes** de copiar, vai continuar da música seguinte. Aquela **se perdeu**.
- Se você **copiou antes** de atualizar o bilhete, vai copiar a mesma de novo. Ela ficou **repetida**.

**A saída.** Escreva o bilhete na mesma página da música, e só considere a página pronta quando os dois estiverem lá. Se a luz acabar antes, a página é jogada fora inteira e você refaz. Ou os dois, ou nenhum.

## Faixa bônus: este projeto

A música aqui são os terremotos do mundo. Uma agulha grava cada um que a USGS, o serviço geológico dos Estados Unidos, publica. A outra vai ouvir e copiar para um arquivo organizado, o banco de dados, com o bilhete na mesma página. O nosso disco não descarta nada: os terremotos são poucos, e cabem todos.

Às vezes a USGS revê um terremoto: a magnitude era 5,1 e virou 5,3. Como não dá para raspar o disco, a versão corrigida é gravada mais adiante, e quem ouve vai atualizar a sua cópia.

E tem uma novidade: a agulha que ouve está sendo construída com uma **prova matemática** de partes do que ela faz. Não é "testamos e parece bom". É uma garantia, conferida por uma máquina, de que essas partes seguem as regras escritas.

## O encarte: os nomes de verdade

| No vinil | No Kafka |
|---|---|
| O disco | partição |
| Todos os discos da mesma banda | tópico |
| A loja que guarda os discos | broker |
| A agulha que grava | producer |
| A agulha que ouve | consumer |
| O ponto do sulco | offset |
| Começar da primeira música que ainda existe | earliest |
| Começar de onde a banda está agora | latest |
| A distância entre as agulhas | lag |
| O tempo que o disco fica guardado | retenção |
| O bilhete "parei aqui" | offset confirmado |

A [arquitetura](architecture.pt-BR.md) mostra como essas partes se encaixam neste projeto.
