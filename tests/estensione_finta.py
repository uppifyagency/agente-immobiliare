"""Chrome con l'estensione, finto: dietro un Host vero di host.py, sulla sua pipe e con il suo protocollo.

Il motore (browser.Scheda) si collega come in produzione; al posto dell'estensione risponde EstensioneFinta,
che legge e scrive i messaggi di Chrome sullo stdio dell'host. Importa la fixture `chrome` nel modulo di test.
"""
import itertools
import os
import shutil
import sys
import tempfile
import threading
import uuid
from contextlib import suppress
from multiprocessing.connection import Listener
from pathlib import Path

import pytest

from motore.portali import host


class EstensioneFinta:
    def __init__(self):
        self.tab_aperte: set[int] = set()
        self.visitate: list[str] = []
        self.eseguiti: list[str] = []
        self.pagina = lambda js: ""  # il valore di esegui(js)
        self.script_utente = True
        self.ricaricata = False
        self._tab = itertools.count(1)

    def operazione(self, op: str, args: dict):
        if op == "apri":
            tab = next(self._tab)
            self.tab_aperte.add(tab)
            return tab
        if op in ("vai", "esegui", "chiudi") and args["tab"] not in self.tab_aperte:
            raise RuntimeError(f"la tab {args['tab']} non l'ha aperta il motore")
        if op == "vai":
            self.visitate.append(args["url"])
            return ""
        if op == "esegui":
            if not self.script_utente:
                raise RuntimeError("script utente spenti: accendi Consenti script utente")
            self.eseguiti.append(args["js"])
            return self.pagina(args["js"])
        if op == "chiudi":
            self.tab_aperte.remove(args["tab"])
            return ""
        if op == "ricarica":
            self.ricaricata = True
            return ""
        if op == "stato":
            return {"userScripts": self.script_utente, "chrome": "finto"}
        raise RuntimeError(f"operazione sconosciuta: {op}")

    def servi(self, da_host, verso_host) -> None:
        """Il lato Chrome dello stdio, con il tetto di 64 MiB che Chrome ha in questo verso."""
        while (m := host.leggi(da_host)) is not None:
            try:
                risposta = host.Risposta(risultato=self.operazione(m["op"], m["args"]))
            except Exception as e:  # noqa: BLE001
                risposta = host.Risposta(errore=str(e))
            verso_host.write(host.impacchetta({"id": m["id"], **risposta.messaggio()}, host.MASSIMO_VERSO_HOST))
            verso_host.flush()


@pytest.fixture
def chrome(monkeypatch):
    cartella = Path(tempfile.mkdtemp(prefix="pp"))  # corta: un socket unix sta in 104 caratteri
    (cartella / "segreto").write_text("prova", encoding="utf-8")
    indirizzo = rf"\\.\pipe\prova-{uuid.uuid4().hex}" if sys.platform == "win32" else str(cartella / "s.sock")
    monkeypatch.setattr(host, "cartella", lambda: cartella)
    monkeypatch.setattr(host, "indirizzo", lambda: indirizzo)

    stdin_host_r, stdin_host_w = (os.fdopen(fd, m) for fd, m in zip(os.pipe(), ("rb", "wb")))
    stdout_host_r, stdout_host_w = (os.fdopen(fd, m) for fd, m in zip(os.pipe(), ("rb", "wb")))
    estensione = EstensioneFinta()
    ponte = host.Host(stdout_host_w)
    ascolto = Listener(indirizzo, authkey=b"prova")

    def ascolta_fino_alla_chiusura():
        with suppress(OSError):
            ponte.ascolta(ascolto)

    for compito, argomenti in ((ponte.leggi_da, (stdin_host_r,)), (estensione.servi, (stdout_host_r, stdin_host_w)),
                               (ascolta_fino_alla_chiusura, ())):
        threading.Thread(target=compito, args=argomenti, daemon=True).start()
    yield estensione
    ascolto.close()
    stdin_host_w.close()
    stdout_host_w.close()
    shutil.rmtree(cartella, ignore_errors=True)
