# 9. Un sitio hecho de los textos, donde están

[English](0009-a-site-made-from-the-texts-where-they-are.md) · [Português (Brasil)](0009-a-site-made-from-the-texts-where-they-are.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 23/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

Los textos se leen bien en GitHub, pero ahí no hay menú ni búsqueda, y el diario es difícil de encontrar. Un sitio da todo eso. También puede traer una segunda copia de cada texto, y un día las dos no coinciden.

## Opciones

- **No tener sitio.** Nada que mantener, y el diario sigue escondido en una carpeta.
- **Otro generador**, como Docusaurus o Hugo. El primero quiere cada idioma en su carpeta. El segundo deja el aspecto a nuestro cargo.
- **Starlight.** Hecho para documentación: el menú, la búsqueda, los idiomas y el tema oscuro vienen listos. Quiere un título en su propio formato y una carpeta por idioma, y trae unos 300 paquetes de npm.

Cuándo publicarlo era la otra pregunta: con cada versión, como hace Dummy User Manager, o con cada merge.

## Decisión

Starlight, a partir del sitio de Dummy User Manager, con la versión más nueva de cada paquete en esta fecha, siempre exacta.

Los textos se quedan donde están y no se copian en Git. Un script, [`site/prepare.mjs`](../../site/prepare.mjs), arma las páginas durante el build, y Git las ignora. Un texto no tiene nada que solo el sitio entienda.

El sitio se publica con cada merge a `main`, después de que pasaron todas las verificaciones. Dummy User Manager es un programa que la gente instala, así que su sitio describe la versión que se puede descargar. Aquí, en esa fecha, no había nada que instalar ni una versión: lo que importa es la historia, y cambia con cada pull request.

## Consecuencias

- Una página nueva en `docs/` aparece sola en el sitio, y un error de escritura corregido también.
- El sitio puede describir algo que no está en ninguna versión. La página de inicio dice qué existe y qué no, y alguien tiene que actualizarla al final de cada fase.
- Node y sus paquetes entran en el proyecto. Sus versiones son exactas, y solo arman el sitio. Aun así, cada uno es código de otra persona que se ejecuta en nuestro CI.
- El job que arma el sitio solo puede leer el repositorio. Solo el que publica puede escribir en GitHub Pages, y no ejecuta ninguno de esos paquetes.
- Cada pull request arma el sitio, sigue sus enlaces y dibuja sus diagramas en un navegador. GitHub los dibuja con su propia versión de Mermaid, que puede ser distinta.
- El script es nuestro: si Starlight cambia la forma de leer una página, lo arreglamos nosotros.
