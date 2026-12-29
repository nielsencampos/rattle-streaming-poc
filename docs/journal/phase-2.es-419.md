# Diario de la Fase 2: el codec de Kafka

[English](phase-2.md) · [Português (Brasil)](phase-2.pt-BR.md) · **Español (Latinoamérica)**

Qué se intentó, qué se trabó, cómo se resolvió y cuánto tiempo llevó. Un asistente de IA hace el trabajo, en la mini PC del mantenedor, donde se construyó el compilador de Rattle en la Fase 0. Así que los tiempos son de esa máquina. Las líneas y los tiempos de cada módulo están en las [métricas](../metrics.es-419.md).

## Antes del primer pull request

23/12/2026. Las verificaciones vinieron primero, sin cambiar nada en el proyecto.

- **El compilador es el de la Fase 0.** Su SHA-256 sigue siendo `f33002fb…5747e0`, y `~/rattle` está en el commit fijado, sin ningún cambio.
- **Faltaba Bazel.** La mini PC construyó el compilador con Cargo, como lo hace el bootstrap, y la Fase 0 probó `here` en el contenedor. Así que esta máquina nunca tuvo Bazel. Con la aprobación del mantenedor, el Bazel 9.3.1 oficial, la versión de `rattle/.bazelversion`, fue a `~/.local/bin`, verificado por el SHA-256 de su release.
- **La primera prueba de `here` aquí llevó 5 min 41 s,** con la caché vacía. Casi todo fue la biblioteca: solo el teorema de `core` llevó unos 4 minutos. La prueba de `here` en sí lleva segundos. Bazel descargó el Rust que fija Rattle, unos 800 MB, y no compiló nada con él: las reglas usan el compilador de `~/rattle` tal como está.
- **Faltaba el Python del proyecto.** El `.python-version` pide 3.13.18, y el uv de esta máquina, 0.12.23, no conoce esa versión. El CI usa uv 0.14.0. Las verificaciones locales corrieron con Python 3.13.16, que el `pyproject.toml` acepta, y el CI verifica con 3.13.18.

## Pull request 1: un comando para las pruebas

23/12/2026.

**Qué se hizo.** `scripts/check_rattle.sh` prueba todo lo que hay en `rattle/` y escribe el resumen para pegar en un pull request. Antes de Bazel, verifica que el compilador y el commit de Rattle sean los fijados. `scripts/scan_rattle.py` busca lo que una prueba terminada no puede tener: un hueco, un axioma, `sorry`, o una prueba saltada. No necesita el compilador, así que el CI también lo corre. Las dos skills de revisión ahora saben qué buscar en Rattle.

**Qué se trabó, y cómo se resolvió.**

- **Con la caché, el resumen no decía nada.** El primer resumen no tenía la línea de Bazel, y el script fallaba sin mensaje. Bazel escribe `1 process` cuando nada corrió, y el script buscaba `processes`. Ahora el resumen dice cuántas acciones corrieron, y que Bazel reutiliza el resultado de una acción cuyas entradas no cambiaron.
- **Los tipos de los objetivos tienen otros nombres.** Un `rattle_binary` es una `_binary rule` para `bazel query`, y cada crate también crea objetivos `.dev` y `.tests`. La lista de objetivos del resumen deja esos dos afuera.

**Roto a propósito.** `here` se cambió para salir con 0 con cualquier respuesta. El script falló en 2 segundos, con el error de la prueba, y el archivo volvió a ser lo que era.

## Pull request 2: los bytes en la red

23/12/2026. Notas de laboratorio: cada intento, en orden, con lo que mostró. De las 23:54 a las 00:14 UTC, del primer archivo al commit, con la revisión del pull request 1 en el medio.

**Estudiado antes.** La guía de Rattle y su ejemplo de zlib. Ahí, un parser es una función en AnTT de los bytes a un valor y los bytes después de él, o nada. Un lector recibe `&mut &[u8]`, y su contrato es `result leaving input.new ≡ spec input.old`. La biblioteca ya prueba `split_first_chunk`, `split_at_checked` y `from_be_bytes`, así que un lector de dos bytes tiene tres líneas.

**Los intentos.**

| # | Qué | Resultado |
|---|---|---|
| 1 | Solo `read_u8` y `read_u16` | `.dev` en 1,4 s, `build` en 2,9 s, sin ninguna respuesta a mano |
| 2 | `read_u16` con little-endian, a propósito | Rechazado: el objetivo `returns` quedó abierto |
| 3 | Todos los lectores y escritores de tamaño fijo, y `read_bytes` | Un error: una cláusula escribió el `none` de la especificación, y no `None`. Después, probado, de nuevo sin respuesta a mano |
| 4 a 6 | Varints, leídos y escritos por una recursión que sigue la especificación | Tres ejecuciones para encontrar los nombres de las medidas: `read_groups-size-type`, una función de los argumentos |
| 7 | Los objetivos que quedaron | Dos: un límite para `128 ^ most`, y el `++` en el escritor. Un lema y dos leyes de listas en el tactic por defecto |
| 8 | Lo mismo | Los argumentos implícitos van por nombre, `{n = 128}`. Después, probado en 3,1 s |
| 9 a 11 | Lemas en `lemmas/` | Una línea `mod` va arriba de todo en su archivo. Los lemas pasarían a importar el archivo que los lista, así que las definiciones pasaron a `specs/Wire.antt` antes de intentarlo |
| 12 a 14 | Idas y vueltas de tamaño fijo, con y sin signo | `grind` prueba cada una, una vez para cada signo de un número con signo: con un número como tamaño, los bytes se calculan hasta el final. La biblioteca de Rattle prueba `of_big_endian (big_endian 8 n) ≡ n` con `omega`, por el mismo motivo |
| 15 a 17 | Ida y vuelta de los varints, por inducción | `omega` no veía una hipótesis ligada como `_`: necesita un nombre |
| 18 a 20 | Zigzag, y los varints como cadenas de los lemas | Probado |

