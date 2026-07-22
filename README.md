<p align="center">
<a href="https://www.linkedin.com/in/soriamaximilianorodrigo/" target="_blank" rel="noopener noreferrer">
<img width="100%" height="100%" src="docs/img/banner.gif" alt="ia-06-text-to-sql"></a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square" alt="Python-3.11+">
  <img src="https://img.shields.io/badge/text--to--SQL-read__only-14B8A6?style=flat-square" alt="text--to--SQL-read__only">
  <img src="https://img.shields.io/badge/guard-sqlglot_AST-22D3EE?style=flat-square" alt="guard-sqlglot_AST">
  <img src="https://img.shields.io/badge/tests-security-1DE9B6?style=flat-square" alt="tests-security">
</p>

<p align="center">
  <img src="https://readme-typing-svg.demolab.com?font=Fira+Code&weight=600&size=22&pause=1000&color=1DE9B6&center=true&vCenter=true&width=820&lines=lenguaje+natural+-%3E+SQL+read-only;validaci%C3%B3n+por+AST%2C+no+regex;defensa+en+profundidad+%C2%B7+prod+bloqueado" alt="typing SVG">
</p>

<hr/>

<h1 align="center">ia-06-text-to-sql</h1>

<p align="center">
<b>Text-to-SQL read-only</b>: traduce lenguaje natural a SQL y la valida como estrictamente de solo lectura por <b>AST</b>, con prod bloqueado.
</p>

## ¿Qué resuelve este proyecto?

Un Text-to-SQL baja la barrera para consultar datos, pero **sin guardas es peligroso**: un LLM puede generar un `DELETE`, un `UPDATE` o un scan de millones de filas. Este proyecto genera SQL con el schema como contexto y la **valida como estrictamente read-only parseando el árbol (AST) con sqlglot** —no por regex—, fuerza un `LIMIT` y bloquea producción por diseño.

## ¿Qué pasos sigue?

La SQL generada pasa por una guarda AST que rechaza todo lo que no sea un SELECT puro (incluye statement smuggling y funciones peligrosas); recién entonces se ejecuta con LIMIT sobre un entorno seguro.

```mermaid
flowchart TB
    NL[Pregunta] --> GEN[Genera SQL · LLM]
    GEN --> VAL{Guarda AST: solo SELECT?}
    VAL -->|no| REJ[Rechazo + motivo]
    VAL -->|sí| LIM[LIMIT forzado]
    LIM --> OUT[SQL verificada]
```

## Componentes principales

- **`SqlReadOnlyGuard`** — valida por AST (sqlglot); rechaza DML/DDL, smuggling y funcs peligrosas.
- **`Text2SqlAgent`** — genera, valida, fuerza LIMIT; prod bloqueado por allowlist.
- **Batería de ataques** — INSERT/UPDATE/DELETE/DROP/TRUNCATE/GRANT/`;` siempre rechazados.

## ¿Por qué así?

Defensa en profundidad: el AST **y** (en producción) un rol de BD read-only **y** prod excluido por configuración. Validar por árbol en vez de regex es robusto contra evasiones; devolver siempre la SQL la hace auditable.

## Uso

```bash
pip install -e ".[dev]"
pytest -q
```

> Parte del portafolio de **Maximiliano Rodrigo Soria** — capa de IA sobre el ecosistema
> de 9 backends. Corre **offline** (embedder por hashing + LLM stub deterministas);
> en producción se cambian los adaptadores por los reales (IA-07 local / API OpenAI-compatible)
> por los mismos puertos. Diseño y contrato completos en [`TASK.md`](./TASK.md).
