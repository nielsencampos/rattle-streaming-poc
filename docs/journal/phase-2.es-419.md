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
