# Diario de la Fase 5: el consumer

[English](phase-5.md) · [Português (Brasil)](phase-5.pt-BR.md) · **Español (Latinoamérica)**

Qué se intentó, qué se trabó, cómo se resolvió y cuánto tiempo llevó. Un asistente de IA hace el trabajo. Los experimentos de esta página fueron programas descartables, fuera del proyecto: lo que importa de ellos está aquí.

## Antes del primer pull request: el reconocimiento

25/12/2026. Esta parte no se hizo en el mini PC del responsable del proyecto, sino en un contenedor en la nube con 4 núcleos y 15 GiB. Tiene Docker y no tiene el compilador de Rattle, así que nada de esto se demostró. Programas en Python le hicieron preguntas a un PostgreSQL 19.0 real y a Docker 29.10.2. Cada caso se ejecutó una vez, salvo donde el texto dice más.

**Lo que sorprendió:**

- **Un mensaje válido podía detener al consumer para siempre.** El formato permite un ID de hasta 32.767 bytes, y PostgreSQL rechaza uno de 2.800 en el índice. También rechaza horas extremas. Es la [decisión 39](../adr/0039-what-is-refused-and-what-stops.es-419.md).
- **Un lote grande podía no guardarse nunca.** 10.000 eventos en una transacción tardaron 10,02 s, por encima de cualquier límite que `docker stop` permite. Es la [decisión 40](../adr/0040-a-large-response-is-saved-in-parts.es-419.md).
- **Faltaba un índice.** Sin él, cada 1.000 eventos tardaban más que los 1.000 anteriores. Eso y un ID que vuelve solo son la [decisión 43](../adr/0043-an-old-id-points-to-the-current-one.es-419.md).

**La regla de los ID** se comparó con un modelo de unas 10 líneas, en 150 historias aleatorias. Ninguna fue diferente.

**Lo que salió mal:** el asistente le dijo al responsable del proyecto, de memoria, que `on-failure` no inicia un programa otra vez después de que el propio Docker se reinicia. La prueba mostró que sí. Está en la [decisión 44](../adr/0044-when-docker-starts-it-again.es-419.md).

**La cuestión de `libpq`.** La Fase 4 vio que entra en un servidor que no firma. Antes de que eso vaya al informe, el responsable del proyecto pidió verificar si hay que avisar a PostgreSQL. No hace falta: el código de `libpq` ya lo describe, y hay una opción que rechaza un servidor así. La [decisión 36](../adr/0036-only-a-server-that-signs.es-419.md) ahora lo dice.

| El servidor falso | `libpq` 18.7, por defecto | Con `require_auth=scram-sha-256` |
|---|---|---|
| Pide SCRAM, y omite la firma | Entra | Rechaza |
| Envía una firma incorrecta | Rechaza | Rechaza |
| No pide nada | Entra | Rechaza |

**No se intentó:** una computadora que se reinicia de verdad, la velocidad del programa en Rattle, y con qué frecuencia el USGS envía un ID sin los otros.

**Lo que encontró la revisión.** El primer texto de la [decisión 42](../adr/0042-after-not-known-read-the-offset.es-419.md) detendría el servicio del todo después de un reinicio en un mal momento, sin nadie más moviendo el offset. Se corrigió antes del pull request.

El responsable del proyecto aprobó las decisiones, que son los ADR 39 a 44.

## Pull request 2: la migration

25/12/2026, en el mismo tipo de contenedor en la nube. La migration 0004 agrega las horas de llegada, el último registro de cada partición y el índice de los ID reemplazados. Los permisos no cambiaron: valen para tablas enteras.

**La hora y la clave del último registro no son lo que parecen.** La primera idea es un `timestamptz` y un `text`. Pero el consumer también pasa por los registros que rechaza, y la [decisión 39](../adr/0039-what-is-refused-and-what-stops.es-419.md) rechaza, entre otros, una hora fuera del límite y una clave que no es el ID. Esas columnas no aceptarían algunos de ellos, y el consumer se detendría en un registro que debía rechazar. Por eso, la hora es un `bigint` en milisegundos y la clave es un `bytea`. Una prueba guarda el mayor y el menor número de 64 bits, y una clave que no es UTF-8. El responsable del proyecto eligió los nombres.

**La regla de los ID** ahora es una prueba: 150 historias aleatorias, con semillas fijas, comparadas con el modelo después de cada mensaje, y no solo al final. La regla se rompió a propósito de cinco maneras, una a la vez:

