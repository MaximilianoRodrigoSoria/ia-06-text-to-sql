"""IA-06 · Agente Text-to-SQL (read-only).

Flujo: el LLM genera SQL con el schema como contexto -> la GUARDA la valida como
read-only por AST -> se fuerza un LIMIT. No ejecuta contra la BD en esta demo
offline (devuelve la SQL validada); en producción se ejecuta con un datasource de
rol read-only sobre una réplica, con prod bloqueado por allowlist de entornos.

El generador por defecto es un `StubLLM` reforzado con un mapeo determinista para
que la demo sea reproducible; en producción se enchufa un LLM real por el puerto.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from ia_core.llm import LLMPort, StubLLM
from .guard import GuardResult, SqlReadOnlyGuard


@dataclass
class SqlAnswer:
    question: str
    sql: str | None
    guard: GuardResult
    read_only_verified: bool
    limited_sql: str | None = None
    blocked_env: bool = False


# Generador determinista para la demo (pregunta -> SQL). En prod: LLM por puerto.
def _demo_generator(question: str, schema: str) -> str:
    q = question.lower()
    if "failed" in q and "job" in q:
        return ("SELECT count(*) FROM jobs WHERE status = 'FAILED' "
                "AND created_at > now() - interval '7 days'")
    if "mfa" in q:
        return "SELECT count(*) FROM users WHERE mfa_enabled = true"
    if "payment" in q or "pago" in q:
        return "SELECT status, count(*) FROM payments GROUP BY status"
    return "SELECT 1"


class Text2SqlAgent:
    def __init__(self, guard: SqlReadOnlyGuard | None = None,
                 llm: LLMPort | None = None,
                 generator: Callable[[str, str], str] | None = None,
                 blocked_environments: tuple[str, ...] = ("prod", "production")) -> None:
        self.guard = guard or SqlReadOnlyGuard()
        self.llm = llm or StubLLM()
        self.generator = generator or _demo_generator
        self.blocked_environments = blocked_environments

    def answer(self, question: str, schema: str = "", environment: str = "dev") -> SqlAnswer:
        if environment.lower() in self.blocked_environments:
            return SqlAnswer(question, None, GuardResult(False, "Entorno de producción bloqueado"),
                             read_only_verified=False, blocked_env=True)
        sql = self.generator(question, schema)
        guard = self.guard.validate(sql)
        if not guard.ok:
            return SqlAnswer(question, sql, guard, read_only_verified=False)
        limited = self.guard.enforce_limit(sql)
        return SqlAnswer(question, sql, guard, read_only_verified=True, limited_sql=limited)
