"""scripts/limpa_brutos.py: só sai do bucket o que o banco não cita."""

from scripts import limpa_brutos


def test_fica_o_que_o_banco_cita_e_sai_o_resto():
    todos = {
        "bcb_sgs/2026/11/02/182454Z_sgs_433_540656f19548.json": 100,
        "bcb_sgs/2026/11/02/182454Z_sgs_433_540656f19548.json.meta.json": 10,
        "bcb_sgs/2026/11/03/182454Z_sgs_433_540656f19548.json": 100,
        "rss_veiculos/2026/12/05/131737Z_uol_feed_97d69d7511c0.bin": 9000,
    }
    manter = {
        "bcb_sgs/2026/11/02/182454Z_sgs_433_540656f19548.json",
        "bcb_sgs/2026/11/02/182454Z_sgs_433_540656f19548.json.meta.json",
    }
    fica, sai = limpa_brutos.separa(todos, manter)
    assert set(fica) == manter
    assert set(sai) == set(todos) - manter
    texto = limpa_brutos.relatorio(fica, sai)
    assert texto.splitlines()[1].startswith("rss_veiculos")  # quem mais libera vem primeiro
    assert texto.splitlines()[-1].split() == ["total", "2", "0.0", "2", "0.0"]
