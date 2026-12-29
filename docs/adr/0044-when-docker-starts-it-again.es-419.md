# 44. Cuando Docker inicia el consumer otra vez

[English](0044-when-docker-starts-it-again.md) · [Português (Brasil)](0044-when-docker-starts-it-again.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 25/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

El consumer funciona como un servicio. Si muere, alguien tiene que iniciarlo otra vez. Pero una contraseña incorrecta tiene que detenerlo del todo, y Docker no sabe por qué terminó un programa: solo ve el código de salida. Con `restart: always`, la contraseña incorrecta se probaría sin fin.

El cliente de Kafka y la función ya esperan e intentan otra vez por su cuenta, para todo lo que pasa solo. Entonces, cuando el programa decide salir, iniciarlo otra vez no ayuda.

Se probaron programas que solo duermen o salen con Docker 29.10.2, una vez cada uno, con `restart: on-failure`:

| Qué pasó | Qué hizo Docker |
|---|---|
| Salió con el código 0 | Nada |
| Salió con el código 1 | Lo inició otra vez, 6 veces en 4 segundos |
| Docker se detuvo y volvió, con el programa en marcha | Lo inició otra vez |
| Mataron a Docker y al programa, y Docker volvió | Lo inició otra vez |

## Opciones

- **`always` o `unless-stopped`.** Inician el programa otra vez después de cualquier final.
- **`no`.** Un programa al que matan queda detenido.
- **`on-failure` con un límite.** Una contraseña incorrecta todavía se prueba algunas veces.
- **`on-failure`, con el código 0 para cada final que el programa eligió.**

## Decisión

`restart: on-failure`. El programa sale con el código 0 después de un SIGTERM, y también cuando se detiene del todo: una contraseña incorrecta, una configuración rechazada, una versión desconocida, otro log. La última línea de su log dice cuál fue, como un error. Cualquier otro código significa que no eligió salir: lo mataron, o se rompió.

**La imagen** se hace con un `Dockerfile` de este repositorio, con el programa que se compiló y se demostró fuera de GitHub ([decisión 8](0008-proofs-run-outside-github.es-419.md)). Al principio, solo se usaba en la computadora donde se hizo, y antes del fin de la Fase 5 pasó a ser [pública](../consumer.es-419.md). Funciona en la red de la computadora, ya que los clientes solo se conectan a `127.0.0.1`. La configuración llega en variables de entorno, sin ninguna contraseña en la imagen.

## Consecuencias

- Quien mira solo el código de salida no ve que el consumer se detuvo por un error. El log lo dice, y también un contenedor que no está en marcha.
- Un programa que se rompe en cada inicio se inicia sin fin, y Docker espera más cada vez.
- Quien ve el entorno del contenedor ve la contraseña. En esta computadora, es quien ya puede leer el `.env`.
- Los consumers de la Fase 7 pueden usar las mismas variables, la misma red y la misma regla del código de salida, para que solo cambie la imagen.
- La tabla de arriba no se hizo con el consumer, ni con una computadora que se reinició de verdad. La Fase 5 prueba el propio consumer: una contraseña incorrecta tiene que dar una conexión en el log de PostgreSQL, y ninguna más.
