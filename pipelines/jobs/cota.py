"""Uso do plano gratuito do Supabase (config/saude.yaml, `cotas`).

O Storage passou da cota em 05/12/2026 e o Supabase restringiu o projeto inteiro, API
do site incluída. Este vigia roda todo dia com o job `atrasos` e vira erro quando o
Storage ou o banco passam de `alerta_pct` do limite, com tempo de limpar antes de travar.

Os números vêm de `cota.uso()` (supabase/migrations/20261207000000_cota.sql): o papel
`coletor` não lê `storage.objects` diretamente.
"""

from __future__ import annotations

from pathlib import Path

import psycopg
import yaml

from pipelines.config import CONFIG_DIR
from pipelines.jobs.report import Report

MB = 1024 * 1024


def avalia(uso: dict[str, int], limites_mb: dict[str, int], alerta_pct: int) -> list[str]:
    """Um erro por recurso que passou de `alerta_pct` do limite. `uso` em bytes."""
    erros = []
    for recurso, limite_mb in sorted(limites_mb.items()):
        usado = uso.get(recurso, 0) / MB
        pct = 100 * usado / limite_mb
        if pct >= alerta_pct:
            erros.append(
                f"cota {recurso}: {usado:.0f} MB de {limite_mb} MB do plano gratuito "
                f"({pct:.0f}%, alerta em {alerta_pct}%)"
            )
    return erros


def run(conn: psycopg.Connection, config_dir: Path = CONFIG_DIR) -> Report:
    report = Report()
    cfg = yaml.safe_load((config_dir / "saude.yaml").read_text(encoding="utf-8")).get("cotas")
    if not cfg:
        return report
    try:
        row = conn.execute("select storage_bytes, banco_bytes from cota.uso()").fetchone()
    except psycopg.Error as exc:  # sem a função (migração não aplicada), o vigia avisa e segue
        conn.rollback()
        report.warnings.append(f"cota: uso não medido ({str(exc).splitlines()[0]})")
        return report
    uso = {"storage": int(row[0]), "banco": int(row[1])}
    report.errors += avalia(
        uso, {"storage": cfg["storage_mb"], "banco": cfg["banco_mb"]}, cfg["alerta_pct"]
    )
    return report
