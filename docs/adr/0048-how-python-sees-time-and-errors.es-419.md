# 48. Cómo ve el consumer en Python el tiempo y los errores

[English](0048-how-python-sees-time-and-errors.md) · [Português (Brasil)](0048-how-python-sees-time-and-errors.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 25/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

El consumer en Python usa `psycopg`, que usa libpq, el cliente del propio PostgreSQL. Un PostgreSQL 19 real mostró dos diferencias con el cliente en Rattle:

- **Ningún código cuando una conexión no se abre.** libpq solo da un texto, tanto para una contraseña incorrecta como para un servidor que está iniciando. La [decisión 30](0030-which-errors-of-postgresql-pass.es-419.md) necesita el código.
- **Ningún límite de tiempo para una transacción entera.** `transaction_timeout`, en el servidor, la termina con `25P04`, que no está en la lista de la decisión 30. Tampoco hace nada si el servidor o la red se queda en silencio.

## Opciones

- **Para los errores:** pedir el código de otra forma, intentar todo otra vez o leer el texto.
- **Para el tiempo:** el límite del servidor, un límite para cada espera o un temporizador en el cliente que corta la conexión.

## Decisión

**El texto, solo cuando no hay código.** Si el servidor rechazó la conexión (`FATAL`), eso solo pasa con los textos de un servidor que inicia, que se detiene o que no tiene más conexiones. Cualquier otro rechazo detiene al consumer. Si la propia libpq dice que el servidor no demostró que conoce la contraseña, el consumer se detiene ([decisión 36](0036-only-a-server-that-signs.es-419.md)). Lo que queda es una conexión que se cayó o que nunca se abrió, y eso pasa.

**Un temporizador de 8 segundos** para cada parte, con el `COMMIT`. Al final, corta la conexión, y el consumer ve una conexión perdida. Eso queda por debajo de los 10 segundos que da `docker stop`.

**El error en el log solo tiene el mensaje principal de PostgreSQL,** y no el detalle, que tiene la fila entera.

## Consecuencias

- Los textos están en inglés porque nuestra imagen lo está. En otro idioma, un servidor que inicia detendría al consumer, y eso se ve.
- Guardar con lentitud es "no se sabe", y nunca "no se guardó". La decisión 42 ya lo cubre.
- Puesto a prueba con un PostgreSQL real: una contraseña incorrecta, ninguna conexión libre, una tabla que alguien retiene y una conexión que el administrador termina. Puesto a prueba con un servidor falso: ninguna pregunta por la contraseña y una firma incorrecta.
- PostgreSQL detenido y muerto con el programa trabajando: todas las veces siguió solo. En el único log que se leyó, el servidor cortó la conexión, la rechazó o dio `57P01`. Los textos de un servidor que inicia o se detiene no aparecieron, así que siguen sin prueba.
