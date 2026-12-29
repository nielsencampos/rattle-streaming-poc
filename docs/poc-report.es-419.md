# Informe final

[English](poc-report.md) · [Português (Brasil)](poc-report.pt-BR.md) · **Español (Latinoamérica)**

¿Se puede confiar en el código que escribe una IA? Este proyecto intentó averiguarlo con una tarea real: terremotos que vienen de Kafka y van a PostgreSQL, sin perder ni repetir ninguno. Un asistente de IA escribió el mismo consumer tres veces, en Rattle, Go y Python. El de Rattle lleva una prueba formal. Esta página tiene lo que se midió, lo que detectó cada verificación, y lo que todavía no se sabe.

El asistente de IA escribió este informe, a partir de los números en bruto y de los [diarios](journal/phase-7.es-419.md). Las conclusiones del responsable del proyecto están en el [artículo](poc-article.es-419.md), con sus propias palabras.

## La respuesta corta

- **Los tres hicieron el mismo trabajo.** En nueve ejecuciones, con 4.937.093 registros reales cada una, dejaron las mismas tablas, fila por fila. Nada se perdió ni está allí dos veces.
- **Go fue el más rápido, Python el segundo y Rattle el tercero:** 18 min 10 s, 18 min 34 s y 19 min 36 s en promedio. PostgreSQL es el límite para los tres, así que los tiempos son cercanos.
- **Rattle usó menos memoria y menos red,** y tiene la imagen más pequeña. Go usó menos procesador.
- **La prueba formal sola no basta, y las pruebas tampoco.** Cada capa dejó pasar algo que otra detectó.
- **Es un laboratorio.** Nadie debe llevarlo a producción como está.

## Las nueve ejecuciones

29/12/2026, en la mini PC, de las 16:27 a las 19:18. Tres ciclos, con el orden cambiado en cada uno: Go, Python, Rattle; Python, Rattle, Go; Rattle, Go, Python. Todas en un solo PostgreSQL y un solo Kafka, con un schema para cada ejecución.

| Tiempo total | Ciclo 1 | Ciclo 2 | Ciclo 3 | Promedio | Entre la más rápida y la más lenta |
|---|---|---|---|---|---|
| Go | 18 min 11 s | 17 min 57 s | 18 min 20 s | 18 min 10 s | 2,1% |
| Python | 18 min 27 s | 18 min 43 s | 18 min 33 s | 18 min 34 s | 1,4% |
| Rattle | 19 min 37 s | 19 min 29 s | 19 min 41 s | 19 min 36 s | 1,0% |

