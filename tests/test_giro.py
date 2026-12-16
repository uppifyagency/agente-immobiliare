from datetime import date
import json

import openpyxl
import pytest

from motore.giro import __main__ as giro, nuda_proprieta
from motore.giro import proprieta_settimana as prop
from motore.portali import giornale
from tests.conftest import usa_agenzia
from tests.test_giornale import dettaglio


def test_finestre():
    oggi = date(2028, 2, 29)
    assert prop.finestra("cinque_anni", "Gorizia", {}, oggi) == ("23/02/2023", "28/02/2023")
    stato = {"recenti": {"Gorizia": "01/02/2028"}}
    assert prop.finestra("recenti", "Gorizia", stato, oggi) == ("01/02/2028", "29/02/2028")
    assert prop.anni(date(2024, 2, 29), 5) == date(2029, 2, 28)


def test_fogli(tmp_path, monkeypatch):
    usa_agenzia(monkeypatch, tmp_path / "lavoro")
    uffici = ["Gorizia", "Monfalcone"]
    for u in uffici:
        d = giornale.cartella_corsia("pignoramenti", u)
        d.mkdir()
        prop.scrivi(d / "dettaglio-20-2026.json", dettaglio(20, "decretata"))
        prop.scrivi(d / "titoli-letti.json", {"20/2026": {"importo_precetto_totale": 1200}})
    d = prop.cartella(uffici[0])
    d.mkdir()
    registro = {}
    titoli = {}
    for gn, corsia, tipo in [("1-2026", "recenti", "successione"), ("2-2021", "cinque_anni", "compravendita")]:
        registro[gn] = {"corsia": corsia, "aggiunta": date.today().isoformat()}
        titoli[gn] = {"titolo": tipo}
        prop.scrivi(d / f"dettaglio-{gn}.json", {"ricorrenti": [{"cognome": "Esempio", "codiceFiscale": "12345678901"}]})
    prop.scrivi(d / "registro.json", registro)
    prop.scrivi(d / "titoli.json", titoli)
    for _ in range(2):
        files = giro.fogli(uffici, tmp_path / "out", None)
        wb = openpyxl.load_workbook(files[0])
        assert [r[-1].value for r in list(wb["Pignoramenti FVG"].rows)[3:5]] == uffici
        assert [r[-1].value for r in list(wb["Persone"].rows)[1:]] == uffici
        for f in files[1:3]:
            assert openpyxl.load_workbook(f)["Atti"].max_row == 2
        registro = openpyxl.load_workbook(files[3])
        assert registro["Incroci"].max_row == 2
        assert registro["Persone"].max_row == 4


def test_attesa(monkeypatch):
    attese, messaggi = [], []
    esiti = iter([False, False, True])
    monkeypatch.setattr(giro, "accesso", lambda: next(esiti))
    monkeypatch.setattr(giro.time, "sleep", attese.append)
    monkeypatch.setattr(giro, "invia", lambda ids, testo: messaggi.append(ids))
    giro.attendi(["1"])
    assert attese == [120, 900] and messaggi == [["1"]]


def test_drive(tmp_path, monkeypatch):
    files = [tmp_path / "a.xlsx", tmp_path / "b.xlsx"]
    dati = {"a.xlsx": "aaaaaaaaaaa"}
    monkeypatch.setattr(giro, "claude", lambda *args: json.dumps(dati))
    with pytest.raises(ValueError):
        giro.consegna(files, "cartella")
    dati["b.xlsx"] = "bbbbbbbbbbb"
    assert giro.consegna(files, "cartella").count("https://drive.google.com/") == 2


