# 46. El primer defecto da el motivo

[English](0046-the-first-defect-gives-the-reason.md) · [Português (Brasil)](0046-the-first-defect-gives-the-reason.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 25/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

La [decisión 39](0039-what-is-refused-and-what-stops.es-419.md) dice que el motivo de un rechazo es uno de una lista fija de textos. Ningún texto tenía la lista, ni decía cuál motivo vale cuando un mensaje tiene dos defectos. Ahora tres consumers leen el mismo tópico, y sus tablas tienen que ser iguales ([plan](../plan.es-419.md#tres-consumers-que-se-verifican)).

La página del formato también decía que un decoder rechaza una versión que no es 1, mientras que la decisión 39 dice que esa versión detiene al consumer.

## Opciones

- **Todos los defectos de un mensaje,** en un solo texto. Más para leer, y más para mantener igual en tres lenguajes.
- **Solo el primero,** en un orden escrito.
- **Para lo que rechaza el decoder:** un motivo para cada caso, o uno para todos.

## Decisión

**Solo cuenta el primer defecto.** La lista tiene 18 motivos y está en el [formato del mensaje](../message-format.es-419.md#lo-que-rechaza-un-consumer-y-en-qué-orden), con el orden: el valor, el mensaje, la clave, la hora del record y después los campos, en el orden de los bytes. El carácter cero va al final, con un solo motivo para todos los textos.

**Un solo motivo para todo lo que rechaza el decoder:** `malformed message`. Los bytes `01 07` tienen un flag desconocido y también terminan demasiado pronto. Cuál de los dos defectos ve primero un decoder depende de cómo se escribió, y no del formato.

**La versión se mira antes que cualquier otra cosa del mensaje.** Si es desconocida, el consumer se detiene, aunque no haya clave ni hora.

**Un record sin valor y uno con 0 bytes** tienen motivos diferentes, ya que el `payload` es igual en los dos.

## Consecuencias

- Con `malformed message`, la tabla no dice qué estaba mal. Los bytes están en `payload`, y se pueden decodificar otra vez.
- Un mensaje con dos defectos muestra solo uno. Después de corregir el producer, el otro puede aparecer.
- `testdata/records-v1.json` tiene cada motivo solo, y cada uno con todo lo que viene después también mal. Una prueba compara los motivos del archivo con la lista de la página, en los tres idiomas.
- Un motivo nuevo, u otro orden, cambia la página, ese archivo y los tres consumers.
