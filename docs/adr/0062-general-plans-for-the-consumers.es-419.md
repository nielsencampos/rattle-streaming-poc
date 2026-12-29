# 62. Planes generales para los consumers, para la comparación

[English](0062-general-plans-for-the-consumers.md) · [Português (Brasil)](0062-general-plans-for-the-consumers.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 27/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

PostgreSQL puede guardar un plan general para un comando preparado, o hacer un plan nuevo para los valores de cada llamada. Después de analizar las tablas por su cuenta, hace un plan nuevo en casi todas las llamadas del comando de los IDs. Eso toma más tiempo que ejecutarlo. Los tres consumers preparan este comando, y los tres tienen el problema.

Se midió en la mini PC, un programa a la vez, tres veces cada uno, con `plan_cache_mode` como estaba y con `force_generic_plan`. Son registros por segundo, la mediana de tres rondas:

| Carga | Planes | Rattle | Python | Go |
|---|---|---|---|---|
| 300.000 registros, tablas vacías | Como antes | 2.279 | 2.304 | 2.393 |
| 300.000 registros, tablas vacías | Generales | 3.462 | 3.380 | 3.651 |
| 64.001 registros, con 300.000 ya guardados | Como antes | 2.017 | 1.914 | 2.079 |
| 64.001 registros, con 300.000 ya guardados | Generales | 3.475 | 3.307 | 3.661 |

Los planes nuevos quitan de 32% a 34% de la velocidad en la carga larga, y 42% o 43% con las tablas llenas. PostgreSQL leyó 3,43 filas por registro en todas las rondas, así que el plan general no es más rápido por leer más. El [diario](../journal/phase-5.es-419.md#el-escalón-en-los-tres-consumers) tiene el resto.

**Esto no importa en el uso real.** Con unos 250 eventos por día, son cerca de 0,05 segundos por día. Eso es un cálculo, no una medición. Importa en la Fase 7, que compara los tres programas con una carga larga: cerca de un tercio de la velocidad se iría en los planes de PostgreSQL.

## Opciones

- **No cambiar nada, y solo documentarlo.** Alcanza para el uso real. Pero la Fase 7 mediría, en gran parte, a PostgreSQL haciendo planes.
- **Una migration.** Las migrations corren como `tremor_owner`, y PostgreSQL no le permite cambiar otro usuario. Solo puede usar `ALTER DATABASE`, que vale para todos. El usuario de los servidores MCP también tendría planes generales, para consultas que todavía no existen.
- **Cada programa lo pide, al conectarse,** como hace con `enable_seqscan` ([decisión 55](0055-the-client-asks-not-to-read-whole-tables.es-419.md)). En Rattle, eso cambia la especificación, las pruebas y los bytes capturados, para una mejora que el uso real no siente.
- **Una línea en `create-users.sql`,** que el superusuario corre cuando se crea la base de datos. El archivo ya tiene configuraciones para `tremor_mcp`.

## Decisión

**El usuario `tremor_consumer` tiene `plan_cache_mode = force_generic_plan`,** desde `docker/postgres/create-users.sql`. No cambia ningún programa, migration ni especificación.

**Por qué `ALTER ROLE` sirve aquí, y no servía en la decisión 55.** Las dos configuraciones son sobre planes, pero lo que pasa sin cada una es diferente:

| Lo que falta | Qué pasa |
|---|---|
| `enable_seqscan = off` | PostgreSQL puede guardar un plan que lee la tabla entera para cada evento. Un test sin ella leyó 8.004.000 filas para 2.000 eventos, y empeora cuando la tabla crece |
| `plan_cache_mode = force_generic_plan` | PostgreSQL lee las mismas 3,43 filas por registro, y gasta más tiempo en planes. Una parte toma unos 480 ms, y no 280, y no empeora cuando la tabla crece |

Entonces el consumer necesita la primera para funcionar bien en cualquier base de datos, y cada programa la pide en su propio código. La segunda solo hace justa una comparación. Puede quedar en la base de datos, donde una línea sirve a los tres programas, y donde la Fase 7 puede verificarla. En los dos casos, lo que queda guardado es lo mismo.

**La Fase 7 y su ensayo lo verifican antes de medir.** Preguntan `SHOW plan_cache_mode` en una conexión de `tremor_consumer`, y se detienen si la respuesta no es `force_generic_plan`. Usan cargas largas, y dicen si la espera al final del tópico entra en la cuenta.

## Consecuencias

- **Un riesgo para un comando nuevo.** La configuración vale para todos los comandos del consumer, también los que todavía no existen. Un plan general no mira los valores, así que puede ser malo para un comando cuyo mejor plan depende de ellos. Quien agregue un comando tiene que contar las filas que lee, con las tablas llenas.
- **Una base de datos que ya existe no cambia,** ya que el archivo corre solo cuando el volumen está vacío. El [modelo de datos](../data-model.es-419.md#quién-puede-hacer-qué) tiene el comando para ella, y el de verificar.
- Un test pregunta a cada uno de los tres usuarios: solo `tremor_consumer` tiene la configuración.
- **Sin verificar en esa fecha:** una carga solo de terremotos reales, más de 364.001 registros, y los contenedores con 2 procesadores de la Fase 7. Casi todos los otros IDs de esta carga son inventados. El [ensayo de la Fase 7](../journal/phase-5.es-419.md#el-ensayo-de-la-fase-7-con-el-catálogo-completo) hizo los tres después.