**En cada ciclo, el orden de llegada fue el mismo:** Go, Python, Rattle. Además, la ejecución más lenta de Go fue 7 segundos más rápida que la más rápida de Python, y la más lenta de Python fue 47 segundos más rápida que la más rápida de Rattle. Con tres ejecuciones de cada uno, el 2% entre Go y Python es poco, y cercano a lo que el mismo programa cambia de una ejecución a otra. El 8% entre Go y Rattle no lo es. En el [ensayo de la Fase 6](journal/phase-6.es-419.md#el-ensayo-la-carga), el mismo día y con las mismas imágenes, Go tardó 18 min 46 s, más que cualquier ejecución de Go o de Python aquí. Entonces la variación pequeña es de estas nueve ejecuciones, una después de la otra, y no de cualquier día.

**El lugar en la fila no importó.** Rattle fue el tercero, el segundo y el primero en ejecutarse en los ciclos, y sus tiempos están dentro del 1%. Los `schemas` de las ejecuciones anteriores, ya en la base, tampoco importaron.

|  | Go | Python | Rattle |
|---|---|---|---|
| Registros por segundo | 4.525; 4.582; 4.487 | 4.460; 4.398; 4.437 | 4.195; 4.222; 4.180 |
| Tiempo de procesador del consumer | 43; 43; 43 s | 705; 706; 721 s | 131; 133; 131 s |
| Lo mismo, para cada millón de registros | 8,7; 8,6; 8,7 s | 142,8; 143,1; 146,0 s | 26,6; 27,0; 26,6 s |
| Tiempo de procesador de PostgreSQL | 1.068; 1.055; 1.073 s | 1.041; 1.057; 1.050 s | 1.143; 1.135; 1.148 s |
| Pico de memoria del consumer | 65; 62; 61 MiB | 128; 128; 127 MiB | 28; 28; 28 MiB |
| Tiempo de un lote, mediana | 222; 219; 223 ms | 213; 217; 215 ms | 239; 238; 241 ms |
| 99 lotes de cada 100 tardan hasta | 239; 237; 244 ms | 234; 235; 241 ms | 258; 256; 260 ms |
| El lote más lento | 0,4; 0,3; 1,0 s | 0,8; 0,8; 0,7 s | 1,2; 1,2; 1,1 s |
| Lotes | 5.011 | 4.938 | 5.011 |
| Espacio de las tablas, con los índices | 1,77 GB | 1,77 GB | 1,77 GB |

Cada celda con tres números tiene los de los ciclos 1, 2 y 3. El pico de memoria de Rattle fue exactamente el mismo en los tres: 28.288 KiB.

### Las tablas son iguales

Cada ejecución leyó 4.937.093 registros, guardó 4.762.990 y rechazó 174.103: 171.360 sin magnitud, 1.948 sin profundidad y 795 con la magnitud fuera de los límites. PostgreSQL buscó cada registro del tópico en las tablas de cada ejecución, y cada uno está allí una vez. Después comparó todas las filas de `go_1` con las de las otras ocho, y ninguna es diferente. Solo las horas en que se guardó quedaron fuera, porque cambian en cada ejecución. El log de cada ejecución también tiene las mismas cuentas que PostgreSQL, así que no se perdió ninguna línea.

### A dónde va el tiempo

El log dice cuánto tardó cada lote en guardarse. El resto es el tiempo en que no se estaba guardando nada: esperar a Kafka, decodificar y verificar. Una parte de la lectura también puede ocurrir mientras se guarda, así que esta no es la velocidad de la decodificación.

|  | Guardar | El resto |
|---|---|---|
| Go | 1.083; 1.070; 1.092 s | 8; 8; 8 s |
| Python | 1.045; 1.061; 1.051 s | 62; 62; 62 s |
| Rattle | 1.172; 1.164; 1.177 s | 5; 5; 5 s |

- **El límite es PostgreSQL.** Usó casi un núcleo entero en todas las ejecuciones. Para este trabajo, los tres programas quedan como máximo a un 8% uno del otro, en promedio.
- **Rattle pierde su tiempo al guardar, y solo ahí.** En el resto, es el que menos tarda. Así que nada dice que su memoria pequeña lo frene.
- **Es tiempo de reloj, y no de procesador.** En el procesador, el que menos gasta es Go, por mucho.

**¿Por qué guardar tarda más con Rattle?** PostgreSQL usa unos 76 segundos más de procesador con él que con Go, y la diferencia entera es de 86. El propio consumer también usa unos 89 segundos más que el de Go, y casi todo eso es mientras guarda, ya que fuera de ahí solo hay 5 segundos. Entonces hay dos candidatos más o menos del mismo tamaño, el trabajo de PostgreSQL y el trabajo del propio consumer. Los dos pueden superponerse, y nadie midió cuánto pesa cada uno. Para el lado de PostgreSQL hay una sospecha, y ninguna medición: el consumer en Rattle envía números enteros, como vienen en el mensaje, y el SQL los convierte en decimales ([decisión 56](adr/0056-the-proof-says-the-commands-the-tables-test-the-sql.es-419.md)). En palabras del responsable del proyecto: "Subestimé la conversión a decimales. Tal vez usaría más memoria y procesador, pero sería más rápido." Para saberlo, alguien tiene que escribir código nuevo y una prueba formal nueva, y el código está congelado ([decisión 73](adr/0073-nothing-that-runs-changes.es-419.md)). Queda como pregunta abierta.

**¿Cuánto es esa diferencia en el uso real?** Son 86 segundos en 4.937.093 registros: 17 millonésimas de segundo para cada uno. El catálogo tiene unos 385 eventos para cada día de 2026. Entonces Rattle quedaría unas 7 milésimas de segundo detrás de Go, **por día**. Tardaría unos 35 años en sumar esos 86 segundos. Y cada consumer espera hasta 5 segundos para reunir registros antes de guardarlos, así que nadie lo vería.

### El comienzo es más rápido, y tiene más registros rechazados

Los tres van más rápido en los primeros minutos. En `go_1`, los primeros 3 minutos tuvieron 4.864 registros por segundo, y los últimos, 4.423. De los registros rechazados, el 67% está en el primer quinto del catálogo, y menos del 1% en los últimos cuatro décimos. Un registro rechazado va a una tabla pequeña, y un terremoto va a dos grandes. Las dos cosas van juntas, pero nadie las probó por separado. La velocidad baja hasta unos dos tercios del catálogo, donde los registros rechazados casi se acaban, y después queda casi igual.

### La red

|  | Go | Python | Rattle |
|---|---|---|---|
| Bytes en la red de la máquina, para cada registro | 784; 784 | 738; 737 | 562; 561 |

Es todo lo que pasa dentro de la máquina, casi todo entre Kafka, el consumer y PostgreSQL. Un comando aparte, y no el programa de abajo, leyó el contador de Linux cada 30 segundos, con la temperatura del procesador. Empezó en medio de `rattle_1`, así que aquí solo están los ciclos 2 y 3. Rattle usa 28% menos que Go. No se buscó el motivo. La temperatura fue de 69 °C en promedio con Go y con Rattle, y de 81 °C con Python.

### Los bytes escritos en el disco

| GB | Go | Python | Rattle |
|---|---|---|---|
| Por PostgreSQL, como los cuenta Docker | 8,0; 3,7; 3,8 | 3,8; 3,8; 3,8 | 3,8; 3,8; 3,8 |
| Por la máquina entera | 8,4; 7,4; 7,4 | 7,4; 7,4; 7,4 | 7,5; 7,3; 7,4 |

**Solo `go_1` se ejecutó en un PostgreSQL nuevo,** así que ningún otro programa tuvo la oportunidad de ser el primero. Aun así, los tres tiempos de Go son cercanos.

**La mayor parte del doble de `go_1` es un error de cuenta.** En los dos ensayos, el primer consumer en ejecutarse parecía escribir el doble que los otros. Parece el mismo error, pero nadie leyó el contador del disco allí. Aquí, Docker dice lo mismo de `go_1`. Pero el propio disco dice que cada ejecución escribió entre 7,3 y 8,4 GB. Después de la primera ejecución, Docker solo ve cerca de la mitad. Por qué no ve el resto no se sabe, y `go_1` todavía escribió cerca de 1 GB más que las otras.

**Los ensayos tenían otro error.** `rehearse.py` contó cada escritura tres veces, una en cada capa de este disco, así que 8 GB se volvieron 24 ([diario](journal/phase-7.es-419.md#lo-que-encontraron-las-revisiones)).

### Lotes lentos al comienzo

En seis de las nueve ejecuciones, algunos lotes tardaron hasta 1,2 segundos, cada 30 segundos, más o menos, de 31 a 128 segundos después del inicio: en las tres de Rattle, en dos de Python y en una de Go. Costaron cerca de 2 segundos en cada ejecución. `python_3` no tuvo ninguno ahí, y tuvo tres cerca del final. La primera idea fue la limpieza automática de PostgreSQL, pero trabajó 14 o 15 veces en cada ejecución, también en las que no los tuvieron. Lo dijo PostgreSQL, al final, y no está en los números en bruto. **La causa no se conoce.**

### Cómo se midió

- **La máquina:** una mini PC con un Ryzen 5 7430U, de 6 núcleos y 12 hilos, 61 GiB de memoria y Linux 7.0. El consumer tuvo 2 procesadores y hasta 16 GiB, y Kafka y PostgreSQL compartieron otros 8.
- **Lo mismo para todos:** los registros, las reglas, el límite de los lotes, los comandos del SQL, y tablas vacías. Los tres usan [un solo texto](adr/0058-one-command-for-the-rule-of-the-ids.es-419.md) para el comando más delicado, y solo Rattle convierte enteros en decimales dentro del SQL. PostgreSQL se reinició antes de cada ejecución. Usa planes generales para los tres, por una [configuración del proyecto](adr/0062-general-plans-for-the-consumers.es-419.md). Sin ella, cerca de un tercio de la velocidad se va en hacer planes.
- **El tiempo total:** del inicio del contenedor al último `COMMIT`. En Python, tiene 1 segundo de espera por los últimos registros, y casi nada en los otros dos.
- **Los lotes:** como máximo 1.000 registros. Python llena casi todos. Go y Rattle también terminan un lote donde termina una respuesta de Kafka, así que hicieron 73 más.
- **Las bibliotecas:** Go usa `franz-go` 1.22.5 y `pgx` 5.14.0. Python usa `confluent-kafka` 2.16.2, que por debajo está escrita en C, y `psycopg` 3.3.11. Rattle usa los clientes que escribió este proyecto.
- **Lo que estaba abierto:** el escritorio, la aplicación del asistente de IA y `btop`, que el responsable del proyecto usó para seguir las ejecuciones. El asistente leyó los números de vez en cuando.
- **Lo que pasó mientras tanto:** Ubuntu buscó actualizaciones durante 23 segundos, al final de `rattle_1` y al comienzo de `python_2`. Saltó un disyuntor y el aire acondicionado, ajustado a 23 °C, estuvo apagado cerca de un minuto durante `go_2`. La computadora no se detuvo, y `go_2` fue la más rápida de todas.
- **Solo se midió el camino entero.** Nadie midió la lectura y la decodificación por separado, lo que pediría código nuevo.

Los números en bruto y los nueve logs completos están en [`measurements/phase-7/`](../measurements/phase-7).

### Los pronósticos

Se escribieron el 25/12/2026, antes de cualquier ejecución. **Los dos estaban equivocados.**

- **El responsable del proyecto:** Rattle le gana a Go. Fue el tercero.
- **El asistente de IA:** Go y Rattle cercanos, y Python atrás, pero no lejos. Python fue el segundo. Acertó en una cosa: el límite es PostgreSQL.

## El tamaño de las imágenes

|  | Para descargar | En el disco |
|---|---|---|
| Rattle | 0,18 MB | 1,31 MB |
| Go | 10,1 MB | 30,4 MB |
| Python | 68,1 MB | 283 MB |

La imagen de Rattle solo tiene el programa: ningún sistema, y ninguna biblioteca además de la estándar de Rattle. Así que se descarga en un instante, tiene menos cosas dentro que puedan fallar, y es más fácil de auditar y de mantener. El otro lado: casi todo ese código es nuestro, con los clientes, en un lenguaje que poca gente lee. Que es más fácil es una opinión, y nadie lo midió. Las imágenes de Go y Python también tienen lo que traen sus imágenes de base.

## Los servidores MCP

No se midieron de nuevo en la Fase 7. Estos números son del [ensayo de la Fase 6](journal/phase-6.es-419.md#el-ensayo-los-servidores-sin-ia), siempre en el mismo orden. Los servidores y sus imágenes no cambiaron después de él.

|  | Rattle | Python | Go |
|---|---|---|---|
| Pico de memoria | 1,0 MiB | 95 MiB | 15 MiB |
| Tiempo de una respuesta, mediana | 137 ms | 141 ms | 142 ms |
| La respuesta más lenta | 0,7 s | 1,4 s | 0,8 s |

Los tres dieron los mismos bytes, y ninguna respuesta equivocada. El tiempo es casi todo de PostgreSQL, así que unos milisegundos no dicen cuál es el más rápido. Un asistente de IA también respondió [8 preguntas por cada uno](journal/phase-6.es-419.md#el-ensayo-con-un-asistente-de-ia). Cada número que sacó de las tablas era correcto, y avisó cuando no podía saberlo. No se probaron otros asistentes ni otros modelos.

## Lo que detectó cada capa

"Romper a propósito" quiere decir que alguien puso un error en el código para ver si alguna verificación lo notaba. Las [métricas](metrics.es-419.md) cuentan unos 1.070 en `rattle/`, de la Fase 2 a la Fase 6. La prueba formal rechazó la mayoría, y algunos solo los vieron las pruebas. Nadie los contó por capa para todo el proyecto.

| Capa | Lo que detectó | Lo que dejó pasar |
|---|---|---|
| Las pruebas formales | Errores puestos a propósito, en lo que cubre la especificación. Un programa que olvida una conexión [ni siquiera compila](journal/phase-4.es-419.md) | Una especificación que estaba equivocada. El cliente de Kafka [se detenía para siempre](journal/phase-5.es-419.md#el-caso-que-nadie-había-previsto) cuando no aparecía ningún broker: "La prueba formal estaba bien, y la regla no" |
| Romper a propósito | Una [prueba de muertes](journal/phase-3.es-419.md) que nunca mataba donde decía. Un límite de 60 bytes en lugar de 64, que [la prueba formal y los ejemplos oficiales aceptaron](journal/phase-4.es-419.md#pull-request-3-hmac-y-pbkdf2) | Se rechazaron 42 errores, y el contrato todavía aceptaba [una respuesta de Kafka que nunca existió](journal/phase-3.es-419.md) |
| Las pruebas, con servidores reales | Un defecto de [nuestro producer](journal/phase-3.es-419.md#después-del-pull-request-6-el-producer-que-quedó-mudo), que podía quedar mudo después de que Kafka se detenía. Una señal de parada que el consumer en Rattle [veía demasiado tarde](journal/phase-5.es-419.md#el-programa-del-consumer-en-rattle), aunque la prueba formal pasaba | El consumer en Go [se volvía más lento con cada parte](journal/phase-5.es-419.md#el-consumer-en-go-guardar-en-postgresql), y solo una medición lo vio |
| La revisión de otra sesión | Un pedido [enviado para siempre](journal/phase-3.es-419.md), que la prueba formal aceptaba. Tres programas rotos que [pasaban la prueba formal y todas las pruebas](journal/phase-5.es-419.md#el-programa-del-consumer-en-rattle) | Dos decisiones que [podían detener el servicio](journal/phase-5.es-419.md) después de un reinicio, y una línea que podía mostrar una contraseña de las pruebas |
| El responsable del proyecto | Que tres tablas iguales [podían esconder la misma pérdida](journal/phase-5.es-419.md#el-programa-del-ensayo). Un rodeo de un error que [iba a dejarlo oculto](journal/phase-5.es-419.md#esto-iba-a-quedar-oculto) | Aprobó las especificaciones que después resultaron equivocadas, igual que las revisiones |
| El CI | Un script sin pruebas, y una [imagen](journal/phase-5.es-419.md) que solo se construía con éxito donde se escribió | El producer mudo: pasó cuatro veces seguidas con el defecto allí |
| Los ensayos | Que el primero en ejecutarse, y no Go, parecía escribir el doble | Que cada escritura en el disco se contaba tres veces |

**La prueba formal dice que el código hace lo que está escrito. Alguien todavía tiene que notar lo que no se escribió.** En este proyecto, eso vino de pruebas con servidores reales, de una revisión que intentó engañar a la prueba formal, y de una persona que hizo preguntas.

**Encontrado y dejado como está,** ya que el código está congelado: la lista está en el [diario de la Fase 6](journal/phase-6.es-419.md#el-final-de-la-fase).

## El precio de las pruebas formales

|  | Programa | Especificación | Prueba formal | Código de fuera |
|---|---|---|---|---|
| Consumer en Python | 1.580 líneas | ninguna | ninguna | los clientes de Kafka y PostgreSQL |
| Consumer en Go | 2.663 líneas | ninguna | ninguna | los clientes de Kafka y PostgreSQL |
| Consumer en Rattle | 16.179 líneas | 7.289 líneas | 16.999 líneas | solo la biblioteca estándar de Rattle |

Las líneas se contaron al [final de la Fase 5](journal/phase-5.es-419.md#cuánto-costó-cada-uno), con los comentarios y sin las pruebas, y cambiaron poco desde entonces. El de Python también usa dos archivos del producer, con 383 líneas entonces y 431 ahora, que el de Go tiene en su propio código. No es una comparación de lenguajes. El de Rattle tiene sus propios clientes, escritos desde cero, y buena parte de la diferencia es eso.

**El tiempo que tardó el asistente de IA,** como está en los diarios:

| Parte | Tiempo |
|---|---|
| Los mensajes de Kafka, en Rattle | unas 4 h 30 min |
| El cliente de Kafka, en Rattle | unas 7 h 15 min, de las cuales 48 min por un defecto del producer en Python |
| El cliente de PostgreSQL, en Rattle, sin contraseña y después con contraseña | unas 2 h 20 min para cada mitad |
| El consumer en Rattle | solo se cronometraron tres partes: 20, 20 y 50 min |
| El consumer en Python | partes de 22, 3, 20 y 35 min |
| El consumer en Go | partes de 15, 40 y 90 min |
| Los servidores MCP | no se cronometraron |

**No los sume para comparar.** Algunos cuentan la espera por el responsable del proyecto, y otros no. Las especificaciones del consumer en Rattle no se cronometraron, ni la mayoría de sus partes. Las correcciones posteriores no están aquí. El mismo asistente escribió los tres consumers, a partir de las mismas decisiones, cuando los clientes en Rattle ya estaban listos.

**Para verificar todas las pruebas formales de nuevo** son 8 min 52 s en la mini PC, con la caché del proyecto vacía. Un módulo solo tarda de 3 a 17 segundos.

## El lenguaje, visto desde este proyecto

Rattle es una vista previa de investigación, y solo tenía un commit cuando empezó el proyecto. Esto es lo que vio un proyecto, y no un veredicto.

| | Lo que ayudó | Lo que estorbó |
|---|---|---|
| Aprenderlo | La primera prueba formal pasó después de unas ocho rondas, en diez minutos | Algunos nombres solo se encuentran probando, como el que tiene un slice prestado en una especificación |
| Escribir pruebas formales | En el servidor MCP, "la táctica estándar probó casi todo" | Un orden de paréntesis costó 45 minutos, y un lema con demasiados casos se tuvo que cortar en tres |
| Tiempo de compilación | Un comando dice en segundos lo que falta demostrar | Cada carpeta nueva demuestra otra vez toda la biblioteca estándar, en casi 6 minutos |
| Errores del compilador | Una vez, una definición equivocada a propósito hizo que dijera un nombre que ningún documento tenía | Un nombre que falta se rechaza sin importar lo que haga el código, así que 7 de los errores puestos a propósito decían poco, y se rehicieron |
| Bibliotecas | La estándar ya escribe un número en decimal, con su prueba formal | No hay Kafka, PostgreSQL, JSON, SHA-256 ni Base64: este proyecto los escribió |
| El programa | 28 MiB de memoria, 0,18 MB de imagen, y el menor tiempo fuera de guardar | El triple del procesador de Go |

**Lo que todavía le falta, para un proyecto como este:** una versión con número y un programa listo para descargar, más bibliotecas, y una manera de demostrar cuánta memoria y cuánta pila usa un programa. Un programa demostrado todavía puede quedarse sin pila.

## Lo que se necesita para repetir esto

**El compilador.** El README de Rattle pide de 4 a 6 horas en 12 núcleos con 32 GiB de memoria. En la Fase 0, dos máquinas lo construyeron:

|  | Contenedor en la nube | Mini PC |
|---|---|---|
| Procesador | 4 núcleos | 6 núcleos, 12 hilos |
| Memoria | 15 GiB, y 16 de swap | 61 GiB |
| Tiempo | 5 h 42 min | 3 h 42 min |

La de la nube tenía un tercio de los núcleos y menos de la mitad de la memoria que pide el README. Las dos hicieron el mismo compilador, byte por byte. Para verificar las pruebas formales sin construirlo, hay una [imagen pública con el compilador](adr/0063-an-image-with-the-compiler.es-419.md).

**Las nueve ejecuciones.** Cualquier persona puede repetirlas con las imágenes públicas y el programa de abajo. Pero las imágenes son para x86-64, otra máquina da otros números, y el catálogo se tiene que descargar de nuevo, con `scripts/capture_catalog.py`. El USGS lo corrige todo el tiempo, así que la carga no será idéntica. El programa necesita Linux con systemd y GNOME, para mantener la computadora despierta, y `--sums` con un archivo que tenga el SHA-256 del catálogo nuevo. Las imágenes, en `ghcr.io/nielsencampos/`, con la etiqueta `phase6-pre-rehearsal`:

```text
tremor-consumer-go      sha256:eb12331037733e068db5ea0ca5610000454717b14289168420db59c4590d322f
tremor-consumer-python  sha256:86fe11f38db9a7f3a53629a4a6d6166ba31c46c509e65673ef3e20c8c3be5b71
tremor-consumer-rattle  sha256:f0e08f6b77cdddf08e027063e455e74f5b39456366ae363fc5e93afeb08c00c7
```

**Con una ejecución de cada uno, ¿cuánto se podría ver?** Que Rattle es el tercero, y poco más. En los dos ensayos, con una ejecución de cada uno, el orden fue el mismo que aquí: Go, Python, Rattle. Pero el 2% entre Go y Python es lo que Go cambia por sí solo, así que una ejecución de cada uno no basta para confiar en esa parte. El tamaño también cambió: Rattle tardó 9% más que Go en el primer ensayo, con imágenes anteriores, 5% más en el segundo, y 8% más aquí. Esto vale para esta máquina y esta carga.

## Lo que esto no es

- **No es para producción.** Es un laboratorio, sin promesa de estabilidad ni de seguridad. Ningún especialista en infraestructura, DevOps o seguridad lo revisó, así que nadie debe usarlo en producción sin eso.
- **No está demostrado como un todo.** Las pruebas formales cubren lo que dicen los contratos, en `rattle/`. El [README](../README.es-419.md) tiene la lista. Lo que PostgreSQL hace con el SQL, y lo que va al log, solo tiene tests.
- **No es una comparación de lenguajes.** Son tres programas, para una tarea, del mismo autor. Go y Python son lo que el responsable del proyecto usaría para entregar un servicio como este. Rust y Java también sirven, y quedaron fuera para que quepa en una persona y una mini PC.

**Lo que nunca se probó:** un consumer que trabaja durante días, un corte de energía, más de un broker de Kafka, una red entre máquinas, y el tiempo de Kafka a la tabla con el producer en vivo. Nadie comparó tampoco las tablas con la API del USGS: "nada se perdió" es sobre lo que estaba en Kafka.

## El programa de las nueve ejecuciones

Quedó fuera del repositorio, ya que [nada de lo que se ejecuta cambia](adr/0073-nothing-that-runs-changes.es-419.md). Usa `scripts/rehearse.py` como está. Este es el texto completo:

```python
"""The nine runs of Phase 7: three cycles of the three public images, in one Kafka and one
PostgreSQL, each run with a schema of its own. The parts come from `scripts/rehearse.py`, unchanged.

What is different from it: the order changes in each cycle, a write counts once, and not once in
each layer of the disk, and the computer cannot go to sleep. In `python/` of the repository:

    PYTHONPATH=../scripts uv run --env-file ../.env python nine_runs.py CATALOG --out FOLDER

The folder has to be empty. PostgreSQL stays there at the end, with the nine schemas. It leaves with
1 if something is wrong in any run, or if the tables of two runs are not equal.
"""

import argparse
import contextlib
import json
import re
import signal
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg

import rehearse
from compare_consumers import Failed
from real_kafka import COMPOSE, broker, docker, image

ORDER = ("go", "python", "rattle"), ("python", "rattle", "go"), ("rattle", "go", "python")
NAME = "tremor-nine-runs"
SECTOR = 512


def written_once(container: str) -> tuple[int, int]:
    """
    Asks Docker what a container has used, as `used` of the rehearsal, but takes only the layer of
    the disk with the most writes: the layers have the same bytes.

    Args:
        container (str): Its name.

    Returns:
        tuple[int, int]: The time of processor, in ns, and the bytes written to disk.

    Raises:
        OSError: If Docker does not answer.
        KeyError: If the container is not running.
    """
    with contextlib.closing(rehearse.DockerSocket("localhost", timeout=30)) as line:
        line.request("GET", f"/containers/{container}/stats?stream=false&one-shot=true")
        found = json.loads(line.getresponse().read())
    layers = Counter[tuple[int, int]]()
    for one in found["blkio_stats"]["io_service_bytes_recursive"] or []:
        if one["op"].lower() == "write":
            layers[one["major"], one["minor"]] += one["value"]
    return found["cpu_stats"]["cpu_usage"]["total_usage"], max(layers.values(), default=0)


def disk() -> Path:
    """
    Finds the disk where Docker keeps its files, under all the layers.

    Returns:
        Path: The file where Linux counts what is written in it.

    Raises:
        RuntimeError: As in `docker`.
        CalledProcessError: If Linux does not know the folder.
        Failed: If there is not exactly one disk.
    """
    root = docker("info", "--format", "{{.DockerRootDir}}").strip()
    place = subprocess.check_output(["findmnt", "-no", "SOURCE", "--target", root], text=True)
    layers = subprocess.check_output(["lsblk", "-nslo", "NAME,TYPE", place.strip()], text=True)
    disks = [line.split()[0] for line in layers.splitlines() if line.split()[1] == "disk"]
    if len(disks) != 1:
        raise Failed(f"the files of Docker are in {disks}, and not in one disk")
    return Path("/sys/block") / disks[0] / "stat"


@dataclass
class OneOfNine(rehearse.Run):
    """One run, which knows its cycle and the disk of the machine."""

    cycle: int
    counter: Path

    @property
    def schema(self) -> str:
        """
        Names its schema, which also names its files.

        Returns:
            str: The name.
        """
        return f"{self.consumer}_{self.cycle}"

    def on_disk(self) -> int:
        """
        Reads what the whole machine has written to the disk.

        Returns:
            int: The bytes, since the machine started.
        """
        return int(self.counter.read_text().split()[6]) * SECTOR

    def watch(self, admin: psycopg.Connection) -> dict[str, int]:
        """
        Measures as the rehearsal does, and also what the whole machine wrote meanwhile.

        Args:
            admin (psycopg.Connection): The connection of the administrator.

        Returns:
            dict[str, int]: The last measure.

        Raises:
            Failed: As in `Run.watch`.
            OSError: As in `Run.watch`.
        """
        before = self.on_disk()
        last = super().watch(admin)
        return last | {"machine_written_bytes": self.on_disk() - before}


@contextlib.contextmanager
def awake() -> Iterator[subprocess.Popen[bytes]]:
    """
    Keeps the computer from going to sleep, for `systemd` and for GNOME. It ends with this program,
    also if it is killed, since `cat` ends when nobody holds its input.

    Yields:
        subprocess.Popen[bytes]: What keeps it awake.

    Raises:
        Failed: If one of them does not have it in its list after 10 seconds.
    """
    system = ["systemd-inhibit", "--what=sleep:idle", f"--who={NAME}", "--why=it measures"]
    desktop = ["gnome-session-inhibit", "--inhibit=suspend", f"--app-id={NAME}"]
    command = [*system, "--mode=block", *desktop, "--reason=it measures", "cat"]
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL) as holder:
        lists = (["systemd-inhibit", "--list", "--no-pager"], ["gnome-session-inhibit", "--list"])
        end = time.monotonic() + 10
        while not all(NAME in subprocess.check_output(one, text=True) for one in lists):
            if time.monotonic() > end or holder.poll() is not None:
                raise Failed("nothing keeps the computer awake")
            time.sleep(0.2)
        yield holder


def one_run(run: OneOfNine, holder: subprocess.Popen[bytes]) -> dict[str, Any]:
    """
    Does one run. A problem in it does not stop the next ones.

    Args:
        run (OneOfNine): The run.
        holder (subprocess.Popen[bytes]): What keeps the computer awake.

    Returns:
        dict[str, Any]: Its numbers, and under `wrong` what is wrong with them.
    """
    print(f"{run.schema} starts. Its log: docker logs -f {run.container}", flush=True)
    started = datetime.now(UTC).isoformat(timespec="seconds")
    try:
        found = run.go()
    except Exception as error:  # whatever it is, it goes to the results
        found = {"wrong": [f"{type(error).__name__}: {error}"]}
    if holder.poll() is not None:
        found["wrong"].append("the computer was free to go to sleep")
    return {"cycle": run.cycle, "started": started} | found


def compare(place: rehearse.Database, schemas: list[str]) -> dict[str, list[str]]:
    """
    Compares the tables of the first run with the ones of each other.

    Args:
        place (rehearse.Database): PostgreSQL.
        schemas (list[str]): The runs, in their order.

    Returns:
        dict[str, list[str]]: The rows that only one of the two has, for each pair.

    Raises:
        psycopg.Error: If a schema is not whole.
    """
    first, *others = schemas
    with place.admin() as admin:
        admin.execute("SET work_mem = '1GB'")
        return {f"{first} and {one}": rehearse.differences(admin, first, one) for one in others}


def nine(options: argparse.Namespace, holder: subprocess.Popen[bytes]) -> dict[str, Any]:
    """
    Downloads the images, fills the topic, does the nine runs and compares them. The results are
    written after each run.

    Args:
        options (argparse.Namespace): The options of the command line.
        holder (subprocess.Popen[bytes]): What keeps the computer awake.

    Returns:
        dict[str, Any]: The results.

    Raises:
        Failed: As in `check_sum` and `disk`, and if Docker does not count the bytes written.
        Exception: As in `rehearse`, before the first run.
    """
    consumer, servers = rehearse.split_processors()
    found: dict[str, Any] = {
        "catalog": {
            "file": options.catalog.name,
            "sha256": rehearse.check_sum(options.catalog, options.sums),
        },
        "machine": rehearse.machine()
        | {"consumer_processors": consumer, "server_processors": servers},
        "order": ORDER,
        "runs": {},
    }
    counter = disk()
    postgres = re.findall(r"image: (postgres:\S+)", COMPOSE.read_text(encoding="utf-8"))
    for one in (*rehearse.IMAGES.values(), image(), *postgres):
        docker("pull", "--quiet", one)
    with broker("nine", host=True) as kafka, rehearse.database(servers) as place:
        docker("update", f"--cpuset-cpus={servers}", kafka.name)
        with place.admin():
            if not rehearse.used(place.name)[1]:
                raise Failed("Docker does not count the bytes written here")
        records, malformed = rehearse.fill(kafka, options.catalog)
        found["catalog"] |= {"records": records, "malformed": malformed}
        place.stays = True
        for cycle, names in enumerate(ORDER, 1):
            for name in names:
                run = OneOfNine(name, kafka, place, records, consumer, options.out, cycle, counter)
                found["runs"][run.schema] = done = one_run(run, holder)
                keep(found, options.out)
                print(f"{run.schema}: {json.dumps(done, indent=1)}", flush=True)
        found["differences"] = compare(place, list(found["runs"]))
        keep(found, options.out)
    return found


def keep(found: dict[str, Any], out: Path) -> None:
    """
    Writes the results as they are now.

    Args:
        found (dict[str, Any]): The results.
        out (Path): The folder.
    """
    (out / "results.json").write_text(json.dumps(found, indent=1) + "\n", encoding="utf-8")


def main() -> int:
    """
    Does it all, and says if something is wrong.

    Returns:
        int: The exit code: 0, or 1 if something is wrong.

    Raises:
        Failed: As in `nine` and `awake`, and if the folder of the results is not empty.
        Exception: As in `nine`.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--sums", type=Path, default=rehearse.SUMS)
    options = parser.parse_args()
    options.out.mkdir(parents=True, exist_ok=True)
    if any(options.out.iterdir()):
        raise Failed(f"{options.out} has results already, and nobody writes over them")
    with awake() as holder:
        found = nine(options, holder)
    wrong = [f"{name}: {one}" for name, run in found["runs"].items() for one in run["wrong"]]
    wrong += [f"{pair}: {one}" for pair, rows in found["differences"].items() for one in rows]
    print("\n".join(f"WRONG: {one}" for one in wrong) or "ok: the nine left the same tables")
    return 1 if wrong else 0


if __name__ == "__main__":
    # The parts of the rehearsal ask this module for it, so they count each write once too.
    rehearse.used = written_once
    # So that a SIGTERM to this program also takes away the containers.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    sys.exit(main())
```
