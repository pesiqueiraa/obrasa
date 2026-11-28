"""Cliente HTTP comum: timeout, novas tentativas e identificação do projeto."""

from __future__ import annotations

import os
import time
from datetime import UTC, datetime

import httpx

from pipelines.models import RawResponse

# A política do Wikimedia pede um contato no User-Agent; sem ele o Commons responde 429.
USER_AGENT = "oBrasa/0.1 (dados publicos; +https://github.com/pesiqueiraa/obrasa)"
RETRY_STATUS = {429, 500, 502, 503, 504}
ESPERA_MAXIMA = 120  # segundos; Retry-After maior que isso não vale a espera do job

# A API do IBGE recusa conexões de fora do Brasil, e o GitHub Actions roda nos EUA; a Receita
# Federal derruba a conexão ao arquivo de arrecadação vindo de lá (desde 12/11/2026). Com
# IBGE_PONTE_TOKEN e a URL da ponte da origem definidas, os pedidos a ela passam pela ponte em
# São Paulo (apps/web/src/lib/ponte.ts), que repassa o corpo sem mudar. A resposta bruta
# guarda a URL da fonte, nunca a da ponte. Sem as variáveis (máquina local), vai direto.
ORIGEM_IBGE = "https://servicodados.ibge.gov.br/api/"
ORIGEM_RECEITA = "https://www.gov.br/receitafederal/dados/"
PONTES = {ORIGEM_IBGE: "IBGE_PONTE_URL", ORIGEM_RECEITA: "RECEITA_PONTE_URL"}

Pontes = dict[str, tuple[str, str]]  # origem -> (URL da ponte terminada em /, token)


def pontes() -> Pontes:
    token = os.environ.get("IBGE_PONTE_TOKEN", "").strip()
    saida: Pontes = {}
    for origem, variavel in PONTES.items():
        url = os.environ.get(variavel, "").strip()
        if url and token:
            saida[origem] = (url.rstrip("/") + "/", token)
    return saida


def destino(url: str, pontes: Pontes) -> tuple[str, dict[str, str]]:
    """URL a pedir e cabeçalhos extras: pela ponte só quando a URL é de uma origem com ponte."""
    for origem, (base, token) in pontes.items():
        if url.startswith(origem):
            return base + url[len(origem) :], {"x-ponte-token": token}
    return url, {}


def url_de_origem(pedida: str, pontes: Pontes) -> str:
    for origem, (base, _) in pontes.items():
        if pedida.startswith(base):
            return origem + pedida[len(base) :]
    return pedida


def espera(response: httpx.Response, attempt: int) -> float:
    """Segundos até a próxima tentativa: o Retry-After da fonte (em segundos), se houver."""
    pedido = response.headers.get("retry-after", "").strip()
    if pedido.isdigit():
        return min(max(int(pedido), 2**attempt), ESPERA_MAXIMA)
    return 2**attempt


def get(
    source_id: str,
    url: str,
    *,
    params: dict[str, str] | None = None,
    **kwargs,
) -> RawResponse:
    return request(source_id, "GET", url, params=params, **kwargs)


def post(
    source_id: str, url: str, *, content: bytes, headers: dict[str, str], **kwargs
) -> RawResponse:
    """POST (webservice SOAP do SGS). Mesmas tentativas e garantias do GET."""
    kwargs.setdefault("expect_json", False)
    return request(source_id, "POST", url, content=content, headers=headers, **kwargs)


def request(
    source_id: str,
    method: str,
    url: str,
    *,
    params: dict[str, str] | None = None,
    content: bytes | None = None,
    headers: dict[str, str] | None = None,
    attempts: int = 4,
    timeout: float = 60.0,
    expect_json: bool = True,
    client: httpx.Client | None = None,
    sleep=time.sleep,
) -> RawResponse:
    """Requisição com até `attempts` tentativas e espera crescente. Falha com exceção, nunca em silêncio.

    Com `expect_json`, uma resposta 200 que não é JSON (o SGS às vezes devolve uma
    página HTML "Requisição inválida!" com status 200) também gera nova tentativa.
    Se a última tentativa ainda não for JSON, ela é devolvida assim mesmo: o
    chamador guarda a resposta bruta e o parser falha com ValidationError.
    """
    own_client = client is None
    # Conexão que não abre em 15 s não vai abrir: falha logo em vez de esperar o timeout todo.
    client = client or httpx.Client(
        timeout=httpx.Timeout(timeout, connect=min(15.0, timeout)),
        headers={"User-Agent": USER_AGENT},
    )
    ponte = pontes()
    url, extras = destino(url, ponte)
    if extras:
        headers = {**(headers or {}), **extras}
    last_error: Exception | None = None
    try:
        for attempt in range(1, attempts + 1):
            try:
                response = client.request(
                    method, url, params=params, content=content, headers=headers
                )
                if response.status_code in RETRY_STATUS and attempt < attempts:
                    sleep(espera(response, attempt))
                    continue
                response.raise_for_status()
                is_json = "json" in response.headers.get("content-type", "")
                if expect_json and not is_json and attempt < attempts:
                    sleep(2 ** (attempt + 1))
                    continue
                return RawResponse(
                    source_id=source_id,
                    url=url_de_origem(str(response.url), ponte),
                    body=response.content,
                    content_type=response.headers.get("content-type", "application/json"),
                    fetched_at=datetime.now(UTC),
                )
            except (httpx.TransportError, httpx.HTTPStatusError) as exc:
                last_error = exc
                if attempt < attempts:
                    sleep(2**attempt)
        raise RuntimeError(f"{source_id}: falha ao buscar {url}: {last_error}") from last_error
    finally:
        if own_client:
            client.close()
