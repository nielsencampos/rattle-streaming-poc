# 15. El codec sigue a los lectores del propio Kafka, y se prueba con bytes de un broker real

[English](0015-the-codec-follows-kafkas-readers.md) · [Português (Brasil)](0015-the-codec-follows-kafkas-readers.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 23/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

Los esquemas de Kafka 4.4.0 dicen qué campos tiene un mensaje, pero no todo lo que un lector debe hacer con bytes equivocados. Las pruebas dicen que el decodificador da lo que dice la especificación. Si la especificación y el código están equivocados de la misma forma, las pruebas pasan igual, y un test con bytes armados a mano puede estar equivocado de esa forma también.

## Opciones

- **Leer solo lo que dicen los esquemas**, y probar con bytes armados a mano.
- **Hacer lo que hacen los lectores del propio Kafka**, como muestran sus fuentes: los lectores generados, `TaggedFields.java` y `ApiVersionsResponse.parse`. Probar también con los bytes de un broker real.

## Decisión

El codec hace lo que hacen los lectores de Kafka 4.4.0, y en un punto un poco más:

- Una cuenta de ítems, en un array o de tagged fields, por encima de los bytes que quedan se rechaza con `TooMany`, antes de leer cualquier ítem. Los lectores generados de Kafka también la rechazan, antes de reservar memoria. Una cuenta igual a los bytes que quedan se lee.
- Las tags de los tagged fields tienen que subir, como verifica `TaggedFields.java`. El lector que Kafka genera para `ApiVersionsResponse` no lo verifica, así que aquí el codec es más estricto.
- Una respuesta de ApiVersions con código de error 35 se rechaza con `UnsupportedVersion`, y su cuerpo, en el formato de la versión 0, no se lee.
- Cada error tiene el campo y la posición.

Los tests usan bytes que envió un Kafka 4.4.0 real, en `testdata/kafka-4.4.0/`, capturados por `scripts/capture_kafka.py`. Ese script arma cada pedido a mano a partir de los esquemas, y no comparte código con el codec. Rattle no tiene `include_bytes!`, así que `scripts/rattle_testdata.py` copia los bytes a `captured.rt`, y un test en Python falla si la copia queda vieja.

## Consecuencias

- Un error hecho de la misma forma en la especificación y en el código aparece en un test con bytes reales. Leer el encabezado de ApiVersions como versión 1, a propósito, hizo fallar el test con la respuesta real.
- Que una cuenta por encima de los bytes que quedan se rechaza está probado. Que no se reserva nada más para una cuenta es solo la lectura del código: un `Vec::with_capacity(count)` antes de esa verificación pasaría igual la prueba y los tests.
- Que el decodificador nunca entra en pánico está probado. Que no se quede sin pila es test y lectura del código: una respuesta válida con 60.000 API agotó la pila mientras las API se leían por recursión, así que toda cuenta que viene de la entrada se lee con un bucle con invariante.
- Los mensajes nuevos traen sus capturas, y el script de captura crece con ellos.
