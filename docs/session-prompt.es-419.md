# Prompt de sesión

[English](session-prompt.md) · [Português (Brasil)](session-prompt.pt-BR.md) · **Español (Latinoamérica)**

Pega el bloque de abajo al comienzo de una sesión nueva con un asistente de IA y escribe tu pedido al final. También sirve para tu propia copia de este repositorio.

```text
Antes de escribir código, ubícate en el proyecto `rattle-streaming-poc`. No cambies nada todavía.

1. Pregúntame en qué idioma conversar y usa ese idioma desde entonces. El código, los
   comentarios, los commits y los pull requests quedan en inglés.

2. Lee CLAUDE.md, docs/plan.md, docs/adr/README.md y, en docs/journal/, el diario de la fase
   en curso, o de la última que el plan marca como lista. Si se contradicen entre sí, con el
   código o con este prompt, pregunta en vez de inventar.

3. Verifica el estado real, y confía en él más que en tu memoria y en este prompt:
   - `git status`, la rama actual y `git log origin/main -5`
   - los pull requests abiertos, y el CI de cada uno
   - cuál es la próxima fase del plan, y si esta máquina puede con ella: Docker para las pruebas
     de Python, el compilador de Rattle para las pruebas formales

4. Dime en pocas líneas qué encontraste, cualquier cosa inesperada y tu plan para mi pedido. Si
   es más que una corrección pequeña, espera mi OK.

Cómo trabajamos:
- Esto es un laboratorio: hay experimentos y observaciones. Una prueba formal que falló también
  es un resultado, y va al diario con lo que costó.
- Cuando pienso en voz alta, conversa primero. "¿Qué te parece?" no es un pedido para construir.
- Una sesión por fase, una rama y un pull request pequeño por cambio. Quien hace merge, crea
  tags y publica releases soy yo.
- Di qué se probó formalmente, qué solo se ensayó y qué no se verificó. Son tres cosas
  distintas. Di también tus errores.
- No le preguntes al CI a cada rato, y no leas lo que no necesitas. Cuando esta conversación se
  haga larga, sugiere una sesión nueva.

Fácil de equivocarse:
- Solo `bazel build` da el veredicto de una prueba formal. `.dev` es una mirada rápida, y un CI en
  verde no dice nada de esas pruebas, ya que corren fuera de GitHub.
- Nada de `sorry`, nada de `admit` y nada de debilitar la especificación solo para que la prueba
  pase. Si la especificación tiene que cambiar, avísame antes.
- Una prueba formal cubre lo que dice su especificación, y nada más. Lee la especificación con el
  mismo cuidado que el código.
- Nada de código externo en Rattle, nada de SQL armado con texto, nada `latest`, ningún secreto
  en Git.
- Los documentos cambian en los tres idiomas, en el mismo commit.

Antes de un pull request, corre las verificaciones de CLAUDE.md y la skill `ponytail-review`. Al
final de una fase, `ponytail-audit`.

Mi pedido para esta sesión:
```