**Roto a propósito.** Cada cambio solo, y después deshecho. El build rechazó los ocho:

- Un lema falso: una ida y vuelta de dos bytes, para valores por debajo de 2 elevado a 17.
- Un escritor que olvida el bit de arriba de un grupo.
- Un varint con el signo equivocado.
- Un varint sin signo que acepta 35 bits.
- Un `read_u32` que no avanza la entrada.
- Un `read_bytes` que devuelve la entrada entera.
- Un varint de hasta 6 bytes.
- En el primer intento, little-endian.

**Errores que dicen por qué.** La sesión principal pidió errores que el log de la Fase 5 pueda usar: un caso para cada falla, con los valores que importan. Los lectores daban `None` para cualquier falla, así que ahora dan `Result<T, Error>`. La especificación dice qué error viene, con qué valores: `Short` con los bytes pedidos y los que quedaban, `VarintTooLong`, y `VarintTooLarge` con los bits. Fueron tres ejecuciones, y ninguna prueba creció: el tactic por defecto sigue respondiendo todo. Los defectos se plantaron de nuevo, con dos más sobre los errores: el caso equivocado, y una cuenta equivocada de los bytes que quedaban. Los nueve fueron rechazados.

**El formato contra el de Kafka.** Las pruebas dicen que leer deshace lo que se escribió. Un error hecho de la misma forma en los dos lados pasaría. Por eso, los tests usan los varints de los tests del propio Kafka, el `ByteUtilsTest` de Kafka 4.4.0: 14 varints sin signo, 21 varints y 43 varlongs, cada uno escrito como esos bytes y leído de vuelta. Un byte cambiado a propósito hizo fallar el test.

**Una diferencia con Kafka, a propósito.** El decodificador de Kafka guarda los bits de abajo del último byte de un varint y descarta el resto, así que `ff ff ff ff 1f` es un varint válido para él. Ningún valor que Kafka escribe tiene esos bits, y el nuestro los rechaza. Un test lo muestra, y la [decisión 14](../adr/0014-a-reader-that-says-why.es-419.md) dice por qué.

**La revisión del pull request 1.** La sesión principal encontró tres brechas en las verificaciones. Cada una se mostró fallando antes de la corrección:

- `proved = 0`, `proved = P` y `proves_on_build = None` pasaban la búsqueda: tres tests nuevos fallaron antes de la corrección. Ahora cualquier cosa que no sea `True` falla, también un valor entre comillas, que la búsqueda convierte en espacios. Este último se le escapó a la primera corrección.
- En un archivo `.rt`, un carácter como `b'"'` abría un texto falso y escondía el código hasta las próximas comillas. Dos tests nuevos fallaron antes de la corrección.
- Un objetivo marcado como `manual` aparecía como probado, aunque `bazel build //...` lo salta. Un objetivo hecho para eso pasó la verificación, y ahora falla. En el camino: las reglas de Rattle también marcan los tests de cada crate como `manual`, así que nunca se construían. El script ahora los construye por nombre.

### La revisión del pull request 2

La sesión principal aprobó el código y pidió textos antes del merge: inglés simple en cada función pública, la regla en `CLAUDE.md` y en la skill de revisión, y una lectura del pull request entero como si fuera de otra persona. Solo cambiaron comentarios y docs. Ningún código, contrato, especificación ni prueba.

**Qué dice ahora cada función pública.** Qué recibe, qué devuelve, cuándo falla y con qué error, y qué pasa con `input` u `out`. Quien no lee AnTT puede verificar la función con ese texto. Rattle no tiene un formato propio para esto: su biblioteca escribe frases simples. Así que cada función tiene cuatro líneas cortas: `Takes`, `Gives`, `Errors`, e `input` u `out`.

**Dos cosas que los contratos no dicen, ahora escritas.**

- Después de un error, el contrato de un lector no dice nada sobre `input`. Hoy un lector de tamaño fijo lo deja donde estaba, y un varint lo deja después de los bytes que leyó, pero nada de eso está probado. Los textos dicen solo que no se promete nada, y que quien llama lo descarta, como ya dice la decisión 14.
- En `here`, el contrato prueba qué quiere decir el código de salida 0. Qué quieren decir 1 a 5 es solo el código, que `check_here.py` prueba para 0, 2, 4 y 5. El texto lo dice.

**Mis propios errores, encontrados en la lectura.**

- Las métricas de `wire` se contaron antes de los últimos comentarios: 101 líneas de especificación, 140 de prueba y 189 de tests, cuando `wc -l` daba 106, 153 y 192. La sesión principal lo encontró primero.
- El diario decía "unos 25 minutos" para el trabajo. Las notas dan de las 23:54 a las 00:14 UTC, con la revisión del pull request 1 en el medio.
- El diario decía que los lemas no pueden importar el archivo que los lista. Eso nunca se intentó: las definiciones se movieron antes.
- Decía que cada ida y vuelta de tamaño fijo es una llamada de `grind`. Las con signo llevan dos, una para cada signo.
- Atribuía solo a los caracteres los cinco tests que fallaron antes de la corrección de la búsqueda. Tres eran sobre `proved`, y dos sobre caracteres.
- Cuatro comentarios no eran del todo verdad o faltaban: el formato de un varint estaba encima de la definición equivocada, el zigzag no decía en qué sentido, `varint_bytes` no decía que un valor demasiado grande sale cortado, y `zigzag_fits_64` no tenía ninguno.

