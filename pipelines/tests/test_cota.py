"""Vigia de cota: erro quando Storage ou banco passam do alerta do plano gratuito."""

import psycopg

from pipelines.jobs import cota

LIMITES = {"storage": 1024, "banco": 500}


def test_abaixo_do_alerta_nao_ha_erro_e_acima_ha_um_por_recurso():
    assert cota.avalia({"storage": 700 * cota.MB, "banco": 100 * cota.MB}, LIMITES, 70) == []
    assert cota.avalia({"storage": 717 * cota.MB, "banco": 100 * cota.MB}, LIMITES, 70) == [
        "cota storage: 717 MB de 1024 MB do plano gratuito (70%, alerta em 70%)"
    ]
    assert len(cota.avalia({"storage": 2000 * cota.MB, "banco": 499 * cota.MB}, LIMITES, 70)) == 2


class _Conn:
    def __init__(self, resposta):
        self.resposta = resposta

    def execute(self, _sql):
        if isinstance(self.resposta, Exception):
            raise self.resposta
        return self

    def fetchone(self):
        return self.resposta

    def rollback(self):
        pass


def test_run_le_os_limites_de_config_saude():
    assert cota.run(_Conn((10 * cota.MB, 10 * cota.MB))).errors == []
    erros = cota.run(_Conn((1100 * cota.MB, 10 * cota.MB))).errors
    assert len(erros) == 1 and erros[0].startswith("cota storage: 1100 MB de 1024 MB")


def test_sem_a_funcao_no_banco_vira_aviso():
    r = cota.run(_Conn(psycopg.errors.UndefinedFunction("function cota.uso() does not exist")))
    assert r.errors == [] and r.warnings and r.warnings[0].startswith("cota: uso não medido")
