# 25. Como uma conexão abre, falha e fecha

[English](0025-how-a-connection-opens-and-closes.md) · **Português (Brasil)** · [Español (Latinoamérica)](0025-how-a-connection-opens-and-closes.es-419.md)

**Aceita**, em 24/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

"Não conectou" esconde causas diferentes. Ninguém escuta na porta, alguém escuta e não responde, ou, como a porta do Docker faz enquanto o Kafka reinicia, alguém aceita a conexão e a derruba. Quem lê o erro precisa saber qual delas foi.

Há também um caso em que o Linux diz que está tudo bem e não há nenhum servidor lá. Quando um cliente conecta em uma porta do próprio computador, e o Linux dá ao cliente essa mesma porta, o socket fica conectado a ele mesmo. O Linux só faz isso com as portas que dá aos clientes, de 32768 a 60999 nesta máquina, então não com a 9092. Em uma porta dessa faixa onde ninguém escuta, isso levou de 279 a 20.675 tentativas.

A [decisão 21](0021-how-long-to-wait-and-when-to-stop.pt-BR.md) e a [decisão 24](0024-how-the-bytes-of-a-message-move.pt-BR.md) dizem o que tentar de novo, mas não tudo que pode acontecer antes do primeiro record.

## Opções

- **O erro:** um só para qualquer conexão perdida; ou um que diz em que passo foi.
- **Um socket conectado a ele mesmo:** não fazer nada, e falar sozinho até o limite de tempo; fechar do jeito normal, o que deixa a porta ocupada por um minuto; ou fechar com um `RST`.
- **O descritor:** fechado por quem chama, como o texto da função pede; ou por um tipo que não dá para esquecer.

## Decisão

**Cada erro diz o seu passo:** enquanto conectava, com o erro do Linux ou o fim do limite de tempo, ou depois de conectar, com o número da API do pedido que estava em andamento. Os eventos do pull request 5 levam o mesmo.

**Para conectar**, o cliente chama `connect` uma vez, em um socket que nunca espera. O Linux pode responder que já conectou, que está em andamento, ou `EINTR` (4), e nesse caso ele continua sozinho. As três respostas levam à mesma espera com `poll`, de até 10 segundos, e depois ao `SO_ERROR`, que diz como terminou. O `connect` nunca é chamado de novo no mesmo socket.

**Um socket conectado a ele mesmo** é achado pelo próprio endereço, que é igual ao endereço em que ele conectou. O cliente o fecha com `SO_LINGER` ligado e 0 segundos, então o Linux libera a porta na hora e o Kafka pode usá-la. Depois o cliente conecta de novo, como em uma conexão perdida.

**A conexão é um tipo** que o Rattle não deixa o programa esquecer nem usar duas vezes. Um pedido recebe a conexão, e só a devolve se tudo deu certo. Depois de qualquer erro o socket já está fechado, uma vez.

**Mais dois erros do Linux são uma conexão perdida**, além dos da decisão 24: `ENFILE` (23), acabaram os arquivos do computador inteiro, e `EADDRNOTAVAIL` (99), não há porta livre para o cliente. Os dois podem passar, e nenhum é nosso. `EMFILE` (24), arquivos demais neste programa, para o cliente, porque isso seria um vazamento nosso.

**As primeiras perguntas**, nesta ordem:

1. ApiVersions. O cliente só segue se o broker aceita as quatro versões que ele usa. Se não, o erro diz a API, a versão que o cliente queria e as que o broker aceita.
2. Metadata, com os códigos de erro antes da regra do líder ([decisão 22](0022-where-the-client-connects-and-starts.pt-BR.md)).
3. ListOffsets, para o começo do log, se o usuário escolheu isso. Depois do erro 1, ele pergunta o começo e depois o fim.

**Quando o broker não conhece a versão do próprio ApiVersions**, ele responde o erro 35 no formato da versão 0. Um segundo decoder lê essa resposta. O Kafka, da versão 2.4 em diante, põe as versões ali. Um mais antigo manda uma lista vazia, e então o erro diz que o broker não informou nenhuma versão.

**Uma partição que o Metadata não lista**, em um tópico que existe, é como o erro 3: tentada de novo por até 60 segundos. Um tópico que está crescendo pode não ter essa partição na lista ainda.

**Um offset negativo sem erro** para o cliente. O mesmo vale para qualquer resposta sobre algo que não foi pedido.

**A porta 0** é recusada nas configurações, antes de qualquer conexão, porque nenhum servidor pode usá-la.

**O nome do cliente** é sempre `tremor`. É o que aparece nos logs e nas cotas do Kafka.

## Consequências

- Basta ler o erro para saber onde olhar: uma conexão recusada, uma máquina em silêncio, ou um Kafka que não terminou de subir.
- Há um decoder a mais, para uma resposta de 16 bytes.
- Um broker mais antigo é recusado na primeira pergunta, e não mais tarde por uma conexão fechada.
- `EADDRNOTAVAIL` e `ENFILE` podem vir de outro programa com defeito. O cliente então tenta para sempre, e cada tentativa é avisada.
- O que o Linux faz com o `SO_LINGER`, e que o `close` libera o descritor também quando dá erro, não está provado.
