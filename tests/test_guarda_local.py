"""O servidor recusa pedido de página aberta no navegador (CSRF e DNS rebinding)."""
from fastapi.testclient import TestClient

from clio import api


def test_pagina_de_fora_nao_alcanca_a_api(tmp_path):
    app = api.criar_app(tmp_path / "clio.db")
    cliente = TestClient(app, base_url="http://127.0.0.1:8795")
    for fora in ({"Host": "site.example:8795"}, {"Origin": "https://site.example"}, {"Origin": "null"},
                 {"Origin": "http://127.0.0.1:1"}, {"Sec-Fetch-Site": "cross-site"}, {"Sec-Fetch-Site": "same-site"}):
        for metodo in ("GET", "POST"):
            assert cliente.request(metodo, "/api/saude", headers=fora).status_code == 403, (metodo, fora)
    for daqui in ({}, {"Host": "localhost:8795"},
                  {"Origin": "http://127.0.0.1:8795", "Sec-Fetch-Site": "same-origin"}):
        assert cliente.get("/api/saude", headers=daqui).status_code == 200, daqui
