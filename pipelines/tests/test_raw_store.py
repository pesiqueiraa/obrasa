def test_supabase_url_com_caminho_e_recusada(monkeypatch):
    import pytest

    from pipelines import raw_store

    monkeypatch.setenv("RAW_STORE", "supabase")
    monkeypatch.setenv("SUPABASE_URL", "https://abc.supabase.co/rest/v1/")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "x")
    with pytest.raises(RuntimeError, match="sem caminho"):
        raw_store.from_env()


def test_segredos_com_quebra_de_linha_no_fim(monkeypatch, tmp_path):
    from pipelines import raw_store

    monkeypatch.setenv("RAW_STORE", "supabase")
    monkeypatch.setenv("SUPABASE_URL", "https://abc.supabase.co\n")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "x\n")
    assert isinstance(raw_store.from_env(), raw_store.SupabaseRawStore)


def _store_com(respostas, esperas):
    import httpx

    from pipelines import raw_store

    fila = iter(respostas)
    pedidos = []

    def responde(request):
        pedidos.append(request)
        r = next(fila)
        if isinstance(r, Exception):
            raise r
        return r

    store = raw_store.SupabaseRawStore("https://abc.supabase.co", "k", sleep=esperas.append)
    return store, httpx.Client(transport=httpx.MockTransport(responde)), pedidos


def test_storage_repete_erro_passageiro_do_cloudflare():
    import httpx

    esperas = []
    store, client, pedidos = _store_com(
        [
            httpx.Response(520, text="<html>Cloudflare</html>"),
            httpx.ConnectError("reset"),
            httpx.Response(200, json={"Key": "raw/x"}),
        ],
        esperas,
    )
    store._upload(client, "x.bin", b"corpo", "text/csv")
    assert len(pedidos) == 3
    assert esperas == [2, 4]


def test_storage_envio_que_gravou_e_volta_duplicate_passa():
    import httpx

    store, client, _ = _store_com(
        [
            httpx.Response(503, text="Service Unavailable"),
            httpx.Response(409, text='{"error":"Duplicate","message":"exists"}'),
        ],
        [],
    )
    store._upload(client, "x.bin", b"corpo", "text/csv")


def test_storage_falha_depois_das_tentativas_e_erro_de_cliente_nao_repete():
    import httpx
    import pytest

    store, client, pedidos = _store_com([httpx.Response(503, text="fora")] * 4, [])
    with pytest.raises(RuntimeError, match="503"):
        store._upload(client, "x.bin", b"corpo", "text/csv")
    assert len(pedidos) == 4

    store, client, pedidos = _store_com([httpx.Response(400, text="ruim")], [])
    with pytest.raises(RuntimeError, match="400"):
        store._upload(client, "x.bin", b"corpo", "text/csv")
    assert len(pedidos) == 1