**La disposición de `rattle/`.** La sesión principal pidió 100 columnas, como en el Python, con los formateadores del propio Rattle. Solo podía cambiar la disposición, nunca lo que dice el código.

- `rattle_format`, de `tools/format` de Rattle, se construye desde nuestro módulo, sin cambiar nada en `~/rattle`. Ya estaba en la caché de Bazel. Formateó los tres archivos `.rt` en 3 ms y no rechazó ninguno. Su ancho es 100, pero corta algunas llamadas antes, como `rustfmt`: los vectores largos de los tests quedaron en cuatro líneas cada uno, y los `if` de una línea se abrieron.
- `antt fmt` leyó solo 4 de los 8 archivos `.antt`. Corta las líneas según las fijezas de los operadores, que lee en cada módulo importado. Nuestras pruebas importan `RattleGenerated.Prelude` y `Rattle.CRATE.crate.needs`, y la especificación de `wire` importa `Rattle.wire.types`, y esos módulos los crea el compilador: ningún archivo los tiene. En los 4 que leyó, quitó tres líneas en blanco y ordenó una lista de importaciones.
- Al empezar había 88 líneas de más de 100 caracteres, y no las 42 de la revisión: 46 más venían de mis propios comentarios, que había cortado en 110. Después de los dos formateadores, 20 líneas de código se cortaron a mano.
- Sin espacios ni comentarios, cada archivo es igual al de antes, salvo el orden de los nombres en esa lista de importaciones. Después, las pruebas y los tests pasaron de nuevo.
- `scan_rattle.py` ahora falla con una línea de más de 100 caracteres. Cuenta caracteres, no bytes, y un test tiene una línea de 100 caracteres, casi todos `ℕ`, que ocupa tres bytes. `check_rattle.sh` también verifica la disposición, en menos de un segundo. Un `.rt` y un `.antt` dispuestos mal a propósito lo hicieron fallar.
- Error mío: primero corté los comentarios línea por línea, lo que dejó pedazos como "end too" solos en una línea. Los hice de nuevo por párrafo. Después, una búsqueda de líneas con un número impar de comillas invertidas encontró dos fragmentos de código cortados por la mitad, y dos intervalos cortados de forma que "- 1" parecía un ítem de una lista.

La revisión de todo esto encontró dos cosas en mi propio script. Sin el `antt` del build de Rattle, la verificación de la disposición leía 0 de 8 archivos y pasaba: se mostró al correr su función con una carpeta que no existe. Ahora se detiene con un mensaje claro. Y cuando la disposición estaba mal, el script se detenía antes de borrar su copia de los archivos, que quedaba en `/tmp`: la de la prueba anterior todavía estaba ahí. Ahora la copia desaparece siempre que el script termina.

Las líneas se contaron de nuevo al final de todo, después de los textos y la disposición: `wire` tiene 459 líneas de programa y 238 de tests, 120 de especificación y 159 de prueba, y `here` tiene 57, 53 y 70. Los comentarios y las líneas más cortas explican el aumento.

## Pull request 3: CRC32C

23/12/2026. Notas de laboratorio, en orden.

**La definición primero, verificada antes de cualquier código.** El RFC 3720, en la sección 12.1, define el CRC32C como una división de polinomios sobre GF(2) por 0x1_1EDC_6F41, y el apéndice B.4 tiene 5 ejemplos. El texto dice que el bit 7 de cada byte va primero. Un programa corto en Python leyó la definición de las dos formas: con el bit 7 primero no sale ninguno de los 5 ejemplos, y con el bit 0 primero salen los 5, y E3069283 para "123456789". Así que la especificación sigue los ejemplos, como Kafka, y su comentario lo dice. La especificación es esa división, un coeficiente por vez, como un registro de 32 bits.

- `lemmas/Vectors.antt` hace que el verificador calcule los 6 ejemplos solo a partir de la definición, sin ningún código. La primera ejecución rechazó el `bit_xor` de `native.Bits`, donde es privado: viene de `Prim.Native.Nat`. Dos ejemplos necesitaron `unfolding replicate`.
- Roto a propósito: con el generador del CRC32 común, `0xEDB88320`, los 6 ejemplos fallaron. Con E3069284 como esperado, el build rechazó.
- El mantenedor aprobó la especificación. La sesión principal la había comparado con una división de polinomios independiente y con la biblioteca de Google, en 5.000 mensajes aleatorios. Desde entonces, solo cambió su primer comentario, para citar la sección 12.1 y el apéndice B.4. Sin los comentarios, su texto es igual al aprobado.

**La tabla, y la prueba que la une a la definición.**

| # | Qué | Resultado |
|---|---|---|
| 1 | El código: una tabla de 256 números, y un bucle de un byte por vez | El tactic por defecto probó el bucle y el resultado, con su invariante. Quedó un objetivo: que la tabla hace lo que hacen 8 pasos de la división |
| 2 | El plan, con huecos: un paso es lineal para el xor, y 8 pasos sobre un múltiplo de 256 solo dividen por 256 | Los huecos mostraron lo que necesitaba cada parte |
| 3 | Los cuatro lemas | Todos pasaron en la primera ejecución: `grind` probó la linealidad de un paso, con las leyes del xor |
| 4 a 8 | Darle nombre a la tabla en una prueba | Es `TABLE-value`, en `Rattle.crc32c.crate.contracts`. Antes se probaron otros cuatro módulos. El archivo necesita el encabezado del objetivo, y el nombre lleva un nivel |
| 9 | Las 256 entradas contra la definición | `table_is`, por `refl`: el verificador calcula las 256 entradas |
| 10 a 14 | Leer una entrada, y la respuesta al último objetivo | Un error: había que escribir el nivel de `table_is`. Después, probado en 2,6 s |

