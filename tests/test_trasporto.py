"""HttpTrasporto contro un server locale: nessuna richiesta verso i portali."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from motore.trasporto import USER_AGENT, Bloccato, HttpTrasporto


class Gestore(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def _rispondi(self, status: int, corpo: str, testa: dict | None = None) -> None:
        dati = corpo.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        for k, v in (testa or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(dati)))
        self.end_headers()
        self.wfile.write(dati)

    def do_GET(self):
        if self.path == "/biscotto":
            return self._rispondi(200, "ok", {"Set-Cookie": "sessione=42; Path=/"})
        if self.path.startswith("/vietato"):
            return self._rispondi(403, "no")
        if self.path.startswith("/manca"):
            return self._rispondi(404, "pagina che non c'è")
        if self.path.startswith("/sfida"):
            return self._rispondi(200, "<html><title>Just a moment...</title></html>")
        if self.path.startswith("/rimanda"):
            self.send_response(302)
            self.send_header("Location", "/eco?da=rimando")
            self.end_headers()
            return None
        eco = {"percorso": self.path, "ua": self.headers["User-Agent"], "lingua": self.headers["Accept-Language"],
               "cookie": self.headers["Cookie"], "extra": self.headers["X-Prova"]}
        return self._rispondi(200, json.dumps(eco, ensure_ascii=False))

    def do_POST(self):
        corpo = self.rfile.read(int(self.headers["Content-Length"])).decode()
        self._rispondi(200, json.dumps({"tipo": self.headers["Content-Type"], "corpo": corpo}))


@pytest.fixture
def origine():
    server = HTTPServer(("127.0.0.1", 0), Gestore)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


def test_get_con_parametri_e_intestazioni(origine):
    with HttpTrasporto(origine, pausa_secondi=0) as t:
        r = t.get("/eco?a=1", params={"prezzo": 300000, "vuoto": None, "tipo": ["x", "y"], "testo": "via è"},
                  intestazioni={"X-Prova": "si"})
    d = r.json()
    assert r.status == 200
    assert d["percorso"] == "/eco?a=1&prezzo=300000&tipo=x&tipo=y&testo=via+%C3%A8"
    assert d["ua"] == USER_AGENT and "Mozilla" not in USER_AGENT
    assert d["lingua"] == "it-IT,it;q=0.9"
    assert d["extra"] == "si"


def test_percorso_non_ascii_codificato(origine):
    with HttpTrasporto(origine, pausa_secondi=0) as t:
        assert t.get("/eco/città").json()["percorso"] == "/eco/citt%C3%A0"


def test_cookie_tenuti_tra_richieste(origine):
    with HttpTrasporto(origine, pausa_secondi=0) as t:
        t.get("/biscotto")
        assert t.get("/eco").json()["cookie"] == "sessione=42"


def test_redirect_seguito_e_url_finale(origine):
    with HttpTrasporto(origine, pausa_secondi=0) as t:
        r = t.get("/rimanda")
    assert r.url == origine + "/eco?da=rimando"
    assert r.json()["percorso"] == "/eco?da=rimando"


def test_403_e_pagina_di_sfida_sono_bloccati(origine):
    with HttpTrasporto(origine, pausa_secondi=0) as t:
        with pytest.raises(Bloccato, match="403"):
            t.get("/vietato")
        with pytest.raises(Bloccato, match="200"):
            t.get("/sfida")


def test_404_torna_al_client_senza_eccezione(origine):
    with HttpTrasporto(origine, pausa_secondi=0) as t:
        r = t.get("/manca")
    assert (r.status, r.testo) == (404, "pagina che non c'è")


def test_post_json(origine):
    with HttpTrasporto(origine, pausa_secondi=0) as t:
        d = t.post("/api", {"forceRefresh": False}).json()
    assert d == {"tipo": "application/json", "corpo": '{"forceRefresh": false}'}


def test_altra_origine_rifiutata(origine):
    with HttpTrasporto(origine, pausa_secondi=0) as t:
        with pytest.raises(ValueError, match="non è sull'origine"):
            t.get("https://esempio.invalid/x")
