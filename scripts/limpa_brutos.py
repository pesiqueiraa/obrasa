"""Uso do bucket `raw` por fonte e limpeza do que o banco não cita.

O Storage do plano gratuito encheu em 05/12/2026: cada execução regravava a mesma resposta
com outro horário no nome, e as notícias guardavam o feed bruto de 16 veículos a cada 30
minutos. A coleta não faz mais isso (pipelines/raw_store.py, pipelines/jobs/noticias.py);
este script apaga o que ficou acumulado.

  uv run python scripts/limpa_brutos.py            # só mostra o uso; não apaga nada
  uv run python scripts/limpa_brutos.py --apagar   # apaga o que o banco não cita

Fica guardado todo objeto citado em alguma coluna `raw_object` ou `raw_objects` do banco
(e em `marcos_verificacoes.normas`), com o seu `.meta.json`: é o que a auditoria relê.
`news_articles.raw_object` não conta: nada relê o feed de uma notícia, e as matérias novas
já não apontam para arquivo.

A lista vem da tabela `storage.objects` (por SQL, porque a API do Storage responde 402
enquanto o projeto está acima da cota); o apagamento é pela API do Storage, que também
remove o arquivo. Precisa de DATABASE_URL com leitura em `storage.objects` (a conexão do
usuário postgres), SUPABASE_URL e SUPABASE_SERVICE_ROLE_KEY. Se a API recusar o
apagamento com o projeto restrito, apague a pasta `rss_veiculos/` pelo painel do Supabase
(Storage > raw) e rode de novo.
"""

from __future__ import annotations

import os
import sys
from collections import defaultdict

import httpx
import psycopg
from psycopg import sql

BUCKET = "raw"
PREFIXO = f"storage://{BUCKET}/"
SEM_RELEITURA = {"news_articles"}
LOTE = 200


def citados(conn: psycopg.Connection) -> set[str]:
    """Caminhos no bucket citados pelo banco, com o `.meta.json` de cada um."""
    refs: set[str] = set()
    colunas = conn.execute(
        """
        select c.table_name, c.column_name, c.data_type
          from information_schema.columns c
          join information_schema.tables t using (table_schema, table_name)
         where c.table_schema = 'public' and t.table_type = 'BASE TABLE'
           and (c.column_name in ('raw_object', 'raw_objects')
                or (c.table_name, c.column_name) = ('marcos_verificacoes', 'normas'))
        """
    ).fetchall()
    for tabela, coluna, tipo in colunas:
        if tabela in SEM_RELEITURA:
            continue
        t, c = sql.Identifier(tabela), sql.Identifier(coluna)
        if tipo == "ARRAY":
            consulta = sql.SQL("select distinct unnest({}) from {}").format(c, t)
        elif tipo == "jsonb":
            consulta = sql.SQL("select distinct v from {}, jsonb_each_text({}) as e(k, v)").format(
                t, c
            )
        else:
            consulta = sql.SQL("select distinct {} from {}").format(c, t)
        refs |= {r[0] for r in conn.execute(consulta) if r[0]}
    caminhos = {r.removeprefix(PREFIXO) for r in refs if r.startswith(PREFIXO)}
    return caminhos | {c + ".meta.json" for c in caminhos}


def objetos(conn: psycopg.Connection) -> dict[str, int]:
    """{caminho: bytes} de tudo o que está no bucket."""
    return {
        nome: int(tamanho or 0)
        for nome, tamanho in conn.execute(
            "select name, (metadata->>'size')::bigint from storage.objects where bucket_id = %s",
            (BUCKET,),
        )
    }


def separa(todos: dict[str, int], manter: set[str]) -> tuple[dict[str, int], dict[str, int]]:
    """(fica, sai). Sai o que o banco não cita."""
    fica = {c: b for c, b in todos.items() if c in manter}
    return fica, {c: b for c, b in todos.items() if c not in manter}


def relatorio(fica: dict[str, int], sai: dict[str, int]) -> str:
    por_fonte: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0, 0])
    for grupo, desloca in ((fica, 0), (sai, 2)):
        for caminho, tamanho in grupo.items():
            linha = por_fonte[caminho.split("/", 1)[0]]
            linha[desloca] += 1
            linha[desloca + 1] += tamanho
    mb = 1024 * 1024
    linhas = [f"{'fonte':<28}{'fica':>8}{'MB':>10}{'sai':>9}{'MB':>10}"]
    for fonte, (n_f, b_f, n_s, b_s) in sorted(por_fonte.items(), key=lambda x: -x[1][3]):
        linhas.append(f"{fonte:<28}{n_f:>8}{b_f / mb:>10.1f}{n_s:>9}{b_s / mb:>10.1f}")
    linhas.append(
        f"{'total':<28}{len(fica):>8}{sum(fica.values()) / mb:>10.1f}"
        f"{len(sai):>9}{sum(sai.values()) / mb:>10.1f}"
    )
    return "\n".join(linhas)


def apaga(caminhos: list[str], base: str, chave: str) -> None:
    cabecalhos = {"Authorization": f"Bearer {chave}", "apikey": chave}
    with httpx.Client(timeout=120) as client:
        for i in range(0, len(caminhos), LOTE):
            r = client.request(
                "DELETE",
                f"{base}/storage/v1/object/{BUCKET}",
                headers=cabecalhos,
                json={"prefixes": caminhos[i : i + LOTE]},
            )
            if r.status_code >= 400:
                raise RuntimeError(
                    f"o Storage recusou o apagamento ({r.status_code} {r.text[:300]}); "
                    f"{i} de {len(caminhos)} objetos apagados até aqui"
                )
            print(f"apagados {min(i + LOTE, len(caminhos))} de {len(caminhos)}")


def main(argv: list[str]) -> int:
    if argv not in ([], ["--apagar"]):
        print(__doc__)
        return 2
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        fica, sai = separa(objetos(conn), citados(conn))
    print(relatorio(fica, sai))
    if not argv:
        print("\nNada foi apagado. Para apagar a coluna 'sai': --apagar")
        return 0
    base = os.environ["SUPABASE_URL"].strip().rstrip("/")
    apaga(sorted(sai), base, os.environ["SUPABASE_SERVICE_ROLE_KEY"].strip())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
