# 10. Alembic, con SQL puro

[English](0010-alembic-with-plain-sql.md) · [Português (Brasil)](0010-alembic-with-plain-sql.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 23/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

La base de datos necesita cuatro tablas, una vista, comentarios en todo y los permisos de tres usuarios. Todo eso va a cambiar con el tiempo, en bases de datos que ya tienen datos.

## Opciones

- **Un archivo `.sql` que ejecuta la imagen de PostgreSQL.** Lo más simple. Solo corre cuando el volumen está vacío, así que no puede cambiar una tabla después.
- **Alembic con modelos de SQLAlchemy.** Escribe las migrations comparando los modelos con la base de datos. El programa que usa las tablas está en Rattle, así que los modelos existirían solo para eso.
- **Alembic con SQL puro.** Pasos numerados, y cada uno es el SQL que va a correr.

## Decisión

Alembic 1.20.1 con SQL puro, como en Dummy User Manager. Los tres usuarios son la excepción: los crea un archivo que ejecuta la imagen, porque eso exige un superusuario y sus contraseñas. Lo que cada usuario puede hacer en cada tabla está en las migrations.

## Consecuencias

- El SQL de las migrations es el mismo que se revisó en el plan.
- Todas las migrations pendientes corren en una transacción: si una falla, la base de datos queda como estaba.
- SQLAlchemy viene incluido, solo para abrir la conexión.
- Cada paso de vuelta se escribe a mano, y una prueba los corre todos.
- Una contraseña nueva en `.env` no llega a una base de datos que ya existe. Hay que cambiarla ahí también.
