"""Pendência conhecida (config/pendencias.yaml): vira aviso só com o texto exato e no prazo."""

from datetime import date

import pytest

from pipelines import pendencias
from pipelines.jobs.report import Report

TSE = "eleições: eleitos ≠ vagas: DEPUTADO FEDERAL: 505 eleitos, 513 vagas"
P = [pendencias.Pendencia(TSE, "arquivo do TSE incompleto", date(2027, 1, 15))]


def test_erro_listado_vira_aviso_e_o_resto_continua_erro():
    r = Report(errors=[TSE, "bcb_sgs_433: 500"], warnings=["já havia"])
    pendencias.aplica(r, P, date(2026, 12, 6))
    assert r.errors == ["bcb_sgs_433: 500"]
    assert r.warnings == [
        "já havia",
        f"pendência conhecida até 15/01/2027: {TSE} (arquivo do TSE incompleto)",
    ]


def test_prazo_vencido_ou_texto_diferente_volta_a_ser_erro():
    r = Report(errors=[TSE])
    assert pendencias.aplica(r, P, date(2027, 1, 15)).errors == []
    r = Report(errors=[TSE])
    assert pendencias.aplica(r, P, date(2027, 1, 16)).errors == [TSE]
    outro = TSE.replace("505", "504")
    assert pendencias.aplica(Report(errors=[outro]), P, date(2026, 12, 6)).errors == [outro]


def test_arquivo_do_repositorio_e_valido_e_sem_arquivo_nao_ha_pendencia(tmp_path):
    for p in pendencias.load():
        assert p.erro and p.motivo and isinstance(p.ate, date)
    assert pendencias.load(tmp_path) == []
    (tmp_path / "pendencias.yaml").write_text(
        "pendencias:\n  - {erro: x, motivo: y, ate: sem prazo}\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="ate"):
        pendencias.load(tmp_path)
