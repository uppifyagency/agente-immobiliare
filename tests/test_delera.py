"""Delera dall'API su un CRM finto in locale: cosa parte verso l'API e cosa vede chi lancia i comandi."""
import importlib.util
import json
import pathlib

import pytest

from motore import delera
from tests import delera_finto
from tests.conftest import usa_agenzia
from tests.delera_finto import LOCATION, OGGETTO, PIT, CrmFinto

RADICE = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("strumenti_delera", RADICE / "plugin" / "strumenti" / "delera.py")
cli = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cli)


@pytest.fixture
def crm():
    finto = CrmFinto()
    server, base = delera_finto.avvia(finto)
    finto.base = base
    yield finto
    server.shutdown()


@pytest.fixture
def d(crm):
    return delera.Delera(PIT, LOCATION, crm.base)


@pytest.fixture
def configurato(crm, monkeypatch, tmp_path):
    """agenzia.toml con la location finta, il PIT nella cassaforte finta e l'API su 127.0.0.1."""
    usa_agenzia(monkeypatch, tmp_path, delera={"location_id": LOCATION})
    monkeypatch.setattr(delera.segreti, "leggi", lambda nome: PIT if nome == delera.NOME_SEGRETO else "")
    monkeypatch.setattr(delera, "BASE", crm.base)
    return crm


def comando(capsys, *argomenti) -> tuple[int, object, str]:
    codice = cli.main(list(argomenti))
    uscita = capsys.readouterr()
    try:
        dati = json.loads(uscita.out)
    except json.JSONDecodeError:
        dati = [json.loads(b) for b in uscita.out.replace("}\n{", "}\x00{").split("\x00")] if uscita.out else None
    return codice, dati, uscita.err


def test_ogni_chiamata_porta_token_versione_e_un_agente_che_l_api_accetta(crm, d):
    d.chiama("GET", "/users/", {"locationId": "_LOCATION_"})
    r = crm.richieste[-1]
    assert r["intestazioni"]["Authorization"] == f"Bearer {PIT}"
    assert r["intestazioni"]["Version"] == delera.VERSIONE
    assert r["intestazioni"]["User-Agent"] == delera.USER_AGENT
    assert r["query"] == {"locationId": LOCATION}


def test_location_si_sostituisce_in_percorso_query_e_corpo_e_il_percorso_si_ripulisce(crm, d):
    d.chiama("POST", "C:/Program Files/Git/contacts/", corpo={"locationId": "_LOCATION_", "tags": ["_LOCATION_"]})
    d.chiama("GET", "locations/_LOCATION_")
    assert crm.richieste[0]["percorso"] == "/contacts/"
    assert crm.richieste[0]["corpo"] == {"locationId": LOCATION, "tags": [LOCATION]}
    assert crm.richieste[1]["percorso"] == f"/locations/{LOCATION}"


def test_un_errore_http_torna_come_stato_e_ok_lo_trasforma_in_un_messaggio(d):
    stato, dati = d.chiama("GET", "/contacts/inesistente")
    assert stato == 400 and dati["message"] == "Contact not found"
    with pytest.raises(delera.ErroreDelera, match="HTTP 400 Contact not found"):
        d.ok("GET", "/contacts/inesistente")


def test_un_pit_sbagliato_si_vede_dalla_location(crm):
    with pytest.raises(delera.ErroreDelera, match="HTTP 401"):
        delera.location(delera.Delera("pit-sbagliato", LOCATION, crm.base))


def test_delera_irraggiungibile_dice_di_controllare_la_connessione():
    with pytest.raises(delera.ErroreDelera, match="connessione"):
        delera.Delera(PIT, LOCATION, "http://127.0.0.1:9").chiama("GET", "/users/")


def test_la_mappa_da_gli_id_di_utenti_fasi_calendari_campi_e_oggetti(d):
    m = delera.mappa(d)
    assert [(u["id"], u["ruolo"]) for u in m["utenti"]] == [("u1", "admin"), ("u2", "user")]
    assert m["pipeline"] == [{"id": "p1", "nome": "Vendite", "fasi": [{"id": "s1", "nome": "Nuovo"},
                                                                      {"id": "s2", "nome": "Trattativa"}]}]
    assert m["calendari"] == [{"id": "k1", "nome": "Visita", "membri": ["u2"]}]
    assert m["campi_contatto"][0]["chiave"] == "contact.budget"
    assert m["campi_opportunita"][0]["chiave"] == "opportunity.budget"
    assert m["campi_immobile"] == [] and "errori" not in m


def test_l_oggetto_immobile_si_crea_completo_e_la_seconda_volta_non_si_tocca(crm, d):
    assert delera.stato_immobile(d)["oggetto"] is False
    fatto = delera.prepara_immobile(d)
    assert fatto[0] == "oggetto Immobile" and len(fatto) == 1 + len(delera.CAMPI_IMMOBILE) + len(delera.COLLEGAMENTI)
    campi = [r["corpo"] for r in crm.richieste if r["percorso"] == "/custom-fields/"]
    assert {c["parentId"] for c in campi} == {"cartella1"}  # nella cartella del campo Indirizzo
    assert {c["fieldKey"] for c in campi} == {f"{OGGETTO}.{c['chiave']}" for c in delera.CAMPI_IMMOBILE}
    classe = next(c for c in campi if c["fieldKey"].endswith("classe_energetica"))
    assert {"key": "in_attesa_di_certificazione", "label": "In attesa di certificazione"} in classe["options"]
    collegamenti = [r["corpo"] for r in crm.richieste if r["percorso"] == "/associations/" and r["metodo"] == "POST"]
    assert [(c["firstObjectKey"], c["secondObjectKey"]) for c in collegamenti] == [("contact", OGGETTO)] * 3

    scritture = sum(r["metodo"] == "POST" for r in crm.richieste)
    assert delera.prepara_immobile(d) == []
    assert sum(r["metodo"] == "POST" for r in crm.richieste) == scritture
    assert delera.stato_immobile(d) == {"oggetto": True, "campi_mancanti": [], "collegamenti_mancanti": [],
                                        "cartella": "cartella1"}


