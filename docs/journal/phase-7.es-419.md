# Diario de la Fase 7: entrega

[English](phase-7.md) · [Português (Brasil)](phase-7.pt-BR.md) · **Español (Latinoamérica)**

Qué se intentó, qué se trabó y cómo se resolvió. El sitio se adelantó, para que el diario se pudiera leer mientras el trabajo avanzaba. Aquí también se guardaron algunas notas para el informe final, mientras estaban frescas. La fase en sí [empezó](#el-comienzo-de-la-fase) el 29/12/2026.

## El sitio

23/12/2026. El trabajo lo hace un asistente de IA.

**Qué se intentó.** El sitio de Dummy User Manager, solo con lo que sirve aquí, y después la versión más nueva de cada paquete. Los textos se quedan donde están, y un script arma las páginas ([decisión 9](../adr/0009-a-site-made-from-the-texts-where-they-are.es-419.md)).

**Qué funcionó a la primera.** Todas las páginas se armaron y los 18 diagramas se dibujaron, sin cambiar ningún texto.

**Qué se trabó y cómo se resolvió.**

- **Un contorno negro en una página oscura.** La serpiente perdía la forma, y las líneas del cascabel desaparecían. En el tema oscuro, ahora tiene una línea blanca fina alrededor.
- **Dos reglas que no cabían juntas.** La verificación del sitio tenía que estar en `scripts/`, y nada en `python/` podía cambiar. Pero los tests, su cobertura y la lista de paquetes están en `python/`. El mantenedor eligió una excepción pequeña, solo para las herramientas.
- **La cobertura no veía líneas que sí se habían ejecutado.** Playwright alterna entre tareas a su manera (greenlets), y la herramienta que cuenta las líneas se perdía. Una configuración le avisa que existen.
- **Seis alertas de seguridad.** Todas venían de `domutils`, que un paquete todavía pide en una versión antigua. Forzar una `css-select` más nueva, que usa la corregida, las llevó a cero.

**Qué es diferente de Dummy User Manager.** El menú tiene el diario cerca del principio, una página sin lugar propio va a "Más", y los avisos de GitHub se convierten en recuadros. El sitio se publica con cada merge, y no con cada versión.

## Notas para el informe final

24/12/2026, en medio de la Fase 3. Las escribe el asistente de IA que planifica y revisa, a partir de una conversación con el responsable del proyecto. Las conclusiones serán del propio responsable.

**"¿El `vibe coding` resolvería este proyecto?"** El responsable preguntó si alguien que no conoce Kafka ni PostgreSQL podría simplemente pedirle a una IA que lo hiciera, y dónde estaba marcando una diferencia. La respuesta del asistente: probablemente saldría algo que corre, pero no este proyecto. Nadie probó el otro camino, así que esto es una opinión, y no un resultado.

Qué cambió el responsable en medio del trabajo:

| Qué se dijo | Qué cambió |
|---|---|
| No hacer todo en una sola sesión | Una sesión hace el trabajo y otra lo revisa |
| Nadie debería tener que escribir `while true` | La forma completa de la biblioteca de Kafka |
| Guardar por tiempo o por tamaño | Reemplazó la idea del asistente y mostró la trampa de `min_bytes` ([decisión 19](../adr/0019-checkpoints-that-kafka-waits-for.es-419.md)) |
| Explicar qué recibe y qué devuelve cada función | El código en Rattle lo puede verificar alguien que no lee pruebas formales |
| Quiero comparar cuándo llegaron los datos | Faltaba la hora de llegada en las tablas, y después no se podría recuperar |

Qué no cambió: las decisiones técnicas pequeñas, como los códigos de error, `poll` y SIGPIPE. El responsable aprobó lo que el asistente recomendó, y el resultado sería casi el mismo sin esa aprobación.

**"Hasta ahora, sí se puede confiar en la IA."** Ese es el veredicto del responsable, por el momento. El asistente agrega una condición: con verificación. Solo en la Fase 3, la IA escribió esto con la misma confianza que todo lo demás:

- Una regla que detendría a un cliente sano el día en que alguien configurara una cuota.
- Un primer contrato que dejaba desaparecer `records` en silencio.
- Dos tests que pasaban sin probar nada.
- Un diario que decía "pocas líneas" de una prueba formal con 52. La revisión lo leyó y lo dejó pasar.

**Qué detectó cada capa, en el pull request 3 de la Fase 3:**

| Capa | Qué detectó |
|---|---|
| La prueba formal | 46 defectos plantados a propósito: 37 por la sesión que escribió el código y 9 por la que lo revisó |
| Hacer trampa en la especificación | Se aceptaba un cliente que envía para siempre y nunca vuelve |
| Romper los tests a propósito | Dos tests que no valían nada |
| El CI | Un script sin test propio |
| Una máquina ocupada | Un test que medía otra cosa |
| Linux dando respuestas equivocadas, con `strace` | Nada esta vez |

La prueba formal dice que el código hace lo que está escrito. Alguien tuvo que notar lo que no estaba escrito.

**Por qué Kafka y PostgreSQL.** El responsable ve cuatro formas comunes de mover datos en un sistema: streaming, base de datos, API, y archivos o lotes. Este proyecto prueba dos de ellas y no dice nada sobre las otras. Una API por HTTP sería una prueba débil para Rattle. Una frase para el informe, que el responsable pidió guardar: "Elegimos los dos casos en los que un error silencioso cuesta más caro."

**¿Valieron la pena los tests lentos?** En el pull request 6 de la Fase 3, los tests en el CI pasaron a tardar casi 5 minutos, porque inician servidores reales de Kafka y los detienen. El asistente pensaba cuestionar ese tiempo. Entonces el caso más lento falló y llevó a un defecto en un lugar que nadie estaba probando: después de una detención limpia de Kafka, el producer del propio proyecto podía quedarse mudo hasta que alguien lo reiniciara ([diario](phase-3.es-419.md)). El responsable preguntó si el asistente ya estaba convencido. Lo estaba, por tres motivos:

- **Repetir también es probar.** El defecto depende de una carrera. Los 14 casos pasaron en dos máquinas, y el CI pasó cuatro veces seguidas, con el defecto ahí todo el tiempo.
- **Una falla sin causa conocida no es un "test inestable".** La primera explicación estaba equivocada, y las dos sesiones la habían aceptado. El diario decía que la causa no se conocía, así que la segunda falla se investigó, y no solo se ejecutó de nuevo.
- **Una prueba formal y un test detectan cosas diferentes.** Las pruebas formales cubren el código en Rattle. Este defecto estaba en una biblioteca en C, usada por el producer, que no tiene prueba formal.

El tiempo todavía necesita un límite. Cinco minutos para cada pull request está bien. Veinte harían que la gente se saltara este paso.

**"Probado que funciona, no que es a prueba de fallas."** El responsable del proyecto lo dijo al final de la Fase 3, cuando el cliente ya había leído de un Kafka real que se detuvo, se mató y se limitó. El informe tiene que mantener las dos mitades. Las pruebas formales cubren lo que dicen sus especificaciones, los tests cubren lo que intentaron, y la decisión 22 describe un caso en que el cliente pierde `records` sin ningún aviso.

**Lo que falta,** y puede cambiar el veredicto: el inicio de sesión de PostgreSQL y un consumer que corra durante días.

## El agradecimiento, un borrador

El responsable eligió a quién agradecer y le pidió las palabras al asistente. Pueden cambiar hasta que salga el informe, y lo que dicen sobre él se comprueba de nuevo antes de eso.

> A Sérgio Sacani, editor de Space Today, geofísico, profesor y uno de los grandes divulgadores científicos de Brasil.
>
> Este proyecto lee terremotos: la Tierra se mueve, alguien lo mide, y el número atraviesa el mundo hasta llegar a una tabla. Quien me enseñó a mirar este tipo de datos con curiosidad fue gente como él, que habla de volcanes en Marte, de agujeros negros y de inteligencia artificial como quien conversa en la mesa de casa.
>
> Ya empecé dos veces el posgrado en astronomía con el propio Sérgio Sacani, y todavía no lo terminé. Pero la curiosidad quedó, y una parte de ella está aquí.
>
> Y al [U.S. Geological Survey](https://www.usgs.gov/) (USGS), la institución que me permitió probar Kafka. Mide los terremotos de todo el mundo y deja los números abiertos para cualquier persona, también para un laboratorio como este.

## El comienzo de la fase

29/12/2026, en el mini PC. El trabajo lo hace un asistente de IA, con el responsable del proyecto. Antes de cualquier cambio, leyó el plan, las decisiones y los diarios, y miró el estado real: nada abierto en GitHub, el CI en verde, y ninguna imagen, contenedor o volumen en Docker. Las seis imágenes públicas, de los tres consumers y de los tres servidores, están en el registro.

**Lo que decidió el responsable del proyecto:**

- **Nada de lo que corre cambia.** El código, las pruebas y las imágenes están congelados ([decisión 73](../adr/0073-nothing-that-runs-changes.es-419.md)).
- **Un solo PostgreSQL, con una base de datos y nueve esquemas,** para que se puedan comparar las ejecuciones.
- **Los servidores MCP no se miden de nuevo.** El informe muestra los resultados del ensayo de la Fase 6.
- **El artículo es un archivo Markdown.** Se actualiza y se revisa en inglés, y solo se traduce después de eso.
- **Las dos revisiones en cada pull request,** y no solo la auditoría al final.
- **La última versión es la `v0.5.0`,** `Yes, it was myyyyyyy waaaaaaay!`.

**Dónde el plan y el congelamiento no encajaban.** El plan pedía un comando para las nueve ejecuciones, un notebook con la API del USGS, la medición aparte de la lectura y la decodificación, y un artículo en LaTeX. Todo eso es código nuevo, así que salió del plan. Las nueve ejecuciones quedan, con un programa corto fuera del repositorio.

**Lo que el asistente había propuesto, y el responsable cambió.** Había seguido el plan, con un PostgreSQL nuevo en cada ciclo y tres bases de datos al final. El responsable pidió una sola, para comparar. Lo que se pierde es que cada programa sería el primero una vez en un PostgreSQL nuevo. Ahora solo lo es `go_1`.

**El agradecimiento, corregido.** Hasta este día, el borrador de arriba decía que el responsable había intentado dos veces hacer el posgrado en astronomía. Lo empezó dos veces, y no lo terminó. Ahora el borrador lo dice.

**Todavía sin verificar:** el programa corto de las nueve ejecuciones no está escrito, y nada se probó formalmente de nuevo, porque `rattle/` no cambió.

## Lo que encontraron las revisiones

29/12/2026. `ponytail-review` y `ponytail-audit` leyeron el proyecto antes del primer pull request de la fase. No encontraron datos perdidos ni secretos a la vista. Los textos se corrigieron. Lo que está en el código solo queda escrito aquí, porque está congelado.

**Los bytes escritos en el disco se contaron tres veces.** El disco del mini PC tiene tres capas: LVM, el cifrado y el propio disco. Linux cuenta cada escritura en cada una, y `scripts/rehearse.py` las suma todas. En los números en bruto de las seis ejecuciones, más de 99 de cada 100 valores se dividen exactamente por 3. Así que PostgreSQL escribió unos 8,0, 3,7 y 3,8 GB en la Fase 5, en el orden Go, Python y Rattle, y unos 7,8, 3,8 y 3,8 GB en la Fase 6, en el orden Rattle, Python y Go. El primero en correr sigue con el doble. Los archivos en bruto y los notebooks quedan con los números viejos, y nadie los edita.

**Una sospecha nueva sobre ese doble, sin verificar:** las ejecuciones siguientes pueden escribir lo mismo, y Linux puede contar una parte fuera del contenedor, porque PostgreSQL se reinicia antes de cada una. Las nueve ejecuciones también van a guardar los bytes que escribió el disco entero, para separar una cosa de la otra. PostgreSQL también se reinicia antes de la primera, así que esto solo no lo explica.

**Lo que tiene que hacer el programa corto,** porque `rehearse.py` solo lo hace cuando corre solo: mantener a Kafka lejos de los procesadores del consumer, dejar PostgreSQL ahí al final, quitar los contenedores después de un SIGTERM, y rechazar una carpeta que ya tiene resultados. También tiene que dar a cada ejecución su propio nombre de esquema, porque `rehearse.py` siempre usa `_1`, y contar cada escritura en el disco una sola vez.

## Las nueve ejecuciones

29/12/2026, en la mini PC. El asistente escribió el programa corto, lo probó con una carga pequeña y lo inició. El responsable del proyecto siguió las ejecuciones en la pantalla. El [informe final](../poc-report.es-419.md) tiene todos los números.

**Lo que muestra.** Los tres dejaron las mismas tablas en las nueve ejecuciones, sin perder ni repetir nada. En promedio, Go tardó 18 min 10 s, Python 18 min 34 s y Rattle 19 min 36 s. El orden de las ejecuciones no importó.

**La pregunta del doble, respondida en parte.** Docker dice otra vez que la primera ejecución escribió el doble. El propio disco dice que todas escribieron casi lo mismo, de 7,3 a 8,4 GB. Entonces la mayor parte del doble estaba en la cuenta. Por qué Docker no ve el resto no se sabe.

**Las ideas que cayeron.** Cada una vino del responsable del proyecto o del asistente, mirando las ejecuciones, y los números no coincidieron:

- **Go y Python estaban empatados.** Con los tres ciclos, Go estuvo siempre adelante.
- **Go no tiene lotes lentos al comienzo.** El responsable del proyecto los vio en `go_3`.
- **La limpieza automática de PostgreSQL causa esos lotes lentos.** También trabajó en las ejecuciones que no los tuvieron.
- **El comienzo es más rápido por la caché.** Los registros rechazados lo explican mejor: el 67% está en el primer quinto del catálogo. Nadie lo probó por separado.

**Errores del asistente.** Dijo que las tablas de una ejecución ocupan cerca de 1 GB, y ocupan 1,77 GB con los índices. Contó 250 eventos por día, a partir del feed de un solo día, y el catálogo tiene unos 385 para cada día de 2026. Los dos se corrigieron antes del informe. Las decisiones [29](../adr/0029-one-command-per-row-in-groups.es-419.md), [40](../adr/0040-a-large-response-is-saved-in-parts.es-419.md) y [62](../adr/0062-general-plans-for-the-consumers.es-419.md) se quedan con los 250 del día en que se tomaron, y 385 no las cambiaría.

**Lo que encontraron las revisiones del informe.** `ponytail-review` hizo de nuevo todas las cuentas a partir de los archivos en bruto, y `ponytail-audit` comparó el informe con el resto del proyecto. Ningún defecto nuevo en el código. Pero algunas frases decían más que los números: que una ejecución de cada uno basta para ver el 8%, que los decimales eran el único sospechoso de la demora al guardar, cuando el propio consumer en Rattle también trabaja más ahí, y que casi todos los registros rechazados están al comienzo. El informe ahora dice lo que se sabe.

**Lo que decidió el responsable del proyecto después de leer la lista.** El plan ya no dice que el informe está por llegar, ni que la primera ejecución escribió el doble. Y el informe tiene su propio lugar en el menú del sitio, y no en "Más". Es una excepción al congelamiento ([decisión 73](../adr/0073-nothing-that-runs-changes.es-419.md)), solo para el menú.

**No verificado:** cuánto de la demora de Rattle al guardar viene de PostgreSQL y cuánto del consumer, la lectura y la decodificación por separado, y por qué Rattle usa menos red. Los dos primeros piden código nuevo, que está congelado.

## El artículo y el fin del proyecto

29/12/2026. La fase, y con ella el proyecto, termina aquí. Lo que pedía el plan, y dónde está:

| Pedido | Entregado |
|---|---|
| Los tres consumers, medidos uno al lado del otro | [Nueve ejecuciones](#las-nueve-ejecuciones), con las mismas tablas en todas |
| Un informe | [El informe final](../poc-report.es-419.md) |
| Un artículo | [El artículo](../poc-article.es-419.md), en los tres idiomas |
| Los README y el sitio | Dicen que el proyecto está completo, y llevan al artículo |
| Una revisión final del catálogo de datos | [Nada que cambiar](../data-model.es-419.md): ninguna tabla o columna cambió desde la Fase 6, y los tests comparan cada una con su texto |
| Notas de la versión | Para el responsable del proyecto, que publica la `v0.5.0` |

**Quién escribió qué en el artículo.** El resumen, las secciones 1, 2 y 7, y la parte del "Plot twist" son del responsable del proyecto. El asistente escribió el resto, y releyó esas partes solo para ver si todo se conectaba. Encontró siete frases para corregir o completar, y el responsable las aceptó todas. Otro asistente también leyó el borrador, y de él vinieron tres cambios más.

**Una excepción más al congelamiento.** El responsable del proyecto pidió un [notebook](../../notebooks/measurements-phase-7.ipynb) de las nueve ejecuciones, más completo que los de los ensayos. Solo lee. Rehace las tablas y los gráficos a partir de los números en bruto, y los promedios son los del informe. También compara las nueve tablas fuera de PostgreSQL, con un número para cada fila, y busca cada offset del tópico. La [decisión 73](../adr/0073-nothing-that-runs-changes.es-419.md) lo dice.

**Pequeñas diferencias entre el notebook y el informe.** En la red, el notebook da de 1 a 2 bytes menos por registro en algunas ejecuciones, porque empieza y termina la cuenta en otras lecturas.

**Lo que encontraron las revisiones de este cambio.** El responsable del proyecto pidió las dos solo sobre lo que se entregó aquí, y no sobre todo el proyecto de nuevo. `ponytail-review` rehizo las cuentas a partir de los archivos en bruto, y dibujó los mismos gráficos, byte por byte. Los promedios estaban bien, y algunas frases no. El catálogo empieza en 1568, y no en 1728, que es el evento más antiguo que se guardó: el diario de la Fase 5 tenía el mismo error, y se corrigió. El tiempo para repetir las pruebas formales era de antes de la Fase 6. El cliente sin brokers se vio con un Kafka falso, y el texto no lo decía. `ponytail-audit` comparó las traducciones, y encontró lugares donde "con tests" o "con prueba formal" había cambiado.

**Queda como está, con el código congelado:**

- Lo que la Fase 6 [no corrigió](phase-6.es-419.md#el-final-de-la-fase), y los bytes que `rehearse.py` cuenta tres veces.
- GitHub avisa de una falla en Pillow, una biblioteca que Matplotlib trae para los notebooks: una división en su `ImageMath` puede terminar el programa. No había una versión corregida ese día. Ningún programa ni imagen tiene Pillow, y nada aquí usa `ImageMath`.

**No verificado:** nada se demostró de nuevo en esta fase, porque `rattle/` no cambió. La estimación del precio en el artículo no se probó en AWS.
