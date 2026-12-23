# Diario de la Fase 1: infraestructura y producer

[English](phase-1.md) · [Português (Brasil)](phase-1.pt-BR.md) · **Español (Latinoamérica)**

Qué se intentó, qué se trabó, cómo se resolvió y cuánto tiempo llevó. El trabajo lo hace un asistente de IA, así que los tiempos son los suyos, en una máquina en la nube.

## Pull request 1: la base

23/12/2026. Cerca de 7 minutos desde la aprobación hasta el pull request.

**Qué se intentó.** Las verificaciones de texto de Dummy User Manager, primero como estaban, en los docs que ya existían. Después, las mismas verificaciones adaptadas, la verificación de los docs, el proyecto de Python, el CI y las dos skills de revisión.

**Qué se trabó y cómo se resolvió.**

- **Se rechazaron textos correctos.** Sin ningún cambio, los scripts dieron 176 avisos en 29 docs. Todos eran términos técnicos, nombres o falsas alarmas, así que ningún texto existente tuvo que cambiar. Los términos ahora están en `scripts/text_check.toml`.
- **Un dibujo se leyó como prosa.** El árbol de carpetas del plan dio 17 avisos sobre espacios. Dummy User Manager revisa sus bloques `text` porque uno de ellos es un prompt. Aquí ninguno lo es, así que todo bloque de código queda fuera.
- **El artículo antes de un fragmento de código.** En inglés, depende del sonido de la palabra siguiente, y LanguageTool no sabe cómo suena el código. El script omite esa regla solo cuando hay código justo después.
- **El plan solo existía en inglés.** El responsable del proyecto eligió traducirlo. Las tres versiones tienen el mismo SQL, y nada impedía que una de ellas envejeciera. Por eso, la verificación de los docs ahora también compara el código, no solo los títulos y las tablas.
- **Tres puntos ciegos.** codespell omite las carpetas ocultas de forma predeterminada, así que no leía `.github/` ni `.claude/`. La verificación de los docs se perdía después de un bloque de código en un lenguaje como `c++`. También aceptaba un enlace roto que tuviera título. Todos se encontraron en la revisión, y los dos últimos tienen pruebas.

**Qué es diferente de Dummy User Manager.** mypy en lugar de Pyright, como pide el plan. Nada de pre-commit, ya que el CI corre las mismas verificaciones. Una regla de Ruff rechaza un archivo, una clase o una función sin docstring.

## Pull request 2: Docker, la base de datos y el catálogo de datos

23/12/2026. Cerca de 10 minutos desde el inicio hasta el pull request.

**Qué se intentó.** El SQL del plan, como estaba, en PostgreSQL 19. Después, Kafka y PostgreSQL en Docker Compose, las migrations, los tres usuarios y el catálogo de datos con sus pruebas. Las pruebas levantan el mismo archivo de Compose que usan todos, en puertos libres.

**Qué funcionó a la primera.** El plan solo había probado su SQL en PostgreSQL 16. En el 19 no hizo falta ningún cambio. Los digests de las dos imágenes son los que están en Docker Hub.

**Qué se trabó y cómo se resolvió.**

- **Kafka anuncia su propia dirección.** Un cliente sigue hacia la dirección que Kafka le da, así que el puerto debe ser el mismo dentro y fuera del contenedor. Las pruebas necesitan otro puerto, por eso una sola variable los cambia todos.
- **PostgreSQL confía en quien está dentro del contenedor**, de forma predeterminada. Una opción del primer arranque ahora pide una contraseña ahí también.
- **Un primer arranque que falla deja media base de datos.** La imagen no vuelve a intentar crear los usuarios. El README dice cómo empezar de cero.
- **Una prueba que no fallaba.** Cinco cambios hechos a propósito en las páginas se notaron, y uno no: una columna que dice "No" con una nota después. La prueba se corrigió.

**Una elección para conocer.** Alembic mantiene una tabla propia, `alembic_version`. También tiene comentarios y un lugar en el catálogo, así que la regla de que todo está descrito no tiene excepción.

## Pull request 3: el mensaje y el producer

23/12/2026. Cerca de 13 minutos desde el inicio hasta el pull request.

**Qué se intentó.** El formato del mensaje, con un encoder y un decoder en Python, los ejemplos que Rattle también va a usar y el producer. Después, una ejecución con los feeds y el Kafka de verdad.

**Qué funcionó a la primera.** Los 10 835 eventos del último mes caben todos en el formato, con 110 bytes cada uno en promedio. La primera ejecución real publicó 1812 terremotos en 1,3 segundos, y la segunda no tuvo errores. El USGS responde 304 cuando nada cambió.

**Qué se trabó y cómo se resolvió.**

- **Un feed que no cambió podía esconder una falla.** Si Kafka estaba caído y el USGS después respondía "no cambió", los eventos esperarían el próximo cambio. Por eso, el producer dice qué versión tiene solo cuando Kafka confirmó todo.
- **Un mensaje atrasado no está perdido.** Después de 30 segundos sin respuesta, la biblioteca sigue intentando. Enviar el mismo evento otra vez lo repetiría, así que el producer también recuerda lo que está en camino.
- **Kafka caído llenaba el log.** Era una línea por mensaje, casi 2000 cada vez. Ahora es una línea por tipo de error, con la cantidad.
- **Un encoder no se verifica a sí mismo.** Los bytes de los ejemplos vienen de otro programa pequeño, que no comparte código con el encoder. Los dos coincidieron.
- **Leer los números como punto flotante no rompía ninguna prueba.** La auditoría del final de la fase cambió el código a propósito para descubrirlo. Ahora una prueba tiene un número que distingue los dos.
- **El nombre "localhost" tiene dos direcciones en muchas máquinas.** Kafka escucha solo en 127.0.0.1, y el CI también intentó la de IPv6, que rechazó la conexión. El producer lo intenta otra vez por sí solo, pero `show-messages` se rendía. Una simulación aquí falló 9 veces de 20. Ahora los dos usan solo IPv4.

**Eventos reales en las pruebas.** Son seis, del feed del último mes: sin magnitud, sin lugar, con magnitud negativa, con profundidad negativa, con dos ID y texto fuera de ASCII, y uno común.