def test_prepara_si_ferma_al_primo_errore_e_rilanciata_riparte_da_li(crm, d):
    crm.forzati[("POST", "/associations/")] = (403, {"message": "The token is not authorized for this scope."})
    with pytest.raises(delera.ErroreDelera, match="HTTP 403"):
        delera.prepara_immobile(d)
    assert sum(r["percorso"] == "/associations/" and r["metodo"] == "POST" for r in crm.richieste) == 1
    del crm.forzati[("POST", "/associations/")]
    assert delera.prepara_immobile(d) == [f"collegamento {c['etichetta_contatto']}" for c in delera.COLLEGAMENTI]


def test_la_scheda_immobile_non_si_crea_due_volte_per_lo_stesso_indirizzo(crm, d):
    delera.prepara_immobile(d)
    scheda = {"indirizzo": "Via delle Prove 5", "citta": "Gorizia", "locali": 3}
    primo, creato = delera.crea_immobile(d, scheda)
    assert creato and delera.scheda_immobile(d, primo) == scheda
    assert delera.crea_immobile(d, scheda) == (primo, False)
    assert len(crm.immobili) == 1
    with pytest.raises(delera.ErroreDelera, match="indirizzo"):
        delera.crea_immobile(d, {"citta": "Gorizia"})


# --- riga di comando ---

def test_senza_pit_salvato_il_comando_dice_di_configurare(monkeypatch, tmp_path, capsys):
    usa_agenzia(monkeypatch, tmp_path)
    monkeypatch.setattr(delera.segreti, "leggi", lambda nome: "")
    codice, _, errore = comando(capsys, "mappa")
    assert codice == 2 and "python -m motore.configura" in errore


def test_senza_agenzia_toml_il_comando_dice_di_configurare(capsys):
    codice, _, errore = comando(capsys, "mappa")
    assert codice == 2 and "manca la configurazione dell'agenzia" in errore


def test_api_costruisce_il_corpo_dalle_coppie_e_annida_con_il_punto(configurato, capsys):
    codice, dati, _ = comando(capsys, "api", "post", "/contacts/", "-c", "locationId=_LOCATION_", "-c", "firstName=PROVA",
                              "-c", "tags=[\"prova\"]", "-c", "indirizzo.citta=Gorizia")
    assert codice == 0 and dati["stato"] == 201
    assert configurato.richieste[-1]["corpo"] == {"locationId": LOCATION, "firstName": "PROVA", "tags": ["prova"],
                                                  "indirizzo": {"citta": "Gorizia"}}


def test_api_legge_il_corpo_da_file_e_un_errore_esce_con_1(configurato, capsys, tmp_path):
    corpo = tmp_path / "corpo.json"
    corpo.write_text('{"firstName": "PROVA"}', encoding="utf-8-sig")  # il Blocco note di Windows scrive il BOM
    assert comando(capsys, "api", "POST", "/contacts/", "--corpo", f"@{corpo}")[0] == 0
    codice, dati, _ = comando(capsys, "api", "GET", "/contacts/nessuno", "-q", "locationId=_LOCATION_")
    assert codice == 1 and dati["stato"] == 400
    assert configurato.richieste[-1]["query"] == {"locationId": LOCATION}


def test_il_lotto_si_ferma_alla_prima_riga_sbagliata(configurato, capsys, tmp_path):
    righe = tmp_path / "chiamate.jsonl"
    righe.write_text("\n".join(json.dumps(r) for r in [
        {"metodo": "POST", "percorso": "/contacts/", "corpo": {"firstName": "A"}},
        {"metodo": "GET", "percorso": "/contacts/nessuno"},
        {"metodo": "POST", "percorso": "/contacts/", "corpo": {"firstName": "C"}},
    ]), encoding="utf-8")
    codice, dati, errore = comando(capsys, "lotto", str(righe))
    assert codice == 1 and "riga 2 di 3" in errore
    assert [r["riga"] for r in dati] == [1, 2]
    assert [c["firstName"] for c in configurato.contatti.values()] == ["A"]


def test_immobile_prepara_crea_e_rilegge_da_riga_di_comando(configurato, capsys, tmp_path):
    codice, dati, _ = comando(capsys, "immobile", "prepara")
    assert codice == 0 and dati["stato"]["campi_mancanti"] == [] and "oggetto Immobile" in dati["creati"]
    scheda = tmp_path / "immobile.json"
    scheda.write_text(json.dumps({"indirizzo": "Via delle Prove 5", "tipologia": "appartamento"}), encoding="utf-8")
    codice, dati, _ = comando(capsys, "immobile", "crea", str(scheda))
    assert codice == 0 and dati["creato"] and dati["riletto"]["tipologia"] == "appartamento"
    codice, trovati, _ = comando(capsys, "immobile", "cerca", "prove")
    assert [t["id"] for t in trovati] == [dati["id"]]