| Lo que se cambió | Historias que fallaron |
|---|---|
| Gana la versión más antigua | 143 |
| No se siguen los punteros | 126 |
| Las filas que apuntan a un ID quedan afuera | 58 |
| Ninguna regla para el empate | 34 |
| Los ID siguen el orden de un idioma, `en-x-icu`, y no byte por byte | 45 |

**Lo que la prueba no puede ver aquí:** quitar `COLLATE "C"` no cambió nada. La imagen de PostgreSQL es Alpine, cuyo orden es byte por byte incluso con `en_US.utf8`. La regla lo mantiene, ya que otra imagen puede tener otro orden.

**El modelo de datos** se releyó contra los ADR 39 a 44. Todavía decía que un ID antiguo puede apuntar a una fila que aún no existe, y la decisión 43 ya no lo permite.

## Los consumers en Python y en Go vienen antes

25/12/2026. El responsable del proyecto sugirió hacerlos en esta fase, al lado del de Rattle, como una verificación más. El [plan](../plan.es-419.md#tres-consumers-que-se-verifican) dice cómo.

**Lo que esto mostró antes de cualquier código:** la [decisión 39](../adr/0039-what-is-refused-and-what-stops.es-419.md) dice que el motivo de un rechazo es uno de una lista fija, y ningún texto tenía esa lista, ni cuál motivo vale cuando un mensaje tiene dos defectos. Con un solo consumer, nadie lo notaría.

El plan también recibió las columnas y el índice de la migration 0004.

## Pull request 3: las líneas de log

25/12/2026, en el mini PC, con el compilador. `rattle/log` arma una línea y se la entrega a Linux, o la pierde. La [decisión 45](../adr/0045-one-line-that-may-be-lost.es-419.md) tiene el formato y los motivos. Quien mantiene el proyecto aprobó la especificación antes de cualquier código, con el corte en 512 bytes en lugar de 1.000, para que la línea más larga pase de 4.037 a 2.085 bytes, muy por debajo de los 4.096 que Linux escribe en un pipe de una vez.

**Lo que está demostrado:** sea cual sea el texto, el único salto de línea es el último byte y el resto es ASCII visible; la línea es exactamente la de la definición, con 2.085 bytes como máximo; la fecha existe en el calendario y es la de ese milisegundo; y `write` hace solo sus tres llamadas, en orden, y nunca entra en pánico.

**Lo que solo está puesto a prueba,** por `scripts/check_log.py`, en 14 casos que corren al mismo tiempo, en menos de un segundo: un pipe lleno, uno que se llena, uno que nadie lee, un archivo, un disco sin espacio, ninguna salida de errores, las llamadas que ve `strace`, y la hora contra la de Python.

**Lo que se trabó:**

- **La fecha era un árbol de 8.029 años.** La definición quita un año a la vez, y el verificador la abría entera. La definición ahora queda cerrada, y las demostraciones hablan del año, del mes y del día encontrados.
- **El primer experimento sin salida de errores estaba mal.** `strace` le da una al programa que inicia. El experimento se hizo de nuevo sin él.
- **`strace` no ve el reloj,** que Linux responde sin una llamada al sistema. Entonces un reloj que falla está demostrado, pero no puesto a prueba.

**Roturas a propósito.** 22 cambios solo en el programa: la demostración rechazó todos. Después, 9 con el mismo error en el programa y en la definición, lo que una demostración muchas veces no puede ver:

| El mismo error en los dos | Quién lo rechazó |
|---|---|
| Años bisiestos solo por el 4 | La demostración |
| El byte DEL va como es | La demostración |
| Un salto de línea va como es | La demostración |
| Hexadecimal con letras mayúsculas | Los ejemplos y `check_log.py` |
| La barra invertida va como es | Los ejemplos y `check_log.py` |
| `WARN` en lugar de `WARNING` | Los ejemplos y `check_log.py` |
| Espera 1 segundo por espacio | Solo `check_log.py` |
| Otro reloj | Solo `check_log.py` |
| La salida estándar | Solo `check_log.py` |

Las tres últimas necesitan `check_log.py`, que no corre en el CI, porque el CI no tiene el compilador.

**Lo que encontró la revisión:** la [decisión 44](../adr/0044-when-docker-starts-it-again.es-419.md) le deja el motivo de una parada a la última línea del log, y esa línea también puede perderse. La decisión 45 ahora lo dice.

**Tiempo:** cerca de 20 minutos desde el primer archivo hasta la revisión, con unos 18 intentos de la demostración. La especificación y los experimentos anteriores no se cronometraron.
