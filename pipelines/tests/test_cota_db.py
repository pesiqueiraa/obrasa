"""cota.uso() (supabase/migrations/20261207000000_cota.sql) com o papel do pipeline.

Precisa do Postgres com as migrações: `DATABASE_URL=... uv run pytest -m db`.
"""

import pytest

from pipelines import db
from pipelines.jobs import cota

pytestmark = pytest.mark.db


def test_coletor_mede_o_uso_sem_ler_o_storage_direto():
    with db.connect() as conn:
        storage, banco = conn.execute(
            "select storage_bytes, banco_bytes from cota.uso()"
        ).fetchone()
        assert storage >= 0 and banco > 0
        relatorio = cota.run(conn)
        assert relatorio.warnings == []  # a função existe e o coletor pode chamar
