# Kafka en un disco de vinilo

[English](kafka-on-vinyl.md) · [Português (Brasil)](kafka-on-vinyl.pt-BR.md) · **Español (Latinoamérica)**

Para quien nunca trabajó en TI. Así explica Kafka quien mantiene este proyecto.

## Lado A: cómo funciona

**El problema.** Imagina una banda que nunca deja de tocar y mucha gente que quiere escuchar. Unos llegan tarde, otros salen a almorzar, otros quieren escuchar de nuevo. La banda no puede parar y repetir para cada uno. La solución es grabar: toca una vez, y cada persona escucha a su ritmo.

**La aguja que graba.** Piensa en un disco virgen y una aguja que abre el surco. Solo escribe en la punta, nunca vuelve y nunca borra. Si la banda se equivocó en una nota, no se puede raspar el disco: toca la parte correcta más adelante. Quien graba se llama *producer*.

**La aguja que escucha.** Es la del tocadiscos. Puede empezar desde el inicio, caer directo en la pista 2 o ir al final y esperar la próxima canción. Lo único que no puede es pasar a la aguja que graba, porque ahí todavía no hay sonido. Quien escucha se llama *consumer*.

**¿Dónde cae la aguja la primera vez?** Quien llega sin saber dónde se detuvo tiene que elegir:

- **Al comienzo del disco.** Escuchas todo lo que sigue grabado, desde la primera canción, hasta alcanzar a la banda. Tarda más, pero no te pierdes nada de lo que está ahí. En Kafka, esto se llama *earliest*, "lo más antiguo".
- **En el punto donde está la banda ahora.** Dejas pasar lo que ya sonó y escuchas solo lo que venga de ahí en adelante. Es como encender la radio en la mitad del programa. En Kafka, esto se llama *latest*, "lo más reciente".

Ninguno de los dos es el correcto: depende de lo que quieres. Para armar la colección completa, *earliest*. Para saber solo lo que está pasando ahora, *latest*.

**Escuchar no gasta el disco.** Diez tocadiscos pueden tocar el mismo vinilo, cada uno en un punto. Uno puede estar en la primera pista y otro casi al final, y ninguno molesta al otro. La banda ni siquiera sabe cuántos son.

**Estar atrasado es normal.** La distancia entre las dos agujas es el atraso. Si quien escucha se detuvo una hora, sigue desde donde estaba y va alcanzando. Nada se perdió: estaba grabado.

**El disco no es infinito.** Cuando hay que hacer espacio, el comienzo se descarta para que quepa música nueva. Quien tardó demasiado se perdió esa parte. Por eso se decide antes cuánto tiempo guardar.

**Cuando un solo disco no alcanza.** Si la banda toca demasiado rápido, se graban varios discos al mismo tiempo, y varias personas se reparten la escucha. El precio es el orden: dentro de cada disco es correcto, pero entre un disco y otro, no.

## Lado B: ¿y si se corta la luz?

**La nota.** Cada oyente tiene un papel al lado del tocadiscos: "me detuve aquí". Cuando vuelve la luz, basta con poner la aguja en ese punto. La nota es de quien escucha, y no del disco.

Quien tiene una nota no necesita elegir entre *earliest* y *latest*: sigue desde donde se detuvo. La excepción es una nota demasiado vieja, que apunta a una parte ya descartada. Entonces hay que elegir de nuevo.

**El peligro.** Imagina que copias cada canción en un cuaderno. Son dos tareas: copiar y actualizar la nota. Y la luz puede cortarse justo en el medio:

- Si **actualizaste la nota antes** de copiar, vas a seguir desde la canción siguiente. Esa **se perdió**.
- Si **copiaste antes** de actualizar la nota, vas a copiar la misma otra vez. Quedó **repetida**.

**La salida.** Escribe la nota en la misma página que la canción, y solo da la página por lista cuando las dos estén ahí. Si la luz se corta antes, se tira la página entera y la haces de nuevo. O las dos, o ninguna.

## Pista extra: este proyecto

La música aquí son los terremotos del mundo. Una aguja graba cada uno que publica el USGS, el servicio geológico de los Estados Unidos. La otra va a escuchar y copiar en un archivo organizado, la base de datos, con la nota en la misma página. Nuestro disco no descarta nada: los terremotos son pocos, y caben todos.

A veces el USGS revisa un terremoto: la magnitud era 5,1 y pasó a 5,3. Como no se puede raspar el disco, la versión corregida se graba más adelante, y quien escucha va a actualizar su copia.

Y hay una novedad: la aguja que escucha se está construyendo con una **prueba matemática** de partes de lo que hace. No es "lo probamos y parece bien". Es una garantía, verificada por una máquina, de que esas partes siguen las reglas escritas.

## La funda: los nombres de verdad

| En el vinilo | En Kafka |
|---|---|
| El disco | partición |
| Todos los discos de la misma banda | tópico |
| La tienda que guarda los discos | broker |
| La aguja que graba | producer |
| La aguja que escucha | consumer |
| El punto del surco | offset |
| Empezar desde la primera canción que todavía existe | earliest |
| Empezar desde donde está la banda ahora | latest |
| La distancia entre las agujas | lag |
| El tiempo que se guarda el disco | retención |
| La nota "me detuve aquí" | offset confirmado |

La [arquitectura](architecture.es-419.md) muestra cómo encajan esas partes en este proyecto.
