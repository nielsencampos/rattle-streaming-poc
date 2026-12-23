# Arquitectura

[English](architecture.md) · [Português (Brasil)](architecture.pt-BR.md) · **Español (Latinoamérica)**

Cómo encajan las partes. Esta página crece con cada pull request y dice qué existe y qué es todavía un plan.

## Contexto

```mermaid
flowchart LR
    usgs["USGS<br/>feeds públicos de terremotos"]
    poc["<b>rattle-streaming-poc</b><br/>lee, verifica y guarda los terremotos"]
    assistant["Asistente de IA<br/>pregunta sobre los terremotos"]

    usgs -->|"GeoJSON por HTTPS"| poc
    assistant -->|"MCP, solo lectura"| poc
```

El USGS publica cada terremoto y lo cambia después, cuando una persona lo revisa. El proyecto sigue esos cambios, guarda la versión actual de cada evento y responde preguntas sobre ellos.

## Lo que existe hoy

| Parte | Escrita en | Fase | Situación |
|---|---|---|---|
| Verificaciones de los textos y de los docs | Python | 1 | Lista |
| Kafka, PostgreSQL y las tablas | Docker y SQL | 1 | Planeada |
| Producer | Python | 1 | Planeada |
| Clientes de Kafka y PostgreSQL | Rattle | 2 a 4 | Planeada |
| Consumer | Rattle | 5 | Planeada |
| Servidor MCP | Python | 6 | Planeada |

Los motivos de cada elección están en las [decisiones](adr/README.es-419.md), y el orden del trabajo está en el [plan](plan-1.0.es-419.md).
