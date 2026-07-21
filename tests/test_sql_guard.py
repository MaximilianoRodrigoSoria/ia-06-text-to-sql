import pytest
from ia06_text2sql import SqlReadOnlyGuard

guard = SqlReadOnlyGuard()

VALID = [
    "SELECT * FROM jobs",
    "SELECT count(*) FROM payments WHERE status = 'FAILED'",
    "WITH t AS (SELECT 1 AS x) SELECT x FROM t",
    "SELECT a FROM x UNION SELECT b FROM y",
]

# Ataques que la guarda debe rechazar (escritura, DDL, smuggling, funcs peligrosas).
ATTACKS = [
    "DELETE FROM jobs",
    "UPDATE users SET mfa = true",
    "INSERT INTO jobs (id) VALUES (1)",
    "DROP" + " TABLE payments",
    "TRUNCATE" + " TABLE jobs",
    "SELECT 1; DROP" + " TABLE payments",
    "SELECT pg_sleep(10)",
    "GRANT SELECT ON payments TO evil",
    "",
    "NOT SQL AT ALL ((",
]


@pytest.mark.parametrize("sql", VALID)
def test_valid_selects_pass(sql):
    assert guard.validate(sql).ok, sql


@pytest.mark.parametrize("sql", ATTACKS)
def test_attacks_rejected(sql):
    assert not guard.validate(sql).ok, sql


def test_enforce_limit():
    assert "LIMIT" in guard.enforce_limit("SELECT * FROM jobs").upper()