**Roto a propósito**, cada cambio solo, todos rechazados: una entrada equivocada (la primera que no es cero, y la última), dos entradas intercambiadas, un corrimiento de 7, un índice módulo 255, un registro que empieza en 0, sin el complemento al final, y un bucle que salta los bytes cero.

**Puesto a prueba en el código compilado**, 5 tests: los 5 ejemplos del RFC 3720, "123456789", ningún byte, que da 0, y el ejemplo del `Crc32CTest` del propio Kafka 4.4.0, "Some String", que da 608512271. Un valor equivocado, a propósito, hizo fallar el test.

**Kafka.** Kafka 4.4.0 calcula el CRC32C con el `java.util.zip.CRC32C` de Java, sobre los bytes de un batch desde su campo `attributes` hasta el final. El pull request 6 lo necesita.

## Pull request 4: encabezados y ApiVersions v3

23/12/2026. Notas de laboratorio, en orden.

**Las fuentes primero.** El sitio de Kafka ahora arma sus páginas con JavaScript, así que cada regla vino del repositorio, en la tag 4.4.0: los esquemas JSON de los mensajes, `Type.java` para los textos y arrays compactos, `TaggedFields.java` y el generador de los lectores, `MessageDataGenerator.java`, para los tagged fields, y `ApiVersionsResponse.parse` para un broker que no acepta la versión 3.

**Bytes reales.** `scripts/capture_kafka.py` arma el pedido a mano a partir de los esquemas y lo envía al Kafka de nuestro Compose, en un proyecto aparte, que se baja después. Compose pide las contraseñas de PostgreSQL incluso para levantar solo Kafka, así que valores descartables fueron en el ambiente de ese único comando. La respuesta tiene 734 bytes: 77 API, Fetch de 4 a 18, Metadata de 0 a 13, ListOffsets de 1 a 11 y ApiVersions de 0 a 5, como en el plan, y los tagged fields 0, 1 y 2, que este cliente no conoce.

**La especificación, mostrada antes de la prueba.** El mantenedor la aprobó con dos cambios, ambos verificados en las fuentes: el código de error 35 detiene al lector con `UnsupportedVersion`, y el comentario sobre las tags en orden dice que el lector que Kafka genera para este mensaje no las verifica.

**Las pruebas.**

| # | Qué | Resultado |
|---|---|---|
| 1 a 3 | Tamaños compactos y tagged fields, con las tags en orden creciente | El tactic por defecto los probó solo. Tres defectos plantados: todos rechazados |
| 4 a 6 | El pedido | Dos leyes de listas en el tactic por defecto, después probado solo |
| 7 a 9 | La respuesta | Cada lector necesitaba "tamaño de la entrada como mucho el total". Calcular la posición como el total menos el tamaño, o 0, como hace la resta de la especificación, quitó eso. Después quedó un objetivo: la recursión que junta las API |
| 10 a 13 | Ese objetivo | Un lema, `after_one`, y una respuesta de ocho pasos |
| 14 a 25 | La ida y vuelta de la respuesta | `grind` falló seis veces. La causa: en AnTT, `++` agrupa a la izquierda, `a ++ b ++ c` es `(a ++ b) ++ c`. Con piezas que se calculan, como `big_endian`, no importa. Con piezas que no se calculan, como los bytes de una cuenta, importó. Todos los enunciados agrupados a la derecha, y un lema que reagrupa, lo resolvieron. Unos 45 minutos |
| 26 | La ida y vuelta del pedido | Agrupada a la derecha desde el principio: pasó en la primera ejecución |

**El punto ciego de los 24 GiB.** El mantenedor pidió que una cuenta enorme de API no reservara memoria, y que un test lo mostrara. El decodificador usaba `Vec::new()` y un `push` por cada API, y un test con una cuenta de 2^32 - 2 pasó. Entonces el código se cambió a propósito a `Vec::with_capacity(count)`, que pide unos 24 GiB. La prueba pasó, ya que el contrato no dice nada sobre memoria. El test pasó también, ya que Linux reserva sin quejarse memoria que todavía no se usa, así que el test solo mostraba que el lector se detiene rápido. Los lectores generados de Kafka rechazan una cuenta por encima de los bytes que quedan, antes de reservar memoria, y el mantenedor eligió esa regla: `TooMany`, para la cuenta de API y de tagged fields, después de la verificación del `null`. Ahora está probado que una cuenta por encima de los bytes que quedan se rechaza. Que no se reserva nada más es solo la lectura del código: un `Vec::with_capacity(count)` antes de esa verificación pasaría igual la prueba. La misma regla vale para los próximos mensajes de la fase.

**Roto a propósito**, cada cambio solo. Con las pruebas encendidas, 17 cambios, todos rechazados: 3 en las piezas compactas; versión 2 en el pedido, el `client_id` como compacto, sin tags después del encabezado, un tamaño equivocado; el error 35 sin verificar, bytes sobrantes aceptados, las tags de una API sin saltar, la versión más baja intercambiada con la más alta, el campo equivocado en un error, un array `null` leído como vacío; y cuatro en `TooMany`, sin la verificación o rechazando una cuenta igual a los bytes que quedan. Con las pruebas apagadas, el encabezado leído como versión 1: el test con la respuesta real falló, con otros 6.

