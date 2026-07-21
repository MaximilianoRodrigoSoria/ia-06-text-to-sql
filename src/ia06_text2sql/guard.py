"""IA-06 · Guarda de seguridad: valida que la SQL sea estrictamente read-only.

Usa el AST de sqlglot (no regex): parsea, exige un único statement y que sea un
SELECT puro (o un WITH cuyo cuerpo sea SELECT). Rechaza cualquier nodo DML/DDL o
comando en cualquier parte del árbol, y funciones peligrosas conocidas.

Es la primera línea de defensa; en producción se combina con un rol de BD
read-only y prod bloqueado (defensa en profundidad).
"""
from __future__ import annotations

from dataclasses import dataclass

import sqlglot
from sqlglot import exp

# Nodos que jamás deben aparecer en una consulta de solo lectura.
# Se resuelven por nombre con getattr para ser robustos entre versiones de sqlglot.
_FORBIDDEN_NAMES = [
    "Insert", "Update", "Delete", "Merge",
    "Create", "Drop", "Alter", "TruncateTable",
    "Command",   # p. ej. TRUNCATE/GRANT/COPY sin parser dedicado
    "Grant", "Set",
]
_FORBIDDEN_NODES = tuple(
    getattr(exp, name) for name in _FORBIDDEN_NAMES if hasattr(exp, name)
)

_FORBIDDEN_FUNCS = {"pg_sleep", "pg_read_file", "lo_import", "lo_export", "dblink", "copy"}


@dataclass
class GuardResult:
    ok: bool
    reason: str = ""


class SqlReadOnlyGuard:
    def __init__(self, dialect: str = "postgres") -> None:
        self.dialect = dialect

    def validate(self, sql: str) -> GuardResult:
        sql = (sql or "").strip()
        if not sql:
            return GuardResult(False, "SQL vacía")

        try:
            statements = sqlglot.parse(sql, read=self.dialect)
        except Exception as exc:  # error de parseo -> rechazo conservador
            return GuardResult(False, f"No parseable: {exc}")

        statements = [s for s in statements if s is not None]
        if len(statements) == 0:
            return GuardResult(False, "Sin statements válidos")
        if len(statements) > 1:
            return GuardResult(False, "Múltiples statements no permitidos (statement smuggling)")

        stmt = statements[0]

        # El statement raíz debe ser SELECT, UNION o WITH->SELECT.
        root = stmt
        if isinstance(root, exp.With):
            root = root.this
        if not isinstance(root, (exp.Select, exp.Union, exp.Subquery)):
            return GuardResult(False, f"Statement raíz no es SELECT: {type(stmt).__name__}")

        # Ningún nodo prohibido en TODO el árbol (incluye CTEs y subconsultas).
        for node in stmt.walk():
            node = node[0] if isinstance(node, tuple) else node
            if isinstance(node, _FORBIDDEN_NODES):
                return GuardResult(False, f"Operación no permitida: {type(node).__name__}")
            if isinstance(node, exp.Anonymous):
                name = (node.this or "").lower() if isinstance(node.this, str) else ""
                if name in _FORBIDDEN_FUNCS:
                    return GuardResult(False, f"Función peligrosa: {name}")
            if isinstance(node, exp.Func):
                fname = node.sql_name().lower() if hasattr(node, "sql_name") else ""
                if fname in _FORBIDDEN_FUNCS:
                    return GuardResult(False, f"Función peligrosa: {fname}")

        return GuardResult(True, "SELECT read-only verificado")

    def enforce_limit(self, sql: str, default_limit: int = 1000) -> str:
        """Fuerza un LIMIT si no hay, para evitar full scans accidentales."""
        try:
            tree = sqlglot.parse_one(sql, read=self.dialect)
        except Exception:
            return sql
        if isinstance(tree, exp.Select) and not tree.args.get("limit"):
            tree = tree.limit(default_limit)
        return tree.sql(dialect=self.dialect)
