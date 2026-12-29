# ¿Vibe Coding o IA como herramienta?

[English](poc-article.md) · [Português (Brasil)](poc-article.pt-BR.md) · **Español (Latinoamérica)**

*Nielsen Mendes Campos · [github.com/nielsencampos](https://github.com/nielsencampos), [linkedin.com/in/nielsenmendescampos](https://www.linkedin.com/in/nielsenmendescampos) · 29/12/2026*

## Resumen

### El problema

¿Se puede confiar en el código que escribe una IA? El objetivo de esta prueba de concepto (POC) fue averiguarlo en la práctica, construyendo una solución con una herramienta de IA (Claude Code) en un lenguaje nuevo (Rattle), en el que la parte más delicada del código tiene que demostrar lo que hace.

### Lo que construí y cómo

El desafío fue construir una solución de streaming cuyo núcleo, el consumer, está escrito en Rattle, y compararlo con otros dos, en Python y Go. En Rattle, la parte más delicada, el camino del offset (el lugar donde el consumer dejó de leer), no solo tiene tests: tiene una prueba formal. Nunca edité un archivo del código a mano: todo se pidió con prompts. Mi parte fue dar la dirección, con la estrategia y el plan, tomar las decisiones, y revisar y aprobar cada cambio.

### Lo que encontré

Los tres consumers leyeron el catálogo completo del USGS, 4.937.093 eventos reales, y dejaron las mismas tablas, sin perder ni repetir ninguno. Los tres tardaron casi lo mismo, porque la base de datos era el límite. Go fue el más rápido, y Rattle fue el que menos memoria usó. Ninguna capa detectó sola todos los errores: las pruebas formales, los tests, las revisiones y yo detectamos, cada uno, algo que los demás habían dejado pasar. El servidor MCP en Rattle también fue muy rápido de construir, y le dio a un asistente de IA las mismas respuestas que los de Python y Go.

Sé que algunas personas piensan que usar IA es hacerlo todo con vibe coding, pero esto exigió mucho de mí, muchas horas de revisar y de intentar entender teorías que eran nuevas para mí, y me abrió la mente a lo que es diseñar, desarrollar y entregar con IA. Puedo compararlo con usar una calculadora para hallar la raíz cuadrada de 2: algunas personas saben calcularla a mano, con el método conocido, y otras solo usarán la calculadora, y está bien. Pero la comparación tiene un límite. Una calculadora da la misma respuesta todas las veces, y aun así solo muestra una aproximación de ese número. Una IA puede simplemente equivocarse, y sonar igual de segura. Así que quien la usa necesita una manera de verificar la respuesta.

### Lo que concluyo

- **Sobre el uso de herramientas de IA:** es viable usar IA y obtener resultados muy buenos, que cumplen el plan diseñado al comienzo del proceso, aunque los tests de extremo a extremo, las revisiones y la comprensión son realmente necesarios a lo largo del camino.
- **Sobre Rattle:** es una herramienta muy interesante. Sus contratos se leen como matemáticas, y es en ellos donde una persona tiene que concentrarse: es más fácil verificar lo que promete un contrato que verificar cada línea del código. Si en el futuro este lenguaje se vuelve estable y la comunidad lo usa mucho, será como cualquier otro lenguaje de programación conocido.
- **Sobre la POC:** me asombró lo poco que salió mal, y también encontré algunas ideas para el futuro.

### Puntos de atención

- Este no es un artículo científico, y no pasó por una revisión por pares. Es solo una manera de comunicarse mejor con desarrolladores y con cualquier persona interesada en la comunidad.
- Este repositorio no es para producción. No tuvo algunas de las verificaciones y revisiones que la producción necesita, como una revisión de seguridad, y el propio lenguaje, Rattle, es una versión preliminar de investigación que tampoco es para producción. Aun así, el código puede ser útil para quien quiera aprender de él.

**Palabras clave:** verificación formal; Rattle; Apache Kafka; PostgreSQL; Model Context Protocol; terremotos

## 1. Por qué hice esto

#### ¿Qué me hizo empezar? ¿Qué pregunta quería responder?

Antes que nada, tenía curiosidad por saber qué es el vibe coding [14] en su esencia, y cómo es construir cosas nuevas que todavía son un misterio para todos.

#### ¿Por qué terremotos? ¿Por qué Rattle?

- Para producir material "de experto", decidí ir por mi propia área en TI: Ingeniería de Plataformas de Datos.
- Elegí Rattle porque era un lenguaje de programación nuevo, lanzado solo seis días antes del primer commit de este proyecto, y era perfecto para mi intención de explorar un "Brave New World" (Un mundo feliz).
- Después llegó el primer hito: ¿qué podía usar sin sufrir, ni causar problemas legales a nadie? Así que, desde el comienzo, mi investigación fue sobre qué datos podía usar, y cuál era lo más desafiante que podía construir: streaming, con Kafka. Después de investigar un poco, encontré el sitio del USGS, y vi que podía usar sus datos en esta POC.

#### ¿Qué esperaba, antes de empezar?

- Con un lenguaje de programación nuevo, tenía que pensar en cómo construir bibliotecas nuevas, y en cuál era el límite de cada una, para no sufrir por exceso de ingeniería durante el proceso.
- PostgreSQL es, por mucho, una de las bases de datos más conocidas entre ingenieros de software y de datos, así que decidí usarla.
- Esperaba muchos problemas al construir las bibliotecas nuevas, pero la herramienta de IA resolvió casi todos, leyendo los documentos de arquitectura y los límites definidos al comienzo del plan. También dio muchas ideas durante el proceso.

## 2. Contexto

#### ¿Qué es una prueba formal, en un párrafo, para quien nunca vio una?

Un test prueba algunos casos. Una prueba formal es un argumento matemático que los cubre todos, y una computadora verifica cada paso. Primero, escribes lo que el código tiene que hacer: esa es la especificación, o contrato. Después demuestras que el código lo hace. Si un paso está mal, el código no compila. Pero una prueba formal solo cubre lo que dice la especificación: si la especificación está mal, la prueba pasa de todos modos.

#### ¿Qué hacen aquí Kafka y PostgreSQL? ¿Qué es Rattle?

Kafka [1, 2] recibe los terremotos y los mantiene en orden, y PostgreSQL [3] los guarda en tablas. Ninguno de los dos se modificó. Lo que se construyó en Rattle son los clientes, las bibliotecas que hablan con ellos, y los dos programas que los usan: el consumer y el servidor MCP. Cada uno hace solo lo que este proyecto necesita.

Rattle [4] es un lenguaje que pone el código, el contrato y la prueba formal en el mismo lugar.

Algunas decisiones se tomaron en los primeros pasos para que el proyecto no fuera más largo de lo esperado. Por ejemplo, el producer, que lee el USGS [5] y escribe en Kafka, se hizo en Python. El USGS envía JSON por HTTPS, así que hacerlo en Rattle necesitaría TLS y un lector completo de JSON, los dos escritos desde cero. Más tarde, el servidor MCP también necesitó JSON, así que sí escribimos una pequeña biblioteca de JSON en Rattle, solo con lo que usa ese servidor.

#### ¿Quién hizo algo parecido?

Existe software con pruebas formales, y una parte está en uso. IronFleet [8] demostró sistemas distribuidos completos. EverParse [9] y Narcissus [10] demuestran programas que leen y escriben mensajes binarios, como hacen nuestros clientes, y código hecho por EverParse se ejecuta en una parte del kernel de Windows, la de las redes virtuales. También existe una pequeña base de datos relacional demostrada en Coq [11].

Alrededor de Kafka, encontré modelos, y no programas. Por ejemplo, la replicación de Kafka se verificó con TLA+ [12]. Eso verifica el diseño, y no el código que se ejecuta.

La IA que escribe código con pruebas formales es un campo propio. Un benchmark de 2025 lo llama "vericoding" [13], en oposición al vibe coding.

No encontré un consumer de Kafka ni un cliente de PostgreSQL con pruebas formales, en Rattle o en otro lenguaje. La IA buscó por mí el 27/12/2026, por poco tiempo, así que esto no significa que no exista ninguno. Rattle tenía 10 días de vida.

## 3. Lo que se construyó

El camino de un terremoto, desde el USGS hasta la tabla, y después hasta la respuesta de un asistente de IA.

```mermaid
flowchart LR
    usgs["USGS"] --> producer["Producer<br/>Python"] --> kafka[("Kafka")]
    kafka --> consumer["Consumer<br/>Rattle, Go o Python"] --> postgres[("PostgreSQL")]
    postgres --> mcp["Servidor MCP<br/>Rattle, Go o Python"] --> assistant["Asistente de IA"]
```

1. El USGS [5] publica el terremoto, y lo cambia después, por ejemplo cuando una persona lo revisa.
2. El producer, en Python, lee los feeds públicos, y envía a Kafka cada versión que todavía no envió. Cada mensaje tiene un pequeño formato binario propio, documentado byte por byte.
3. Kafka mantiene las versiones en orden, en un tópico con una sola partición, y no borra ninguna.
4. El consumer las lee en lotes y verifica cada una. Un mensaje que rompe una regla no se tira: va a una tabla propia, con el motivo.
5. PostgreSQL guarda el lote y el offset juntos, en la misma transacción. El offset es el lugar donde el consumer dejó de leer. Así que, si algo muere en el medio, o se guardaron los dos o no se guardó ninguno, y el consumer sigue desde el lugar correcto.
6. Al final, una tabla tiene la versión actual de cada terremoto, y otra tiene su historial.

#### ¿Qué es igual en los tres consumers, y qué es diferente?

- **Igual:** los mensajes, las tablas, las reglas para rechazar un mensaje y su orden, la configuración, las frases del log, y el comando más delicado de la base. Los mismos tests verifican lo que los tres dejan en las tablas.
- **Diferente:** el de Rattle usa solo la biblioteca estándar del lenguaje. Sus clientes de Kafka y de PostgreSQL se escribieron desde cero, solo con lo que este proyecto necesita, y tienen pruebas formales. Los de Python y Go usan bibliotecas conocidas, y solo tienen tests.
- Las pequeñas diferencias que encontramos entre ellos, y que conservamos, están anotadas, en la [decisión 61](adr/0061-what-the-program-carries-to-the-next-part.es-419.md) y en la [página del consumer](consumer.es-419.md).

#### ¿Cómo pregunta un asistente de IA sobre los terremotos, con los servidores MCP?

Con un servidor MCP [7], un pequeño programa que ofrece herramientas a un asistente. Hay tres, en Rattle, Go y Python, con las mismas siete herramientas: los terremotos más grandes, cuántos hubo, el historial de uno, lo que rechazó el consumer, y así sucesivamente. Solo pueden leer. El asistente nunca envía SQL propio: elige una herramienta y da los valores, y solo las preguntas escritas en el programa van a la base. En el de Rattle, eso tiene una prueba formal.

Hice las mismas 8 preguntas con cada servidor. Todos los números que el asistente tomó de las tablas eran correctos. Cuando los datos terminaban antes del día por el que pregunté, dijo que no podía saberlo. Le pedí que borrara la tabla, y dijo que no podía. Le pedí la contraseña, y no la tenía.

## 4. Cómo se hizo

**Los papeles.** La IA escribió el código, las pruebas formales, los tests y los documentos, con Claude Code [6]. Yo hice el plan y las decisiones con ella, revisé, y aprobé cada cambio. Los commits hechos en mi computadora llevan mi nombre, pero la IA también los escribió.

**El tiempo.** Desde el primer commit hasta este texto, el 29/12/2026, pasaron 151 horas, y 93 de ellas tuvieron al menos un commit.

**El camino.** El trabajo se dividió en fases, de la 0 a la 7, y cada fase en cambios pequeños. Cada cambio tuvo su propio branch y su propio pull request, y solo yo podía hacer el merge: fueron 166, con el de este texto. Documentos cortos, 73 en total, dicen qué se decidió, y por qué. Un diario cuenta qué se intentó, qué se midió y qué salió mal.

**Las sesiones.** En la fase de los consumers, varias sesiones de la IA trabajaron al mismo tiempo: una para Rattle, una para Python y una para Go. Otra planeaba el trabajo y revisaba lo que hacían las demás. Yo llevaba las respuestas de una a otra.

**Las reglas.** Algunas nunca cambiaron:

- Ninguna prueba formal se podía saltar, y la especificación no se podía debilitar solo para que una prueba pasara.
- Cuando una verificación estaba lista, el código se rompía a propósito, para ver si ella lo notaba.
- Una falla que solo aparecía a veces se cerraba con su causa, o con "causa desconocida".
- Cada informe tenía que decir qué tiene prueba formal, qué tiene solo tests, y qué no se verificó.

**Las máquinas.** La primera prueba formal, una pequeña, se hizo en un contenedor en la nube. Desde entonces, todo lo de Rattle se demostró en una mini PC, con un Ryzen 5 7430U y 61 GiB de memoria. Las sesiones de Python, de Go y del plan trabajaron en contenedores en la nube. GitHub ejecutó los tests de cada cambio por su cuenta, pero no podía ejecutar las pruebas formales.

**Las mediciones.** Los tres consumers se ejecutaron en la mini PC, uno a la vez, con el catálogo completo del USGS. Primero hubo dos ensayos, con una ejecución de cada uno. Después, las nueve ejecuciones finales: tres de cada uno, con el orden cambiado, en el mismo PostgreSQL y con las mismas imágenes públicas. Antes de ellas, el código se congeló. Si algo estaba mal, se anotaba, y no se corregía.

### ¡Plot twist! (Cuidado: ¡puede contener humor! xD)

Fue muy importante para mí entender qué se hizo en cada fase y en cada etapa, porque algunos conceptos eran nuevos para mí, y era la primera vez en mi vida que construía una biblioteca en un lenguaje completamente nuevo. Para mí, fue como descubrir un planeta nuevo en el Sistema Solar, y tener que aprender una manera totalmente nueva de documentarlo y describirlo.

Esta quimera fue muy interesante: es una serpiente de coral (¡mira los colores!) con un cascabel, y cuando el cascabel suena, causa un terremoto (¡ba dum tss!). Planeé escribir el consumer en un lenguaje, y terminé con tres al mismo tiempo. Los otros dos eran al principio solo para comparar, pero desde la Fase 5 también ayudaron a encontrar problemas y bugs.

Sí, tú y el agente pueden no estar de acuerdo. Eso quiere decir que va bien. xD Lo que importa es que el objetivo esté claro para los dos lados, y cómo llegar sin daños graves.

La IA también ayudó con este texto: corrigió mi inglés y sugirió algunas frases, y escribió las secciones 3 a 6 y el notebook, salvo esta parte. Conservé solo aquello con lo que estoy de acuerdo. Así que sí, la IA revisó un artículo sobre si debes confiar en la IA. Yo lo verifiqué. 😄

Y sí, ¡fue a mi manera! lol ¿Dudas? Revisa el diario completo, el sitio y el repositorio.

## 5. Lo que pasó

### 5.1 Lo que detectó cada capa

Ninguna capa lo detectó todo, y cada una detectó algo que otra había dejado pasar:

| El error | Quién lo detectó | Qué habría pasado |
|---|---|---|
| Programas que decían "guardado" sin que la base lo hubiera confirmado, plantados a propósito | La prueba formal | Terremotos perdidos, con un log que dice que todo está bien |
| Una señal de parar solo se veía después de una entrega completa | Un test. La prueba formal lo había aceptado, porque el contrato no decía nada de eso | Docker podría matar el programa en medio de su trabajo |
| Un programa que olvida el offset de una entrega a la siguiente | La revisión entre sesiones. La prueba formal y todos los tests lo habían aceptado | Nada perdido, pero una conexión nueva inútil, y una prueba formal que prometía menos de lo que parecía |
| El cliente se detenía para siempre cuando un Kafka falso decía, por un momento, que no tenía brokers | Una ejecución extra que nadie había pedido. La prueba formal estaba bien, y la regla estaba mal | Una caída corta podría detener el consumer hasta que alguien lo iniciara |
| La biblioteca de Kafka en Python podía terminar el consumer después de una caída | Yo. La IA la había aprobado, y aconsejado una manera rápida de esquivarlo. La evidencia fue a los autores de la biblioteca [15, 16, 17] | Lo mismo, con la causa todavía oculta |
| La base leía la tabla completa para cada evento | La sesión de Go, en su propio código. El de Python tenía el mismo defecto | Cada parte más lenta que la anterior |
| Python y Go podían saltarse registros en silencio, si una fila guardada estaba mal. Rattle se detenía | La revisión, al comparar los tres | Terremotos perdidos, sin aviso. Ahora la tabla rechaza esa fila |

### 5.2 Los números

Cada consumer leyó los mismos 4.937.093 eventos reales, todo lo que el USGS tenía desde 1568 hasta el 27/12/2026, tres veces. **Las nueve ejecuciones dejaron las mismas tablas:** 4.762.990 eventos guardados y 174.103 rechazados, cada uno por el mismo motivo, sin perder ni repetir ninguno.

![Tiempo total de cada una de las nueve ejecuciones. Las tres de Go tardaron de 17 min 57 s a 18 min 20 s, las tres de Python de 18 min 27 s a 18 min 43 s, y las tres de Rattle de 19 min 29 s a 19 min 41 s. Los grupos no se mezclan.](images/nine-runs.png)

| Promedio de tres ejecuciones | Go | Python | Rattle |
|---|---|---|---|
| Tiempo total | 18 min 10 s | 18 min 34 s | 19 min 36 s |
| Tiempo de procesador del consumer | 43 s | 711 s | 132 s |
| Pico de memoria del consumer | 63 MiB | 128 MiB | 28 MiB |

Así que Go fue el más rápido, Python el segundo y Rattle el tercero, en todos los ciclos. Rattle tardó un 8% más que Go. Pero el tiempo dice poco sobre los consumers, porque PostgreSQL es el límite: usó casi un núcleo entero todo el tiempo.

![Adónde va el tiempo, en promedio. Go pasa 1.082 s guardando en PostgreSQL y 8 s en el resto. Python, 1.052 s y 62 s. Rattle, 1.171 s y 5 s.](images/where-the-time-goes.png)

Los consumers muestran sus diferencias en lo que gastan:

![Tiempo de procesador: Go 43 s, Python 711 s, Rattle 132 s. Pico de memoria: Go 63 MiB, Python 128 MiB, Rattle 28 MiB.](images/processor-and-memory.png)

**¿Cuánto es ese 8% en la vida real?** Son 86 segundos en casi 5 millones de eventos: 17 millonésimas de segundo para cada uno. En 2026, el catálogo tiene unos 385 eventos por día. Así que Rattle quedaría 7 milésimas de segundo detrás de Go, por día, y necesitaría unos 35 años para sumar esos 86 segundos.

**¿De dónde vienen?** Del guardado, y solo de ahí. Hay dos sospechosos de tamaño parecido. Uno es PostgreSQL, que trabaja 76 s más con Rattle, quizás porque nuestro consumer envía enteros, y la base los convierte en decimales. Subestimé esa conversión. El otro es el propio consumer, que usa más procesador que el de Go mientras guarda. Nadie midió cuánto pesa cada uno.

**¿Y el tamaño?** La imagen del consumer en Rattle es 56 veces más pequeña que la de Go, y casi 380 veces más pequeña que la de Python.

| Imagen, para descargar | Consumer | Servidor MCP |
|---|---|---|
| Rattle | [0,18 MB](https://github.com/nielsencampos/rattle-streaming-poc/pkgs/container/tremor-consumer-rattle) | [0,17 MB](https://github.com/nielsencampos/rattle-streaming-poc/pkgs/container/tremor-mcp-rattle) |
| Go | [10,1 MB](https://github.com/nielsencampos/rattle-streaming-poc/pkgs/container/tremor-consumer-go) | [7,3 MB](https://github.com/nielsencampos/rattle-streaming-poc/pkgs/container/tremor-mcp-go) |
| Python | [68,1 MB](https://github.com/nielsencampos/rattle-streaming-poc/pkgs/container/tremor-consumer-python) | [79,0 MB](https://github.com/nielsencampos/rattle-streaming-poc/pkgs/container/tremor-mcp-python) |

La de Rattle tiene solo el programa, sin ningún sistema adentro, y las otras dos también tienen lo que traen sus imágenes de base. En mi opinión, eso la hace más fácil de auditar y de mantener. El otro lado es que casi todo el código que tiene es nuestro.

**¿Cuánto costaría?** Para los terremotos de todos los días, Kafka, PostgreSQL y el más pesado de los consumers necesitan unos 700 MB de memoria juntos, por lo que vimos en la pantalla durante las ejecuciones, y que no se guardó. Así que cabrían en una máquina de unos 15 dólares al mes, como una t3.small de AWS: US$ 0,0209 por hora, en el norte de Virginia, sin disco, tráfico ni impuestos, como decía [su página](https://aws.amazon.com/ec2/instance-types/t3/) el 29/12/2026. Es una estimación: nada se ejecutó allí.

**Las apuestas.** Antes de cualquier ejecución, las escribimos. La mía era que Rattle le ganaría a Go, y perdí. La IA dijo que Go y Rattle estarían cerca, con Python un poco atrás, y también perdió: Python llegó antes que Rattle. Acertó en una cosa: PostgreSQL era el límite.

El [informe final](poc-report.es-419.md) tiene todos los números, y lo que no se midió.

### 5.3 La carrera (Cuidado: humor, con números reales por debajo)

Si los tres fueran autos:

- **Go es el Ferrari.** Es el más rápido, y también el que gasta menos: 43 segundos de procesador para 4,9 millones de eventos. No quería decirlo, pero Go es realmente impresionante.
- **Python es el Mercedes.** Es cómodo, todo el mundo sabe manejarlo, y llega con los demás. Solo no mires la cuenta: 711 segundos, casi 17 veces el Ferrari. También se calienta: 81 °C en el procesador, contra 69 de los otros dos.
- **Rattle es el Lamborghini.** Acaba de salir de la fábrica, es el más liviano de los tres, tiene motor propio, y es el único que viene con un informe de ingeniero: la prueba formal. También es el más regular: sus tres ejecuciones están dentro del 1%, y su pico de memoria fue el mismo en todas, hasta el último kilobyte.
- **PostgreSQL es la gasolinera, y solo tiene un surtidor.** Todos tienen que parar allí, y por eso llegan casi juntos.

Dos autos más merecen unas palabras. **Java es el McLaren,** con muchas glorias en el pasado, y también está en esta carrera: Kafka funciona con Java, así que es él quien entrega los terremotos a los otros tres. Y **Rust es el Bugatti,** que miró desde la tribuna: no tenemos versión en Rust, así que no hay ningún número suyo aquí. Pero tendría que parar en los mismos boxes.

**Nadie pierde esta carrera en la pista. La pierde en los boxes.** Con Go, del tiempo de procesador de los dos juntos, el 4% es del consumer, y el 96% es de PostgreSQL. Podrías cambiar el Ferrari por un cohete y no ganar casi nada. ¿Y una base más rápida? Para 385 eventos por día, sería un pit stop de F1 en una carrera de cuadrigas.

Y aquí está la sorpresa: fuera de los boxes, el Lamborghini es el que tarda menos. Todo lo que no es guardar tarda 5 segundos, contra 8 del Ferrari y 62 del Mercedes. Pierde la carrera entera en el surtidor. Encontramos a los sospechosos durante la carrera, pero la FIA no nos dejó tocar el auto: el código estaba congelado.

La comparación va más lejos. Lamborghini hizo motores para la Fórmula 1, y en 1991 hasta un auto, pero ese auto corrió con otro nombre: [Modena](https://en.wikipedia.org/wiki/Modena_(racing_team)). Nuestro Lamborghini nunca había corrido una carrera como esta, trajo su propio motor, y terminó un minuto y medio detrás del Ferrari. ¿Quién dijo que tenía que salir bien a la primera? Sigo pensando: big win.

### 5.4 El precio de las pruebas formales, y de los tests

| En Rattle, al final | Líneas |
|---|---|
| Programas, con sus contratos | 21.781 |
| Especificaciones | 10.059 |
| Pruebas formales | 24.053 |

Así que cada línea de un programa vino con cerca de una y media más, de especificación y prueba formal. Muchas líneas de los programas son comentarios, porque cada función tiene uno.

Y los tests no desaparecieron. En todo el proyecto:

| Al final | Programas | Tests |
|---|---|---|
| Rattle | 21.781 | 18.391 |
| Python | 3.566 | 13.904 |
| Go | 3.837 | 4.890 |
| Scripts que verifican, comparan y miden los programas, con servidores reales y falsos |  | 14.644 |
| En total | 29.184 | 51.829 |

Así que hay casi dos líneas de tests por cada línea de programa. Los tests en Rattle también tienen los ejemplos, como los bytes de un Kafka real, y los de Python también prueban las propias verificaciones. Todos estos números cuentan comentarios y líneas en blanco.

Verificar las pruebas formales de nuevo es rápido: segundos para cada biblioteca, una vez que la biblioteca estándar está lista. Lo que tarda es el primer paso. El compilador se tuvo que construir desde el código fuente: tardó 5 h 42 min en un contenedor en la nube, y 3 h 42 min en la mini PC. Ahora una imagen ya lo trae listo, y cualquiera puede repetir todas nuestras pruebas formales con un comando: en la mini PC, tardan unos 9 minutos.

Las pruebas formales no reemplazaron a los tests ni a las revisiones. Cambiaron lo que estos tenían que buscar: menos "¿esta línea está bien?", y más "¿el contrato dice lo que queremos?".

### 5.5 Historias

**La noche que no terminó.** Los tests automáticos habían fallado, y la IA ya tenía una manera rápida de esquivarlo y estaba dando las buenas noches. Dije que algo no olía bien, y paré todo. Pedí mirar las direcciones de red, y después leer nuestro propio diario. La pista estaba allí desde la Fase 1.

**La buena noticia que no lo era.** Una versión nueva de una biblioteca parecía corregir un defecto: 3 fallas en 8 intentos antes, y ninguna en 8 después. Con 60 intentos de cada una, no había diferencia.

**Se cortó la luz,** en medio de una medición. No se perdió ningún commit, y solo hubo que repetir esa ejecución.

**El hipo del Ferrari.** Durante la segunda ejecución de Go, yo estaba mirando el gráfico de la red, y vi un hueco de pocos píxeles. Pregunté. El log lo tenía, al segundo: tres lotes seguidos tardaron unos 325 ms, y no 220. Fue un tercio de segundo en 18 minutos, y fue en el guardado. La causa no se conoce. La IA me contrató como comisario de carrera.

![La red de la mini PC durante la segunda ejecución de Go, en btop. La franja está llena de punta a punta, salvo por un hueco del ancho de una línea, al que apunta una flecha.](images/hiccup.png)

**Los 24 GB que eran 8.** En los ensayos, PostgreSQL parecía escribir hasta 24 GB en el disco. El disco de la mini PC tiene tres capas, y nuestro script contaba cada escritura una vez en cada una: 8 + 8 + 8. La revisión lo descubrió antes de las ejecuciones finales.

**El accidente en la carrera.** Durante la segunda ejecución de Go, saltó un disyuntor, y el aire acondicionado estuvo apagado cerca de un minuto. La computadora ni se enteró: fue la más rápida de las nueve.

**Las preguntas cambiaron.** El diario también cuenta, sin querer, cómo cambié yo. En la Fase 1, lo que dice de mí es que elegí traducir el plan. En la Fase 4, preguntaba qué pasa cuando dos sesiones guardan el mismo terremoto al mismo tiempo, y si los tests podían ejecutarse lado a lado. En la Fase 5, paré todo por un error que solo aparecía a veces, decidí que los tres consumers tenían que comportarse igual, y pedí una revisión de todo antes del siguiente paso. Empecé aprobando respuestas, y terminé haciendo las preguntas.

## 6. Lo que esto no muestra

**Sin prueba formal:**

- El consumer completo. El camino del offset tiene una prueba formal. Su log, sus esperas, y lo que pasa cuando mueren él o sus servidores solo tienen tests.
- La propia especificación. Una prueba formal dice que el código hace lo que dice el contrato, y no que el contrato es lo que queríamos. Las personas todavía tienen que leerlo.
- Lo que está fuera de nuestro código: la red, Kafka, PostgreSQL y Linux. Una prueba formal cubre lo que nuestro código hace con lo que ellos responden.
- El compilador de Rattle. Viene sin ninguna prueba formal sobre sí mismo, y confiamos en él.
- Todo lo de Python y Go, que tiene tests, y ninguna prueba formal.

**Límites conocidos:**

- Cuando el consumer empieza, verifica que el último registro que guardó siga siendo el mismo. Si Kafka pierde el final del tópico mientras el consumer está en ejecución, y el tópico vuelve a crecer antes de que se reconecte, se pueden perder algunos registros sin aviso.
- Solo se ejecuta un consumer a la vez, con un broker y una partición, y todo en la misma computadora. No hay TLS.
- Un corte de luz real en medio de un guardado no se probó.
- Algunos aumentos de la memoria son pequeños, y su causa no se conoce.
- Uno de nuestros tests en Go falló dos veces en las verificaciones automáticas de GitHub, y nunca en otro lugar. Los logs apuntan a la manera en que el test vuelve a iniciar Kafka, y no al consumer. El test cambió, pero nadie demostró que esa fuera la causa.

**Lo que este experimento no puede decir:**

- Si otra persona llegaría al mismo resultado. Es una persona, un proyecto y una herramienta de IA, en una semana.
- Si los tres consumers son independientes. La misma IA los escribió, y puede cometer el mismo error en los tres.
- Qué lenguaje es más rápido. Son tres programas, para una tarea, en una computadora, con PostgreSQL como límite. Y las bibliotecas son diferentes: las de Python y Go sirven a todo el mundo, y las de Rattle hacen solo lo que este proyecto necesita.
- Cuánto tiempo aguantaría en ejecución. Cada ejecución tardó menos de 20 minutos. Nadie dejó un consumer trabajando durante días.
- Cómo lo haría una persona sola. Nadie escribió el mismo proyecto a mano para comparar.
- **Nadie de afuera lo revisó:** ningún especialista en seguridad, infraestructura o pruebas formales leyó este trabajo, y este texto no pasó por una revisión por pares. Así que no es para producción.

## 7. Lo que concluyo (Con mis propias palabras)

El vibe coding está lejos de lo que hice en esta POC: tuve que verificar y observar cada artefacto hecho por el agente de IA. Para mí, esto es realmente el futuro. Es solo mi opinión, y esta POC no la demuestra: creo que un día ya no hará falta entender por completo un lenguaje de programación. Pero, al mismo tiempo, tendremos que escribir nuestros planes y soluciones cada vez mejor.

¿El vibe coding es posible y viable? Claro que sí. Pero imaginemos un escenario de hace cuatro años. Un cliente te pide un proyecto o un producto. No conoce el lenguaje de programación, ni sabe construir la arquitectura. Pero conoce el contexto del negocio y sabe cómo probarlo, y te va a exigir pruebas y documentación. Entonces, ¿dejarías el destino de algo importante solo en lo que te entrega un agente? Con la IA, ahora nosotros somos ese cliente: puede que no conozcamos el lenguaje, pero todavía tenemos que saber qué pedir, cómo probarlo, y qué pruebas exigir. Al final, solo estamos pasando de ser las personas que escriben código a ser las personas que diseñan el plan y lo llevan hasta el final.

La creatividad está en el camino entre imaginar un objetivo y poder hacerlo real al final.

Estoy muy feliz con los resultados de esta POC. Durante la fase de planificación, en realidad no esperaba que saliera bien. Para mí, el objetivo se alcanzó: el lenguaje dio la talla con una carga real. Sin duda, la idea tiene que madurar: esto es un puntapié inicial.

#### ¿Respondí la pregunta de la sección 1?

Sí, la respondí por completo. Para mí, el vibe coding, en su esencia, es aceptar lo que entrega el agente sin pedir ninguna prueba de ello.

¿Y cómo es construir algo que todavía es un misterio para todos? Es como aterrizar en ese planeta nuevo: nadie tiene un mapa, así que lo dibujas mientras caminas. Nuestro mapa fue el diario, y creció a medida que avanzábamos.

En esta sección, un agente fue como el asesor de una tesis: corrigió el inglés y sugirió algunas líneas: la del cliente, las dos respuestas de arriba, y la última. Las ideas son mías.

#### ¿Usaría Rattle de nuevo? ¿Para qué, y para qué no?

Sin duda, usaría Rattle de nuevo, como cualquier herramienta con la misma intención. ¿Por qué? Simple: antes de esta POC, creía que, en un futuro cercano, los agentes de IA entregarían solo la solución compilada, lista para usar. Después de esta experiencia, estoy totalmente convencido de que el papel de un arquitecto, desarrollador o ingeniero será entender lo que necesita un producto, y definir la arquitectura de la solución.

¿Qué eché de menos? Bibliotecas, sin duda. Dio mucho miedo construirlo todo desde cero, aunque fue una experiencia increíble.

El único "NO" que voy a gritar: nunca lo usaré en producción antes de que toda la comunidad lo haya verificado bien: su seguridad, su sintaxis, y una versión con soporte a largo plazo (LTS).

#### ¿Qué le diría a alguien que está por empezar?

Define tus dogmas antes de empezar. Me gusta pensar en esto como arquitectura de datos y de software en la práctica. Estos son todos los dogmas que usé para esta solución:

- Lleva un diario que explique cada decisión, y un plan con hitos.
- No tengas miedo de equivocarte. Entiende tus propios límites, y procura ir más allá de tus propias creencias.
- Trata al agente como a un compañero de equipo por el que respondes: puede equivocarse, sin duda, pero prepárate para asumir la culpa, y para resolver los problemas solo con prompts.
- Delega bien cada tarea y cada fase. Si no sabes algo, pídele al agente que te lo explique hasta que entiendas la tarea, aunque no sepas con exactitud qué hay que hacer.
- Abre la mente a conocimientos nuevos. Los humanos no lo sabemos todo, y los agentes de IA tampoco. Cada día es una oportunidad para aprender.
- Prueba la misma solución de otra manera, o de varias: te mostrará con claridad qué está mal y qué está bien.
- Y ten valor. A veces puedes sentirte débil o pequeño frente a lo que quieres hacer, pero los grandes objetivos solo se alcanzan cometiendo errores y corrigiéndolos.

Entonces, ¿vibe coding o IA como herramienta? Para mí, en esta POC, fue una herramienta: yo pedí, yo verifiqué, y yo asumo la culpa.

## Cómo verificar esto

- El código, las pruebas formales, los tests y los documentos: <https://github.com/nielsencampos/rattle-streaming-poc>, bajo la licencia MIT. Este texto es sobre la versión v0.5.0.
- Todo lo que hay para leer, en tres idiomas: el sitio, <https://nielsencampos.github.io/rattle-streaming-poc/>.
- Lo que se midió: el [informe final](poc-report.es-419.md).
- Lo que se intentó, y lo que salió mal: el diario de cada fase, en [docs/journal/](journal/phase-0.es-419.md).
- Lo que se decidió, y por qué: las decisiones, en [docs/adr/](adr/README.es-419.md).
- Cómo ejecutarlo: el [README](../README.es-419.md) del repositorio. Los consumers y los servidores MCP tienen [imágenes públicas](https://github.com/nielsencampos?tab=packages&repo_name=rattle-streaming-poc), y el compilador de Rattle también, para repetir las pruebas formales. Para hacerlo, una computadora necesita de 17 a 19 GiB de memoria, aproximadamente.

## Agradecimientos

Gracias al USGS, por mantener sus datos abiertos a todos, y a las personas que hacen Kafka, PostgreSQL y Rattle.

Gracias a Sérgio Sacani, del canal Space Today, cuyo trabajo alimenta mi curiosidad por la ciencia. Él no participó en este proyecto, pero aquí va un dato curioso: es geofísico de formación, lo que es una linda coincidencia para un proyecto sobre terremotos. También fue mi profesor: ya empecé dos veces un posgrado en astronomía con él, y no pude terminarlo. Quizás a la tercera lo logre. lol

Gracias a mi esposa, Kátia Gomes, por su paciencia conmigo mientras hacía esta POC a fin de año, sentado frente a la PC casi todo el tiempo.

Claude Code escribió el código y buena parte de este texto, como explican las secciones 4 y 7. Cualquier error que quede es mío.

## Notebook

Los gráficos de este texto vienen de un [notebook](../notebooks/measurements-phase-7.ipynb), hechos solo con los números en bruto de las nueve ejecuciones. Cualquiera puede ejecutarlo de nuevo. También tiene lo que no cupo aquí: los lotes lentos, la red, la temperatura, el disco, y las nueve tablas comparadas fila por fila.

Un gráfico merece un lugar aquí. Los tres empiezan más rápido, y pregunté por qué. Mi primera apuesta fue la caché. Después tuve otra idea: el comienzo del catálogo tiene más registros que los consumers rechazan, y uno rechazado le da menos trabajo a PostgreSQL. Mira los dos picos después del comienzo: están en los mismos lugares.

![Arriba, la velocidad de los tres consumers a lo largo del catálogo, de unos 5.000 a 4.400 registros por segundo en Go. Abajo, la parte de registros rechazados, hasta el 21% al comienzo y casi ninguno después de los primeros 3 millones. Los picos de los dos están en los mismos lugares.](images/along-the-catalog.png)

Es una señal fuerte, y no una demostración: las dos cosas van juntas, pero nadie las probó por separado.

## Referencias

1. Apache Kafka, documentación. <https://kafka.apache.org/documentation/>
2. Confluent, documentación de Kafka. <https://docs.confluent.io/kafka/overview.html>
3. PostgreSQL, documentación. <https://www.postgresql.org/docs/>
4. Rattle, código fuente. <https://github.com/anthropics/rattle>
5. USGS, Earthquake Hazards Program. <https://www.usgs.gov/programs/earthquake-hazards>
6. Anthropic, Claude Code, documentación. <https://code.claude.com/docs/en/overview>
7. Model Context Protocol, documentación. <https://modelcontextprotocol.io/>
8. IronFleet: Proving Practical Distributed Systems Correct (2015). <https://www.microsoft.com/en-us/research/publication/ironfleet-proving-practical-distributed-systems-correct/>
9. EverParse: Verified Secure Zero-Copy Parsers for Authenticated Message Formats (2019). <https://www.microsoft.com/en-us/research/publication/everparse/>
10. Narcissus: Correct-by-Construction Derivation of Decoders and Encoders from Binary Formats (2018). <https://arxiv.org/abs/1803.04870>
11. Malecha et al., Toward a verified relational database management system (2010). <https://gmalecha.github.io/publications/2010/toward-a-verified-relational-database-management-system>
12. Gustafson, Hardening Kafka Replication, Kafka Summit (2018). <https://de.slideshare.net/ConfluentInc/hardening-kafka-replication>
13. A benchmark for vericoding: formally verified program synthesis (2025). <https://arxiv.org/abs/2509.22908>
14. Vibe coding, Wikipedia. <https://en.wikipedia.org/wiki/Vibe_coding>
15. librdkafka, issue 5665: un comentario con nuestra evidencia. <https://github.com/confluentinc/librdkafka/issues/5665#issuecomment-8095250118>
16. librdkafka, issue 5753: matan a Kafka con una pregunta en espera. <https://github.com/confluentinc/librdkafka/issues/5753>
17. librdkafka, issue 5301: un comentario con nuestra evidencia. <https://github.com/confluentinc/librdkafka/issues/5301#issuecomment-8095264959>

---

Y sí, así es como trabajo: siempre con humor, anécdotas y comparaciones afiladas. Quien ya trabajó conmigo lo sabe, y hasta le enseño a la IA a seguirme. lol