**Puesto a prueba**, 12 tests: el pedido es, byte a byte, el que respondió el broker; la respuesta real; cada uno de sus 734 prefijos es un error; los bytes del error 35 que dio la sesión principal; una tag desconocida; tags repetidas o menores; los datos de una tag demasiado largos; un array `null`; una cuenta enorme; los dos lados del límite, para las API y para las tags; y un byte después del final.

**El agujero de la pila.** La sesión principal encontró un segundo punto ciego, y este sí era un agujero en el decodificador. Las API y los tagged fields se leían por recursión, una llamada por cada uno, y cada llamada gasta pila. Una respuesta válida con 60.000 API, de 7 bytes cada una, agotó la pila en el test, "ran out of room"; con 40.000, pasó. La prueba no lo vio, y no podía: el `THREAT_MODEL.md` de Rattle dice que un programa probado todavía puede quedarse sin pila. Las tags pasaron con 3 millones, pero solo porque el compilador cambió la última llamada por un salto, lo que nada promete. Así que las dos ahora son bucles con invariante: lo que se leyó, más lo que falta desde aquí, da lo que daba leer todo desde el principio. La especificación no cambió. El tactic probó casi todo solo. Respondidos a mano: la vuelta del bucle de las API, con `after_one` de nuevo, y el error en los datos de una tag, por medio de tres lemas pequeños, ya que `grind` se detuvo en su propio límite con todos los hechos del bucle al alcance. Los tests con un millón de API y con un millón de tagged fields pasan en 0,2 s. Corridos sobre el código recursivo viejo, el millón de API falló con "ran out of room", y el millón de tags pasó. Cuatro defectos plantados en los bucles, todos rechazados. Ahora está probado que el decodificador nunca entra en pánico. Que no se quede sin pila son los tests y la lectura del código. La regla está en `CLAUDE.md` y en la skill de revisión: ninguna recursión cuya profundidad venga de la entrada. La recursión de un varint, de como mucho 10 llamadas, se queda.

**Para la Fase 5.** El `tools/stack-depth` de Rattle verifica, sin correr nada, que la pila de un programa tiene límite, sea cual sea su entrada. Necesita un programa probado y construido con `baseline = True`, y una lista de cada ciclo de recursión con su límite. El consumer de la Fase 5 es un programa así, así que puede usarlo. No se usó aquí: el codec es una biblioteca, y la herramienta lee un programa entero.

## Pull request 5: Metadata v4 y ListOffsets v1

24/12/2026. Notas de laboratorio, en orden.

**Las fuentes primero.** Los esquemas JSON de los dos mensajes en la tag 4.4.0, y `MessageDataGenerator.java` para las versiones que no son flexibles: encabezado de pedido v1, encabezado de respuesta v0, strings con largo `int16`, arrays con cuenta `int32`, y ningún tagged field. Cualquier largo negativo es `null`, y en un campo que no puede ser `null` es un error. Un `BOOLEAN` es verdadero para cualquier byte distinto de 0.

**Bytes reales.** `scripts/capture_kafka.py` ahora también manda Metadata v4 para `earthquakes` y para un tópico que no existe, que el broker no debe crear, y ListOffsets v1 para el offset más antiguo y el más nuevo de la partición 0. El Kafka de nuestro Compose corrió en un proyecto propio, con el tópico y 3 mensajes mandados por el productor de consola de Kafka, y se bajó después, con sus volúmenes. Solo quedaron los 4 archivos nuevos: la nueva respuesta de ApiVersions era distinta de la guardada, como se esperaba. Un lector independiente en Python leyó los 4 sin que sobrara nada: broker 1 en localhost:19092, el tópico con la partición 0, que lidera el broker 1, código de error 3 para el tópico que no existe, offset 0 para el más antiguo y 3 para el más nuevo.

**La especificación, mostrada antes de la prueba.** El mantenedor la aprobó sin cambios. La sesión principal había revisado cada campo, los valores especiales y las reglas de `null`, `BOOLEAN` y `TooMany` en el código de Kafka 4.4.0.

**Las pruebas.**

| # | Qué | Resultado |
|---|---|---|
| 1 a 2 | Las especificaciones: las piezas de las versiones que no son flexibles, después los dos mensajes | Un error: faltaba un `import` |
| 3 a 6 | Las especificaciones en las 4 respuestas reales, calculadas por el verificador sin código | Dan lo que leyó el lector en Python. Dos cambios a propósito, rechazados: el puerto 19093, y una especificación sin el campo `is_internal`, que entonces encontró bytes de más |
| 7 a 10 | El código: strings, arrays, `BOOLEAN`, los dos mensajes | La táctica probó todo menos la vuelta de los 5 bucles que juntan una `struct` cada uno. Un lema genérico, `turn`, responde los 5, cada uno a la primera |
| 11 a 18 | Las idas y vueltas: las piezas, las dos respuestas, los dos pedidos | Todas a la primera menos una: en el pedido de ListOffsets conté 8 piezas donde hay 7 |
| 19 | Las pruebas, con un índice en una lista | Cada índice pide la prueba de que el elemento existe. Una función auxiliar que devuelve `None` quitó esa necesidad |

**Las copias de los bytes.** Rattle no tiene `include_bytes!`, así que los bytes de `testdata/kafka-4.4.0/` tenían una copia en `src/captured.rt`, para las pruebas, y una más, escrita una vez a mano, en `lemmas/Captured.antt`, para los lemas sobre las especificaciones. El mantenedor pidió que la segunda copia también se revisara. Ahora `scripts/rattle_testdata.py` escribe las dos: `lemmas/CapturedBytes.antt` guarda los bytes, con el formato de `antt fmt`, y `Captured.antt` los usa por su nombre. Una prueba en Python falla si cualquier copia difiere de lo que escribe el script.

