"""Pendências conhecidas (config/pendencias.yaml): erro que depende da fonte vira aviso.

Entre 18/11 e 05/12/2026 a coleta falhou todos os dias pelo mesmo erro do TSE; com o job
sempre vermelho, um erro novo não se destacava. Aqui o erro listado, com o texto exato e
dentro do prazo, passa para os avisos. Nada muda no dado: a trava que recusou a gravação
já agiu antes.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

import yaml

from pipelines.config import CONFIG_DIR
from pipelines.jobs.report import Report


@dataclass(frozen=True)
class Pendencia:
    erro: str
    motivo: str
    ate: date


def load(config_dir: Path = CONFIG_DIR) -> list[Pendencia]:
    arquivo = config_dir / "pendencias.yaml"
    if not arquivo.is_file():
        return []
    data = yaml.safe_load(arquivo.read_text(encoding="utf-8")) or {}
    out = []
    for p in data.get("pendencias") or []:
        if not isinstance(p.get("ate"), date):
            raise ValueError(f"pendencias.yaml: `ate` precisa ser uma data (AAAA-MM-DD): {p}")
        if not (p.get("erro") and p.get("motivo")):
            raise ValueError(f"pendencias.yaml: `erro` e `motivo` são obrigatórios: {p}")
        out.append(Pendencia(p["erro"].strip(), " ".join(p["motivo"].split()), p["ate"]))
    return out


def aplica(report: Report, pendencias: list[Pendencia], hoje: date) -> Report:
    """Move para os avisos os erros de pendência em vigor. Devolve o mesmo relatório."""
    validas = {p.erro: p for p in pendencias if hoje <= p.ate}
    erros = []
    for e in report.errors:
        p = validas.get(e.strip())
        if p:
            report.warnings.append(f"pendência conhecida até {p.ate:%d/%m/%Y}: {e} ({p.motivo})")
        else:
            erros.append(e)
    report.errors[:] = erros
    return report