def test_nuda(tmp_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Persone"
    ws.append(["Piena proprietà", "Data nascita", "Codice fiscale", "Telefono", "Esito AXAS", "Zona",
               "Cognome", "Nome", "N. abitazioni", "Altri telefoni", "Email"])
    ws.append([1, date(1920, 1, 1), None, None, None, "Centro", "Esempio", "Ada", 2])
    wb.save(tmp_path / "m.xlsx")
    nuda_proprieta.main(tmp_path / "m.xlsx", tmp_path / "n.xlsx")
    assert openpyxl.load_workbook(tmp_path / "n.xlsx")["87 anni e oltre"].max_row == 2


def test_ripresa_dopo_interruzione(tmp_path, monkeypatch):
    usa_agenzia(monkeypatch, tmp_path / "lavoro")
    lavoro = tmp_path / "giro"
    lavoro.mkdir()
    oggi = date.today()
    periodi = []

    def ricerca(dal, al, corsia, ufficio):
        periodi.append((dal, al))
        if len(periodi) == 1:
            prop.scrivi(prop.cartella(ufficio) / "dettaglio-1-2026.json", {"presentato": 1000})
            return {"nuove": ["1-2026"], "pratiche_nel_periodo": 1}
        if len(periodi) == 2:
            raise ConnectionError
        return {"nuove": [], "pratiche_nel_periodo": 0, "titoli_da_leggere": [], "stati_cambiati": []}

    monkeypatch.setattr(giornale, "raccogli", ricerca)
    with pytest.raises(ConnectionError):
        prop.raccogli(["Gorizia"], lavoro)
    assert prop.leggi(lavoro / "stato-proprieta.json", {}) == {"recenti": {"Gorizia": prop.gg(oggi)}}
    prop.raccogli(["Gorizia"], lavoro)
    assert periodi[2][0] == prop.gg(oggi) and periodi[3] == periodi[1]
    assert prop.leggi(prop.cartella("Gorizia") / "registro.json", {})["1-2026"]["corsia"] == "recenti"


def test_giro_completo_sintetico(tmp_path, monkeypatch):
    usa_agenzia(monkeypatch, tmp_path / "agenzia")
    config = tmp_path / "giro.json"
    prop.scrivi(config, {"uffici": ["Gorizia"], "drive": "cartella"})
    monkeypatch.setattr(giro.sys, "argv", ["giro", "completo", str(config)])
    monkeypatch.setattr(giro, "accesso", lambda: True)

    def ricerca(dal, al, corsia, ufficio):
        dove = giornale.cartella_corsia(corsia, ufficio)
        dove.mkdir(exist_ok=True)
        return {"nuove": [], "pratiche_nel_periodo": 0, "titoli_da_leggere": [], "stati_cambiati": []}

    def agente(prompt, strumenti, cwd):
        if "Bash" in strumenti:
            return "Nessun nuovo atto\nREVISIONE COMPLETATA"
        return json.dumps({f.name: f"file-esempio-{i}" for i, f in enumerate(cwd.glob("*.xlsx"))})

    monkeypatch.setattr(giornale, "raccogli", ricerca)
    monkeypatch.setattr(giro, "claude", agente)
    giro.main()
    cartella = tmp_path / "agenzia/consegne/tavolare" / date.today().isoformat()
    assert len(list(cartella.glob("*.xlsx"))) == 4
    assert (cartella / "link.txt").read_text(encoding="utf-8").count("https://drive.google.com/") == 4


def test_destinatario_non_autorizzato(tmp_path, monkeypatch):
    usa_agenzia(monkeypatch, tmp_path / "agenzia")
    config = tmp_path / "giro.json"
    prop.scrivi(config, {"uffici": ["Gorizia"], "destinatari": ["42"]})
    monkeypatch.setattr(giro.sys, "argv", ["giro", "completo", str(config)])
    with pytest.raises(SystemExit) as exc:
        giro.main()
    assert exc.value.code == 2


def test_nessuna_notifica_spid_per_guasto_tecnico(monkeypatch):
    def guasto():
        raise ConnectionError

    monkeypatch.setattr(giro, "accesso", guasto)
    monkeypatch.setattr(giro, "invia", lambda *_: pytest.fail("Notifica inattesa"))
    with pytest.raises(ConnectionError):
        giro.attendi(["1"])


def test_blocca_revisione_incompleta_o_vecchia(tmp_path):
    file = tmp_path / "titoli.json"
    report = tmp_path / "revisione-titoli.json"
    prop.scrivi(report, {"campione": {"1": "Titolo"}, "verdetti": {}})
    with pytest.raises(RuntimeError):
        giro.verifica_campione(file, 0)
    prop.scrivi(report, {"campione": {"1": "Titolo"}, "verdetti": {"1": {"verdetto": "confermato"}}})
    giro.verifica_campione(file, 0)
    with pytest.raises(RuntimeError):
        giro.verifica_campione(file, report.stat().st_mtime_ns + 1)