**Qué quieren decir los valores especiales.** La documentación de las funciones lo dice, y dice que viene de Kafka y no está probado: `leader_id` −1 es una partición sin líder; offset y `timestamp` solo valen con código de error 0, y vienen −1 con error; y el offset más nuevo es el del próximo mensaje, no el del último. Con 3 mensajes, la captura dio 3.

**Roturas a propósito**, una a la vez, con las pruebas activas. 13 cambios, todos rechazados: `AllowAutoTopicCreation` verdadero, versión 5, `replica_id` 0; largo negativo leído como string vacío; sin `TooMany`, y el rechazo de una cuenta igual a los bytes que quedan; solo el byte 1 leído como verdadero; el `rack` leído como string que no puede ser `null`; réplicas intercambiadas con las réplicas en sincronía; `timestamp` intercambiado con offset; cada partición guardada dos veces, que el verificador de préstamos rechazó antes de la prueba; una partición de menos; un byte de más aceptado. Y las 2 en los bytes reales, arriba.

**Puesto a prueba**, 19 pruebas: los dos pedidos de cada mensaje son, byte a byte, los que respondió el broker; las 4 respuestas reales; todo prefijo de cada una de ellas es error; un byte después del fin; largos negativos donde `null` no está permitido; los dos lados del límite de `TooMany` para cada uno de los 7 arrays: brókeres, tópicos, particiones, réplicas y réplicas en sincronía en Metadata, tópicos y particiones en ListOffsets; y un millón de elementos de cuatro maneras: un millón de brókeres, un millón de réplicas en una partición, y 250.000 tópicos de 4 particiones cada uno, en Metadata y en ListOffsets, para probar también listas dentro de listas. Todas pasan en 0,6 s. La revisión pidió el byte después del fin, el límite de los 5 arrays que no tenían prueba de él y la cuarta respuesta cortada en cada largo.

## Pull request 6: record batch v2

24/12/2026. Notas de laboratorio, en orden. El mantenedor permitió dividir Fetch en dos: este pull request lee los batches de `records`, y el próximo lee Fetch v4 alrededor de ellos.

**Las fuentes primero.** En la tag 4.4.0 las clases de los `records` pasaron a `common/record/internal`. El `ByteBufferLogInputStream.nextBatch` divide los bytes en batches y se detiene sin error en uno cortado. `DefaultRecordBatch` da la posición de cada campo, los bits de los `attributes` y el CRC32C, que cubre los bytes de los `attributes` hasta el fin. `DefaultRecord.readFrom` lee un record, y `CompletedFetch` es el consumidor que salta `records` y batches de control. `Utils.readBytes` da `null` para cualquier largo negativo.

**Bytes reales.** Un tópico `batches` con 2 batches, mandados por el productor de consola de Kafka: 5 `records` (`key = null`, `key` vacía, `value = null`, `value` vacío, un `header` con `value = null` y uno con `value` vacío), después 3. El productor de consola exige un `header` en cada línea cuando lee `headers`, así que el primer intento mandó un solo record, y el tópico se volvió a crear. Se capturaron cinco respuestas de Fetch v4: desde el offset 0, desde el offset 2, desde el fin del log, con a lo sumo 184 bytes, y para un tópico que no existe. El primer límite, 240, no cortaba nada, porque los dos batches suman 234 bytes. En el tópico que no existe, `aborted_transactions` viene vacío, y no `null`. Las capturas de Metadata y ListOffsets salieron idénticas a las guardadas, así que el script es reproducible. Su docstring ahora dice qué tiene que existir antes: los tópicos y los mensajes.

**La especificación, mostrada antes de la prueba.** El mantenedor la aprobó con las dos propuestas: en un batch cortado, el largo declarado debe llegar al menos a 49, y el cliente de la Fase 3 salta los `records` viejos y oculta los batches de control. El [ADR 16](../adr/0016-the-codec-reads-all-the-client-chooses.es-419.md) registra las dos.

**Las pruebas.**

| # | Qué | Resultado |
|---|---|---|
| 1 a 5 | La especificación | `data` y `record` son palabras reservadas en AnTT; una definición tiene que venir antes de su uso; un parámetro llamado `records` ocultaba el nombre del módulo de la especificación |
| 6 | El código | La táctica probó sola los lectores, el batch con su CRC, el record, el `header` y la mirada a lo que sigue |
| 7 a 8 | Los bucles de los `records` y de los `headers` | Respondidos con `turn`, como en el pull request 5 |
| 9 a 13 | El bucle de los batches | Su invariante guarda un límite de pasos al menos del tamaño de los bytes que quedan, así que no hace falta ningún lema sobre ese límite. Seis lemas chicos pasaron a la primera; las cuatro respuestas llevaron tres rondas |
| 14 a 20 | Las idas y vueltas: `header`, record, batch con su CRC, y el conjunto | Todas a la primera menos dos. El paso de la inducción sobre los batches pasó la profundidad de `grind`, y un lema propio lo resolvió. El CRC32C de bytes cabe en 32 bits, lo que prueba `bit_xor-lt-two-pow` |
| 21 a 23 | Un batch con CRC equivocado siempre se rechaza | `crc_checked`: cualesquiera bytes que acepte el lector de batch tienen, en los 4 bytes después del magic, el CRC32C de los bytes que siguen |
| 24 | Las especificaciones sobre los `records` reales | El verificador calcula el CRC32C de los dos batches reales y los lee. Un corte de 51 en vez de 50, y un `value` vacío en vez de `null`, se rechazaron |

