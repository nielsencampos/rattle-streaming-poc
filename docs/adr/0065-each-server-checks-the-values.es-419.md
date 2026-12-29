# 65. Cada servidor verifica los valores, y los decimales son textos

[English](0065-each-server-checks-the-values.md) · [Português (Brasil)](0065-each-server-checks-the-values.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 28/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

Las bibliotecas de MCP para Python y Go saben verificar los valores con el schema de la tool. No concuerdan. La de Python aceptó el texto `"3"` como número, y las dos aceptaron `3.0` como entero. Sus errores tienen palabras diferentes, y pueden repetir lo que llegó.

Un número de JSON ya es un problema por sí solo. Python lee `5.1` como punto flotante antes de que nuestro código lo vea, así que lo que se escribió ya se perdió.

## Opciones

- **Dejar que las bibliotecas verifiquen.** Los tres servidores responderían de maneras diferentes.
- **Cada servidor verifica, y los decimales son números de JSON.** Los tres tendrían que concordar en el redondeo.
- **Cada servidor verifica, y los decimales son textos.**

## Decisión

**Cada servidor verifica todos los valores por su cuenta, por las reglas del [contrato](../mcp.es-419.md#lo-que-recibe-cada-tool),** con la parte de bajo nivel de las bibliotecas, que entrega los valores como llegaron. El schema solo sirve para que el asistente sepa qué enviar.

**Latitud, longitud y magnitud llegan y salen como textos,** como `"7.40"`. Lo que lee el asistente es lo que está en la tabla, con todos sus dígitos. `days` y `limit` son números de JSON, solo con dígitos.

**Cada problema tiene una frase fija.** Dice el nombre del argumento y la regla, y nunca repite el valor. El primer problema, en un orden fijo, da la frase.

## Consecuencias

- Un asistente que envía `4.5`, y no `"4.5"`, recibe un error y tiene que preguntar de nuevo. La frase muestra cómo. Todavía no se sabe con qué frecuencia pasa eso: en el [ensayo](../journal/phase-6.es-419.md#el-ensayo-con-un-asistente-de-ia), el asistente no envió ningún decimal.
- `cases.json` tiene los valores equivocados que los tres tienen que rechazar, también SQL en el lugar de una fecha.
- Programas pequeños, hechos solo para esto y descartados, mostraron que la parte de bajo nivel de las dos bibliotecas entrega los valores, y deja que el servidor elija los errores.
- Por probar en Rattle: solo valores dentro de estas reglas van a PostgreSQL.
