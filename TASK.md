# IA-06 · Text-to-SQL sobre tus bases (read-only, con guardas)

> Propuesta técnica independiente. Agente que traduce lenguaje natural a **SQL read-only**
> contra los esquemas ya indexados, con guardas fuertes (solo SELECT, prod bloqueado).
> En la línea de tu skill `explorar-datos`. Estándar `base-api` (Java 21 + Spring Boot 4).

---

## 1. Contexto y objetivo

Cada servicio tiene su propio schema PostgreSQL (DB-per-service) con migraciones Flyway.
Responder *"¿cuántos jobs quedaron en estado FAILED la última semana?"* o *"¿qué usuarios
tienen MFA activo?"* exige conocer el modelo de cada base. Un agente Text-to-SQL baja esa
barrera, pero **sin guardas es peligroso**: un LLM puede generar un `DELETE`, un `UPDATE`
o un `SELECT` que escanea millones de filas.

**Objetivo:** un agente que, con el **schema como contexto** (ya lo tenés indexado),
genere SQL, la **valide como estrictamente read-only** por parsing del árbol (no por
regex), la ejecute contra una réplica/entorno seguro y devuelva resultados + la SQL usada,
con **prod bloqueado por diseño**.

## 2. Alcance

**In:** recuperación del schema relevante, generación de SQL, **validación AST read-only**,
límites (LIMIT forzado, timeout, `EXPLAIN` previo de costo), ejecución sobre conexión de
solo lectura, respuesta con SQL + resultado + explicación.

**Out:** escritura de cualquier tipo, acceso a producción, JOINs cross-database sin
federación explícita, exposición pública sin auth.

## 3. Decisiones arquitectónicas (trade-offs)

| Decisión | Elección | Trade-off |
|----------|----------|-----------|
| Seguridad de la SQL | Parseo **AST** (JSqlParser), no regex | Robusto: rechaza cualquier statement que no sea un SELECT puro |
| Defensa en profundidad | Usuario de BD **read-only** + réplica + `statement_timeout` | Aunque el AST fallara, la BD no puede escribir |
| Prod | Bloqueado por configuración (allowlist de entornos) | Nunca toca datos productivos; principio de menor privilegio |
| Contexto de schema | RAG sobre el schema indexado (tablas/columnas relevantes) | No mete todo el schema en el prompt; escala a muchas tablas |
| Costo de query | `EXPLAIN` previo + `LIMIT` forzado | Evita full scans accidentales |

## 4. Arquitectura

```mermaid
flowchart TB
    NL[Pregunta en lenguaje natural] --> RET[Recuperar schema relevante<br/>RAG sobre tablas/columnas]
    RET --> GEN[Generar SQL<br/>LLM por puerto]
    GEN --> VAL{Validación AST<br/>solo SELECT?}
    VAL -->|no| REJ[Rechazo + motivo]
    VAL -->|sí| EXP[EXPLAIN + LIMIT + timeout]
    EXP --> RUN[(Ejecutar<br/>conexión READ-ONLY · réplica)]
    RUN --> OUT[Resultado + SQL + explicación]
```

## 5. Stack por capa

- **Backend (JVM):** `text-to-sql-service`, Java 21 + Spring Boot 4 hexagonal.
  `application.AnswerWithSqlUseCase`; `SqlGuardPort` (validación AST con **JSqlParser**);
  `SchemaRetrievalPort` (RAG); `ReadOnlyQueryPort` (datasource con usuario read-only).
- **Guardas:** datasource dedicado con rol `SELECT`-only; `statement_timeout` y
  `default_transaction_read_only=on`; allowlist de entornos (prod excluido).
- **Contexto de schema:** reusa la indexación de `mk5-toolkit`/`explorar-datos`;
  recuperación híbrida (IA-03) porque las tablas/columnas son identificadores.
- **Observabilidad:** SQL generada (auditable), filas devueltas, tiempo, rechazos por guarda.

## 6. Contrato

```
POST /v1/nl2sql/query
{ "question":"¿cuántos jobs FAILED en la última semana?", "service":"async-job-engine" }
→ 200 {
  "sql":"SELECT count(*) FROM jobs WHERE status='FAILED' AND created_at > now()-interval '7 days' LIMIT 1000",
  "rows":[ { "count": 128 } ],
  "readOnlyVerified": true,
  "explainCostOk": true
}
# Un statement no-SELECT → 422 con motivo; prod → 403 por diseño.
```

## 7. Roadmap por fases

1. **F1 — Guardas primero:** `SqlGuardPort` (AST) + datasource read-only + tests de
   ataque (intentos de INSERT/UPDATE/DELETE/DDL, subqueries maliciosas). *DoD:* todo
   lo que no sea SELECT puro se rechaza.
2. **F2 — Generación con schema:** recuperación de tablas relevantes + generación SQL.
3. **F3 — Ejecución segura:** EXPLAIN, LIMIT forzado, timeout, respuesta con SQL.
4. **F4 — UX + auditoría:** explicación en lenguaje natural del resultado; log de auditoría.

## 8. Observabilidad, seguridad y testing

- **Seguridad (lo central):** defensa en profundidad —AST **y** rol de BD read-only **y**
  prod bloqueado—. Auditoría completa de cada SQL ejecutada. LLM local (IA-07) para no
  exponer estructura de datos.
- **Testing:** batería de *SQL injection / statement smuggling* que debe fallar siempre;
  golden set pregunta→SQL esperada; Testcontainers con schema real de un servicio.
- **Observabilidad:** rechazos por guarda (señal de prompts peligrosos), latencia, filas.

## 9. Riesgos y mitigaciones

| Riesgo | Mitigación |
|--------|-----------|
| SQL destructiva generada | AST read-only + rol de BD sin permisos de escritura |
| Full scan que tumba la base | EXPLAIN previo + LIMIT + statement_timeout + réplica |
| SQL correcta pero que responde otra cosa | Devolver siempre la SQL para revisión; explicación |
| Acceso a datos productivos | Prod excluido por allowlist de entornos (no configurable en runtime) |

## 10. Definition of Done

- [ ] Validación AST que rechaza todo lo que no sea SELECT puro (con batería de ataques).
- [ ] Ejecución sobre datasource read-only, réplica, con timeout y LIMIT forzado.
- [ ] Prod bloqueado por diseño; auditoría de cada SQL.
- [ ] Recuperación de schema relevante; respuesta con SQL + resultado + explicación.
- [ ] Testcontainers + tests de seguridad verdes; ArchUnit y CI en verde.