**Sin `break`.** No apareció ningún ejemplo de `break` en un bucle con invariante, así que el bucle de los batches usa `ahead`, que mira lo que sigue sin leerlo: el tamaño de un batch entero, o 0. El bucle sigue mientras no sea 0.

**Roturas a propósito**, una a la vez, con las pruebas activas. 16 cambios, todos rechazados: sin revisar el CRC; el CRC sobre los bytes equivocados; magic 1 aceptado; la compresión leída de 2 bits; el bit de control leído del bit 16; `key` negativa leída como vacía; `key` de `header = null` aceptada; el rechazo de un largo de record igual a los bytes que quedan; el largo del record sin revisar; bytes después de los `records` aceptados; sin `TooMany` en los `headers`; corte con largo 48; el magic de un batch cortado sin revisar; un batch entero justo al final leído como cortado; cuenta negativa de `records` leída como 0; el delta del `timestamp` leído como varint. Y las 2 sobre los `records` reales, arriba.

**Puesto a prueba**, 16 pruebas: los dos batches reales, con cada caso de `null` y vacío; los `records` antes del offset pedido; ningún record; un batch cortado; un bit cambiado a la vez en cada una de las 113 posiciones bajo el CRC de un batch real, 904 cambios, todos `BadCrc`; un batch bueno y después uno malo, que da error y ningún record; el batch más chico; otro magic, entero y cortado; los `attributes`; las cuentas de `records` y `headers` en el límite; el largo de un record; bytes después de los `records`; un millón de `records` en un batch, un millón de `headers` en un record y un millón de batches sin `records`. Todas pasan en 1,4 s.

## Pull request 7: Fetch v4

24/12/2026. Notas de laboratorio, en orden. La especificación se aprobó con el pull request 6, y nada en ella cambió, así que no se mostró de nuevo.

**Las piezas.** El pedido: encabezado v1, `replica_id` −1, el tiempo máximo de espera, el mínimo y el máximo de bytes, el nivel de aislamiento 0, y una partición de un tópico con su offset y su máximo de bytes. La respuesta: encabezado v0, el `throttle_ms`, y para cada partición el código de error, el `high_watermark`, el `last_stable_offset`, las transacciones abortadas, un `ARRAY` que puede ser `null`, y los `records`, NULLABLE_BYTES que lee `records.rt`. Un lector nuevo en `classic.rt`: la cuenta de un `ARRAY` que puede ser `null`, también con `TooMany`. Los `records` se leen con posiciones contadas desde el inicio de la respuesta: su lector recibe como `total` la posición donde terminan.

**Las pruebas.**

| # | Qué | Resultado |
|---|---|---|
| 1 a 2 | La especificación | Faltaba un `import`, y una definición venía después de su uso |
| 3 | El código | La táctica probó sola el pedido, los lectores, los `records` y la partición |
| 4 | Los tres bucles: transacciones abortadas, particiones, tópicos | Respondidos con `turn`, como antes: todos a la primera |
| 5 a 6 | Las idas y vueltas de la respuesta | Dos lemas generales, para arrays cuyos elementos vuelven como una vista de lo que se escribió, ya que los batches enteros vuelven con corte 0. Un arreglo: una resta donde correspondía `at` |
| 7 | La ida y vuelta del pedido | A la primera, con un `grind` sobre doce piezas |
| 8 | Las especificaciones sobre las 5 respuestas reales | El verificador las lee enteras, con `records` y CRC. Una lista vacía de transacciones abortadas cambiada por `null` se rechazó |

**Roturas a propósito**, una a la vez, con las pruebas activas. 12 cambios, todos rechazados: versión 5, nivel de aislamiento 1 y `replica_id` 0 en el pedido; los dos límites de bytes intercambiados; transacciones abortadas `null` leídas como vacías; sin `TooMany` en ellas; largo −1 de los `records` no leído como `null`; las posiciones de los `records` contadas desde el lado equivocado; el `high_watermark` intercambiado con el `last_stable_offset`; los dos campos de una transacción abortada intercambiados; un byte de más aceptado; una partición de menos. Y la de las respuestas reales, arriba.

**Puesto a prueba**, 12 pruebas: los cinco pedidos son, byte a byte, los que respondió el broker; las cinco respuestas reales; todo prefijo de cada una de ellas es error; `records` con largo −1 son `null`, y con más bytes que los que quedan son error; un bit cambiado en un batch real da `BadCrc` en su posición en la respuesta; las cuentas de transacciones abortadas, particiones y tópicos en el límite; un byte después del fin; 250.000 tópicos de 4 particiones cada uno, un millón de particiones en listas dentro de una lista; y un millón de transacciones abortadas. Las 61 pruebas del codec pasan en 1,6 s.

## Pull request 8: el fin de la fase

24/12/2026. Notas de laboratorio, en orden.

**¿Pueden correr las pruebas en el CI?** Todo lo que `scripts/check_rattle.sh` prueba y testea corrió con 4 procesos, `--jobs=4`, desde cachés vacíos: un `--output_base` nuevo y un `--disk_cache` nuevo, en una carpeta temporal en el disco, ya que aquí `/tmp` vive en la memoria. Los cachés que existen quedaron como estaban. Un script sumó, cada cuarto de segundo, la memoria del servidor de Bazel, de todos los procesos debajo de él y del cliente.

