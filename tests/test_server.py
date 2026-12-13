"""Gli strumenti elenco_portali, elenco_filtri e cerca del server MCP, chiamati come li chiama Claude."""
import importlib.util
import json
import os
import pathlib
import subprocess
import sys
from dataclasses import asdict, replace

import pytest

from motore import trasporto
from motore import trova as motore_trova
from motore.clienti import PORTALI
from motore.portali.modello import Annuncio, Pagina
from motore.trasporto import Bloccato
from tests.conftest import usa_agenzia

RADICE = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("server", RADICE / "plugin" / "server" / "server.py")
server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(server)
# I portali consegnati con questa versione; altri possono comparire nel registro mentre li si scrive.
CONSEGNATI = ("astalegale", "astegiudiziarie", "bakeca", "casadaprivato", "casait", "cercacasa", "gateaway",
              "idealista", "immobiliare", "properstar", "subito", "tuttocasa", "wikicasa")


def chiama(nome: str, argomenti: dict | None = None) -> tuple[bool, object]:
    esito = server.rispondi({"method": "tools/call", "params": {"name": nome, "arguments": argomenti or {}}})
    testo = esito["content"][0]["text"]
    return esito.get("isError", False), (testo if esito.get("isError") else json.loads(testo))


def test_versione_e_strumenti():
    versione = json.loads((pathlib.Path(server.__file__).parents[1] / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
    assert server.rispondi({"method": "initialize", "params": {}})["serverInfo"]["version"] == versione
    strumenti = {s["name"]: s for s in server.rispondi({"method": "tools/list"})["tools"]}
    assert {"elenco_portali", "elenco_filtri", "cerca", "dettagli", "unisci"} <= set(strumenti)
    portale = strumenti["cerca"]["inputSchema"]["properties"]["portale"]
    assert "enum" not in portale and "elenco_portali" in portale["description"]
    testi = json.dumps(strumenti, ensure_ascii=False)
    for vecchio in ("prezzoMassimo", "localiMinimo", "immobiliare.it o idealista.it", "I due portali"):
        assert vecchio not in testi


def test_elenco_portali():
    errore, esito = chiama("elenco_portali")
    assert not errore
    per_nome = {p["portale"]: p for p in esito["portali"]}
    assert set(CONSEGNATI) <= set(per_nome)
    for nome in CONSEGNATI:
        voce = per_nome[nome]
        assert voce["trasporto"] == PORTALI[nome].TRASPORTO in ("chrome", "http"), voce
        assert voce["descrizione"] and voce["filtri"] == len(PORTALI[nome].FILTRI), voce
    assert per_nome["casadaprivato"]["trasporto"] == "http"
    assert per_nome["immobiliare"]["trasporto"] == "chrome"


@pytest.mark.parametrize("nome", CONSEGNATI)
def test_elenco_filtri_compatto_per_ogni_portale(nome):
    errore, esito = chiama("elenco_filtri", {"portale": nome})
    assert not errore, esito
    assert {f["chiave"] for f in esito["filtri"]} == set(PORTALI[nome].FILTRI)
    for voce in esito["filtri"]:
        assert set(voce) <= {"chiave", "etichetta", "tipo", "valori", "unita"}, voce
        assert all(set(v) == {"valore", "etichetta"} for v in voce.get("valori", []))
    assert all(isinstance(a, str) for a in esito["assenti"])
    assert len(json.dumps(esito, ensure_ascii=False).encode()) < 30_000


def test_elenco_filtri_di_immobiliare():
    _, esito = chiama("elenco_filtri", {"portale": "immobiliare"})
    voci = {f["chiave"]: f for f in esito["filtri"]}
    assert voci["prezzo_max"]["tipo"] == "intero"
    assert {"valore": "1", "etichetta": "Intera proprietà"} in voci["tipo_proprieta"]["valori"]
    assert "escludi_aste" in voci and "comune" not in voci
    assert esito["combinazioni"] and esito["note"]


def test_elenco_filtri_portale_sconosciuto():
    errore, testo = chiama("elenco_filtri", {"portale": "nessuno"})
    assert errore and "nessuno" in testo and "immobiliare" in testo


def annuncio(id_: str) -> Annuncio:
    return Annuncio(portale="finto", id=id_, url=f"https://finto.example/{id_}", titolo="Trilocale", prezzo=200000,
                    mq=80, locali="3", bagni=None, piano=None, ascensore=True, indirizzo=None, zona="Centro", lat=None,
                    lon=None, descrizione="lunga", foto=None, agenzia=None, condizione=None, caratteristiche=[],
                    ribasso_pct=None, letto_il="2026-11-16T10:00:00Z")


class Trasporto:
    def __init__(self, origine, altre_origini=()):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass


def portale_finto(monkeypatch, tmp_path, risposta):
    class Client:
        TRASPORTO = "chrome"
        ORIGINE = "https://finto.example"
        FILTRI = frozenset({"prezzo_max", "tipologia"})

        def __init__(self, trasporto):
            pass

        def cerca(self, comune, contratto="vendita", pagina=1, **filtri):
            if isinstance(risposta, Exception):
                raise risposta
            return risposta

    usa_agenzia(monkeypatch, tmp_path)
    monkeypatch.setattr(motore_trova, "PORTALI", {"finto": Client})
    monkeypatch.setattr(trasporto, "TRASPORTI", {"chrome": Trasporto})


def test_cerca_salva_e_riassume(monkeypatch, tmp_path):
    portale_finto(monkeypatch, tmp_path, Pagina(totale=2, pagine=1, annunci=[annuncio("1"), annuncio("2")]))
    errore, esito = chiama("cerca", {"portale": "finto", "comune": "Trieste", "contratto": "vendita",
                                     "filtri": {"prezzo_max": 250000, "tipologia": ["1_4"]}})
    assert not errore, esito
    assert (esito["totale_sul_portale"], esito["annunci_letti"], esito["annunci_nel_file"]) == (2, 2, 2)
    assert "scartati_fuori_comune" not in esito
    assert esito["annunci"][0] == {"portale": "finto", "id": "1", "url": "https://finto.example/1",
                                   "titolo": "Trilocale", "prezzo": 200000, "mq": 80, "locali": "3",
                                   "ascensore": True, "zona": "Centro"}
    salvato = json.loads(pathlib.Path(esito["file"]).read_text(encoding="utf-8"))
    assert salvato["richiesta"]["filtri"] == {"prezzo_max": 250000, "tipologia": ["1_4"]}
    assert len(salvato["annunci"]) == 2
    assert salvato["richiesta"]["provincia"] is None


def test_cerca_porta_la_provincia_nella_richiesta(monkeypatch, tmp_path):
    portale_finto(monkeypatch, tmp_path, Pagina(totale=0, pagine=1, annunci=[]))
    errore, esito = chiama("cerca", {"portale": "finto", "comune": "Muggia", "provincia": "Trieste",
                                     "contratto": "vendita"})
    assert not errore, esito
    assert json.loads(pathlib.Path(esito["file"]).read_text(encoding="utf-8"))["richiesta"]["provincia"] == "Trieste"


def test_cerca_filtro_sconosciuto_lo_nomina(monkeypatch, tmp_path):
    portale_finto(monkeypatch, tmp_path, Pagina(totale=0, pagine=0, annunci=[]))
    errore, testo = chiama("cerca", {"portale": "finto", "comune": "Trieste", "contratto": "vendita",
                                     "filtri": {"prezzoMassimo": 250000}})
    assert errore and "prezzoMassimo" in testo and "prezzo_max" in testo
    assert list(tmp_path.rglob("*.json")) == []


def test_cerca_captcha_dice_di_fermarsi(monkeypatch, tmp_path):
    portale_finto(monkeypatch, tmp_path, Bloccato("403 su https://finto.example/"))
    errore, testo = chiama("cerca", {"portale": "finto", "comune": "Trieste", "contratto": "vendita"})
    assert errore and "CAPTCHA" in testo and "non riprovare" in testo


def test_cerca_dice_quanti_annunci_ha_scartato_perche_fuori_comune(monkeypatch, tmp_path):
    # tuttocasa cerca "Sistiana" come testo e dà anche il resto del comune (prove/giro7/duino-spazio)
    duino = "Duino Aurisina-devin Nabrežina"
    annunci = [replace(annuncio("1"), zona=f"Sistiana, {duino} (TS)", comune=duino),
               replace(annuncio("2"), zona=f"Malchina, {duino} (TS)", comune=duino),
               replace(annuncio("3"), zona=f"{duino} (TS)", comune=duino)]
    portale_finto(monkeypatch, tmp_path, Pagina(totale=3, pagine=1, annunci=annunci))
    errore, esito = chiama("cerca", {"portale": "finto", "comune": "Sistiana", "contratto": "vendita"})
    assert not errore, esito
    assert (esito["totale_sul_portale"], esito["annunci_letti"], esito["scartati_fuori_comune"]) == (3, 1, 2)
    assert [a["id"] for a in esito["annunci"]] == ["1"]
    strumenti = {s["name"]: s for s in server.rispondi({"method": "tools/list"})["tools"]}
    assert "scartati_fuori_comune" in strumenti["cerca"]["description"]


def test_stdio_in_utf8_anche_con_un_sistema_in_cp1252():
    # Sul PC Windows dell'agenzia stdin e stdout di Python sono in cp1252: Claude Code legge UTF-8.
    ambiente = {k: v for k, v in os.environ.items() if k not in ("PYTHONUTF8", "PYTHONIOENCODING")}
    ambiente["PYTHONIOENCODING"] = "cp1252"
    richieste = [{"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                  "params": {"name": "elenco_filtri", "arguments": {"portale": "astegiudiziarie"}}},
                 {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "città"}}]
    ingresso = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in richieste).encode("utf-8")
    esito = subprocess.run([sys.executable, str(RADICE / "plugin" / "server" / "server.py")], input=ingresso,
                           capture_output=True, env=ambiente, timeout=60)
    filtri, sconosciuto = [json.loads(riga) for riga in esito.stdout.decode("utf-8").splitlines()]
    assert "Forlì" in filtri["result"]["content"][0]["text"]
    assert sconosciuto["error"]["message"] == "strumento sconosciuto: città"


def test_unisci_rilegge_dettagli_e_segnala_conflitti(tmp_path, monkeypatch):
    usa_agenzia(monkeypatch, tmp_path)
    cartella = tmp_path / "ricerche"
    cartella.mkdir(exist_ok=True)
    esempio = asdict(annuncio("esempio"))
    testo = "Bilocale con terrazza cucina abitabile camera matrimoniale studio e bagno al primo piano del palazzo"
    dati = dict(esempio, indirizzo="Via Roma 12", prezzo=520, piano="1", descrizione=testo,
                mq=50, dettaglio=None, agenzia=None, comune="Bologna")
    file = ["a.json", "b.json"]

    def salva(nome, annuncio):
        (cartella / nome).write_text(json.dumps({"annunci": [annuncio]}), encoding="utf-8")

    salva(file[0], dati)
    altro = dict(dati, portale="idealista", url="https://example.org/b", mq=None, descrizione=None)
    salva(file[1], altro)
    errore, risultato = chiama("unisci", {"file": file})
    assert not errore and risultato["immobili"] == 2 and len(risultato["da_verificare"]) == 1
    altro["dettaglio"] = dict(descrizione=testo, caratteristiche=[], letto_il="oggi")
    salva(file[1], altro)
    errore, risultato = chiama("unisci", {"file": file})
    assert not errore and risultato["immobili"] == 1 and not risultato["da_verificare"]
    assert set(risultato["gruppi"][0]["link"]) == {dati["url"], altro["url"]}
    salva(file[1], dict(altro, mq=35))
    errore, risultato = chiama("unisci", {"file": file})
    assert not errore and risultato["immobili"] == 2
    assert "superfici diverse" in risultato["da_verificare"][0]["motivo"]