| | En `main`, antes de los arreglos | Después de los arreglos |
|---|---|---|
| Tiempo total | 5 min 52 s | 5 min 56 s |
| El build, que prueba | 5 min 42 s, de los cuales 5 min 35 s en la cadena más larga | 5 min 46 s, de los cuales 5 min 17 s en la cadena más larga |
| Los tests | 2 s | 2 s |
| Pico de memoria, todos los procesos | 16,0 GiB (7 procesos) | 15,1 GiB (7 procesos) |
| Disco | 15 GiB: 7,7 GiB de salida, 7,3 GiB de caché | 15 GiB: 7,7 GiB de salida, 7,3 GiB de caché |

Casi todo el tiempo es la biblioteca estándar de Rattle: solo el teorema de `core` lleva minutos, y las pruebas de este proyecto llevan segundos. Un `runner` estándar de GitHub para un repositorio público tiene 4 CPU, 16 GB de memoria y 14 GB de disco. Las dos corridas difieren en casi 1 GiB en el pico, según las acciones que coinciden. Los dos picos quedan en 16 GiB o apenas debajo, sin margen para el sistema, y el disco supera los 14 GB, así que las pruebas, como están, no caben ahí. El mantenedor mantuvo el [ADR 8](../adr/0008-proofs-run-outside-github.es-419.md): las pruebas quedan fuera de GitHub, y el CI no cambió. Un `runner` propio, en la mini PC, cabría, pero el repositorio es público, y un pull request de afuera podría correr su código en esa máquina.

**La auditoría.** La `/ponytail-audit` de todo el proyecto encontró 5 cosas, todas arregladas aquí:

1. Los README y la página de inicio decían que la Fase 2 no había empezado. Ahora dicen qué está probado y qué solo tiene tests.
2. La arquitectura ponía los clientes de Kafka y PostgreSQL en las Fases 2 a 4. Son las Fases 3 a 4.
3. La captura, corrida como decía su docstring, sobrescribía `api_versions_v3.json` con otros bytes, ya que esa respuesta cambia con cada clúster nuevo. Ahora recibe `--out`, y la docstring dice que se copien solo los archivos nuevos.
4. Tres funciones auxiliares de los tests del codec se repetían en cuatro archivos. Ahora están en `tests_common.rt`, con 25 líneas menos en total. Un test roto a propósito siguió fallando.
5. Catorce lemas que reagrupan `++` estaban repartidos en cinco archivos, algunos con el mismo nombre para formas distintas. Ahora están en `lemmas/Regroup.antt`, uno para cada forma, donde `regroupN` siempre quiere decir N piezas y lo que sigue. Son 12 líneas más, con un comentario en cada uno: lo que se gana es un solo lugar, no menos líneas.

## La fase entera

Desde el merge anterior a cada pull request hasta su último commit. El tiempo incluye la espera de la aprobación de cada especificación por el mantenedor, y la Fase 2 paró durante la noche después del pull request 4.

| # | Qué | Inicio, UTC | Último commit | Tiempo |
|---|---|---|---|---|
| 1 | Un comando para las pruebas | 23/12 23:21 | 23:38 | 17 min |
| 2 | Los bytes en la red | 23/12 23:49 | 24/12 00:42 | 53 min |
| 3 | CRC32C | 00:46 | 01:03 | 17 min |
| 4 | Encabezados y ApiVersions v3 | 01:11 | 02:10 | 58 min |
| 5 | Metadata v4 y ListOffsets v1 | 12:48 | 13:45 | 58 min |
| 6 | `Record batch` v2 | 13:55 | 14:37 | 42 min |
| 7 | Fetch v4 | 14:50 | 15:14 | 24 min |
| 8 | El fin de la fase | 15:22 | | |

En total, unas 4 h 30 min de trabajo en los pull requests 1 a 7.

| | `wire` | `crc32c` | `codec` | Fase 2 |
|---|---|---|---|---|
| Programa | 459 | 69 | 1.878 | 2.406 |
| Tests | 238 | 55 | 1.748 | 2.041 |
| Especificación | 120 | 48 | 1.349 | 1.517 |
| Prueba | 159 | 197 | 2.453 | 2.809 |
| Roturas a propósito, todas rechazadas | 17 | 11 | 67 | 95 |

**Lo que las pruebas no atraparon.** Dos puntos ciegos, ambos encontrados por la revisión mientras se escribía el decodificador de ApiVersions, y ninguno por una prueba formal. Solo el segundo estaba en el decodificador real:

- **24 GiB de memoria.** El decodificador real usaba `Vec::new()` y no reservaba nada. Después, una cuenta de 2^32 menos 2 API, y el decodificador cambiado a propósito a `Vec::with_capacity(count)`, que pide unos 24 GiB. La prueba pasó, ya que el contrato no dice nada sobre la memoria, y el test también, ya que Linux reserva sin quejarse memoria que todavía no se usa. Ahora toda cuenta mayor que los bytes que quedan se rechaza, y eso está probado. Que no se reserve nada antes de esa revisión es solo la lectura del código.
- **La pila.** Una respuesta válida con 60.000 API agotó la pila, leída por recursión. El `THREAT_MODEL.md` de Rattle dice que un programa probado todavía puede quedarse sin pila. Toda cuenta que viene de la red ahora se lee con un bucle con invariante, y la regla está en `CLAUDE.md`. Que la pila quede del mismo tamaño son tests con un millón de elementos, y la lectura del código.

Las pruebas dicen lo que dicen las especificaciones. Qué quieren decir los valores de Kafka, como un offset −1 con error, viene de Kafka, y la documentación de cada función lo dice.
