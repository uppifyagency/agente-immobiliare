"""Pignoramenti dal Tavolare: regole del foglio (priorità, importo, date) e foglio scritto sul modello precedente."""
import json
from datetime import date, datetime

import openpyxl
import pytest
from openpyxl.styles import PatternFill

from motore.portali import giornale
from tests.conftest import usa_agenzia
from motore.portali.foglio_pignoramenti import modello_predefinito, modello_vuoto, scrivi


def test_la_priorita_viene_dallo_stato():
    assert giornale.priorita("decretata") == giornale.priorita("notificata") == "🔴 ALTA"
    assert giornale.priorita("IN ISTRUTTORIA") == "🟡 MEDIA"
    assert giornale.priorita("ritirata") == "⚫ BASSA"
    assert giornale.priorita("eseguita") == "🔵 ASTA"


def test_si_rileggono_solo_le_pratiche_ancora_aperte():
    assert giornale.da_rileggere("IN ISTRUTTORIA") and giornale.da_rileggere("decretata")
    assert not giornale.da_rileggere("ritirata") and not giornale.da_rileggere("eseguita")


def test_l_importo_e_il_precetto_e_senza_precetto_il_capitale():
    assert giornale.importo({"importo_precetto_totale": 1250.25, "importo_capitale": 1000.50}) == (1250.25, "precetto")
    assert giornale.importo({"importo_precetto_totale": None, "importo_capitale": 1000.50}) == (
        1000.50, "capitale del titolo")
    assert giornale.importo({})[0] is None


def test_una_nascita_d_estate_prima_del_1970_resta_nel_suo_giorno():
    # 21/05/1957 a mezzanotte in Italia (ora legale): come la manda l'API
    ms = int((datetime(1957, 5, 20, 22, 0) - datetime(1970, 1, 1)).total_seconds() * 1000)
    assert giornale.da_millisecondi(ms).date() == date(1957, 5, 21)
    assert giornale.eta(giornale.da_millisecondi(ms), date(2026, 12, 10)) == 69
    assert giornale.eta(giornale.da_millisecondi(ms), date(2026, 5, 20)) == 68


def test_restano_da_leggere_i_titoli_con_le_pagine_e_senza_lettura(tmp_path):
    for gn in ("18-2026", "103-2026", "112-2026"):
        (tmp_path / f"{gn}-Titolo-p1.png").write_bytes(b"")
    (tmp_path / "titoli-letti.json").write_text(json.dumps({"103/2026": {}}), encoding="utf-8")
    assert giornale.titoli_da_leggere(tmp_path) == ["18-2026", "112-2026"]


def test_con_un_tetto_si_aprono_prima_le_nuove_poi_le_aperte(tmp_path):
    elenco = [{"id": str(n), "numeroGN": n, "annoGN": 2026} for n in (1, 2, 3, 4, 5)]
    for n, stato in ((1, "decretata"), (2, "eseguita"), (3, "IN ISTRUTTORIA")):
        (tmp_path / f"dettaglio-{n}-2026.json").write_text(json.dumps({"statoDomanda": stato}), encoding="utf-8")
    oggi, restano = giornale.da_aprire(elenco, tmp_path, 3)
    assert [v["numeroGN"] for v in oggi] == [4, 5, 1] and restano == 1  # la 2 è chiusa: non si riapre
    tutte, nessuna = giornale.da_aprire(elenco, tmp_path, None)
    assert [v["numeroGN"] for v in tutte] == [4, 5, 1, 3] and nessuna == 0


def test_per_le_intavolazioni_si_legge_la_domanda(tmp_path):
    for nome in ("18-2026-Titolo-p1.png", "11899-2026-Domanda-p1.png", "11941-2026-Domanda-p1.png"):
        (tmp_path / nome).write_bytes(b"")
    (tmp_path / "titoli-letti.json").write_text(json.dumps({"11941/2026": {}}), encoding="utf-8")
    assert giornale.titoli_da_leggere(tmp_path, "Domanda") == ["11899-2026"]
    assert giornale.titoli_da_leggere(tmp_path) == ["18-2026"]
    assert giornale.ricerca("Trieste", "01/11/2021", "01/12/2021", "proprieta", 0, 50).count("idTipologiaRichiesta=1&") == 1


def modello(percorso):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws["A1"], ws["A2"] = "PIGNORAMENTI", "legenda"
    intestazioni = ["N°", "GN", "Data", "Stato", "Priorità", "Tipo", "Debitore", "C.F. Debitore", "Creditore", "Zona",
                    "N.Partite", "Importo Pig. (€)", "Note Importo", "Telefono", "Piano", "Mq", "Rendita €",
                    "Strategia di Contatto", "Note"]
    for i, t in enumerate(intestazioni, 1):
        ws.cell(3, i, t)
    vecchia = [1, "18/2026", "07/01/2026", "IN ISTRUTTORIA", "🟡 MEDIA", "Persona", "ESEMPIO Ada", "CF", "COND.",
               "TRIESTE", 3, 336.95, None, "040 123", None, None, None, "Scrivi ora", None]
    for i, v in enumerate(vecchia, 1):
        ws.cell(4, i, v)
    ws.cell(4, 4).fill = PatternFill("solid", fgColor="DDDDDD")
    ws.cell(5, 1, "TOTALE")
    wb.create_sheet("Guida Strategia Contatto")
    wb.save(percorso)


def dettaglio(numero, stato):
    return {"numeroGN": numero, "annoGN": 2026, "statoDomanda": stato, "presentato": 1767773460000,
            "controparti": [{"cognome": "Esempio", "nome": "Ada", "codiceFiscale": "CF-FITTIZIO",
                             "dataNascita": -398134800000}],
            "ricorrenti": [{"denominazione": "Condominio di esempio"}],
            "partite": [{"denominazioneComuneCatastale": "TRIESTE"}] * 3,
            "decreti": [{"dataAccoglimento": 1768950000000}],
            "documentiDomanda": [{"descrizioneTipoDocumento": "Titolo", "numeroDocumento": "x"}]}


def test_il_foglio_tiene_il_lavoro_delle_persone_e_segnala_cosa_e_cambiato(tmp_path):
    modello(tmp_path / "modello.xlsx")
    (tmp_path / "dettaglio-18-2026.json").write_text(json.dumps(dettaglio(18, "decretata")), encoding="utf-8")
    (tmp_path / "dettaglio-20-2026.json").write_text(json.dumps(dettaglio(20, "ritirata") | {
        "documentiDomanda": []}), encoding="utf-8")
    (tmp_path / "titoli-letti.json").write_text(json.dumps({"18/2026": {
        "importo_capitale": 1336.95, "importo_precetto_totale": 2682.66, "note": "precetto rinnovato",
        "immobili": [{"via": "Via di Esempio", "civico": "7", "piano": "quinto"}]}}), encoding="utf-8")

    esito = scrivi(tmp_path / "modello.xlsx", tmp_path, tmp_path / "nuovo.xlsx", date(2026, 12, 10))

    assert esito["pratiche"] == 2 and esito["stati_cambiati"] == 1 and esito["nuove_rispetto_al_modello"] == ["20/2026"]
    ws = openpyxl.load_workbook(tmp_path / "nuovo.xlsx").worksheets[0]
    r = {ws.cell(3, c).value: ws.cell(4, c).value for c in range(1, 29)}
    assert r["Priorità"] == "🔴 ALTA" and r["Importo Pig. (€)"] == 2682.66
    assert r["Note Importo"] == "precetto · nel foglio precedente 336,95 €"
    assert r["Telefono"] == "040 123" and r["Piano"] == "quinto" and r["Indirizzo immobile"] == "Via di Esempio 7"
    assert r["Strategia di Contatto"].startswith("⚠ stato cambiato da «IN ISTRUTTORIA»") and "Scrivi ora" in r[
        "Strategia di Contatto"]
    assert r["Età debitore"] == 69 and r["Data decreto"] == "21/01/2026" and r["Capitale titolo (€)"] == 1336.95
    assert ws.cell(5, 13).value == "Titolo assente" and ws.cell(5, 5).value == "⚫ BASSA"
    assert ws.cell(6, 12).value == "=SUM(L4:L5)"
    assert r["Tipo creditore"] == "Condominio" and r["N. debitori"] == 1 and r["Altri debitori"] is None


def test_la_riga_del_totale_unita_nel_modello_non_cancella_una_pratica(tmp_path):
    # il foglio del 10/12 aveva il TOTALE unito su A:K: la pratica scritta su quella riga perdeva GN e stato
    modello(tmp_path / "modello.xlsx")
    wb = openpyxl.load_workbook(tmp_path / "modello.xlsx")
    wb.worksheets[0].merge_cells("A5:K5")
    wb.save(tmp_path / "modello.xlsx")
    for n in (18, 20, 30):
        (tmp_path / f"dettaglio-{n}-2026.json").write_text(json.dumps(dettaglio(n, "decretata")), encoding="utf-8")

    scrivi(tmp_path / "modello.xlsx", tmp_path, tmp_path / "nuovo.xlsx", date(2026, 12, 10))

    ws = openpyxl.load_workbook(tmp_path / "nuovo.xlsx").worksheets[0]
    assert [ws.cell(r, 2).value for r in (4, 5, 6)] == ["18/2026", "20/2026", "30/2026"]
    assert ws.cell(7, 1).value.startswith("TOTALE") and [str(m) for m in ws.merged_cells.ranges] == ["A7:K7"]


def test_piu_debitori_una_riga_per_pratica_e_una_per_persona_che_conserva_il_telefono(tmp_path):
    modello(tmp_path / "modello.xlsx")
    d = dettaglio(18, "decretata") | {
        "controparti": [{"denominazione": "ESEMPIO SRL", "codiceFiscale": "PIVA"},
                        {"cognome": "Esempio", "nome": "Ada", "codiceFiscale": "CF-ADA", "dataNascita": -398134800000},
                        {"cognome": "Prova", "nome": "Bruno", "codiceFiscale": "CF-BRUNO"}],
        "ricorrenti": [{"denominazione": "BANCA DI ESEMPIO SPA"}, {"cognome": "Rossi", "nome": "Ugo"}]}
    (tmp_path / "dettaglio-18-2026.json").write_text(json.dumps(d), encoding="utf-8")
    (tmp_path / "dettaglio-30-2026.json").write_text(json.dumps(dettaglio(30, "decretata") | {
        "controparti": [{"cognome": "Prova", "nome": "Bruno", "codiceFiscale": "CF-BRUNO"}]}), encoding="utf-8")

    esito = scrivi(tmp_path / "modello.xlsx", tmp_path, tmp_path / "primo.xlsx", date(2026, 12, 10))

    assert esito["pratiche"] == 2 and esito["persone"] == 4
    wb = openpyxl.load_workbook(tmp_path / "primo.xlsx")
    ws = wb.worksheets[0]
    r = {ws.cell(3, c).value: ws.cell(4, c).value for c in range(1, 29)}
    assert r["Debitore"] == "ESEMPIO Ada" and r["C.F. Debitore"] == "CF-ADA" and r["Tipo"] == "Persona"
    assert r["Altri debitori"] == "PROVA Bruno; ESEMPIO SRL" and r["N. debitori"] == 3
    assert r["Creditore"] == "BANCA DI ESEMPIO SPA" and r["Altri creditori"] == "ROSSI Ugo"
    assert r["Tipo creditore"] == "Banca o società"
    persone = list(wb["Persone"].iter_rows(min_row=2, values_only=True))
    assert [(p[0], p[3]) for p in persone] == [("18/2026", "ESEMPIO Ada"), ("18/2026", "PROVA Bruno"),
                                               ("18/2026", "ESEMPIO SRL"), ("30/2026", "PROVA Bruno")]
    assert persone[0][5] == 69 and persone[0][7] == "040 123"  # il telefono della pratica va al debitore principale
    assert persone[1][6] == "30/2026" and persone[3][6] == "18/2026"

    wb["Persone"].cell(3, 8, "333 000")  # chi chiama scrive telefono ed esito di Bruno
    wb["Persone"].cell(3, 10, "richiamare lunedì")
    wb.save(tmp_path / "primo.xlsx")
    scrivi(tmp_path / "primo.xlsx", tmp_path, tmp_path / "secondo.xlsx", date(2026, 12, 17))
    dopo = list(openpyxl.load_workbook(tmp_path / "secondo.xlsx")["Persone"].iter_rows(min_row=2, values_only=True))
    assert dopo[1][7] == "333 000" and dopo[1][9] == "richiamare lunedì" and dopo[0][7] == "040 123"
    assert dopo[3][7] is None  # stessa persona, altra pratica: il dato resta sulla sua riga


def test_il_tipo_di_creditore():
    from motore.portali.foglio_pignoramenti import tipo_creditore
    assert tipo_creditore({"denominazione": "CONDOMINIO VIA ROMA 3"}) == "Condominio"
    assert tipo_creditore({"denominazione": "AGENZIA DELLE ENTRATE - RISCOSSIONE"}) == "Ente"
    assert tipo_creditore({"denominazione": "AMCO - ASSET MANAGEMENT COMPANY S.P.A."}) == "Banca o società"
    assert tipo_creditore({"cognome": "Rossi", "nome": "Ugo"}) == "Privato"


def test_ogni_ufficio_cerca_con_il_suo_id_e_ha_la_sua_cartella(tmp_path, monkeypatch):
    usa_agenzia(monkeypatch, tmp_path)
    assert "idUfficio=42386c57-d35f-43ea-a382-5c5ff6e04743&" in giornale.ricerca(
        "Gorizia", "01/01/2026", "10/12/2026", "pignoramenti", 0, 1)
    assert giornale.cartella_corsia("pignoramenti", "Trieste") == tmp_path / "tavolare" / "pignoramenti-Trieste"
    assert giornale.cartella_corsia("pignoramenti", "Gradisca d'Isonzo") == tmp_path / "tavolare" / "pignoramenti-Gradisca"


def test_l_ufficio_viene_dalla_configurazione_e_deve_esistere(monkeypatch, tmp_path):
    assert giornale.ufficio_configurato() is None  # agenzia.toml non c'è ancora
    usa_agenzia(monkeypatch, tmp_path)
    assert giornale.ufficio_configurato() is None  # c'è, senza Tavolare
    usa_agenzia(monkeypatch, tmp_path, tavolare={"ufficio": "gorizia", "persona_spid": "la titolare"})
    assert giornale.ufficio_configurato() == "Gorizia"
    with pytest.raises(ValueError, match="Atlantide"):
        usa_agenzia(monkeypatch, tmp_path, tavolare={"ufficio": "Atlantide", "persona_spid": "la titolare"})


def test_senza_ufficio_la_riga_di_comando_lo_chiede(monkeypatch, capsys):
    with pytest.raises(SystemExit):
        giornale.main(["raccogli"])
    assert "--ufficio" in capsys.readouterr().err


def test_la_prima_volta_il_foglio_parte_dal_modello_vuoto(tmp_path):
    (tmp_path / "dettaglio-20-2026.json").write_text(json.dumps(dettaglio(20, "decretata")), encoding="utf-8")
    (tmp_path / "titoli-letti.json").write_text(json.dumps({"20/2026": {"importo_precetto_totale": 1250.25}}),
                                                encoding="utf-8")
    uscita = tmp_path / "Pignoramenti_Gorizia_2026_2026-12-10.xlsx"
    modello = modello_predefinito(tmp_path, uscita)
    assert modello.name == "modello-vuoto.xlsx"
    esito = scrivi(modello, tmp_path, uscita, date(2026, 12, 10), "Gorizia")
    assert esito["pratiche"] == 1 and esito["importi"] == 1 and esito["nuove_rispetto_al_modello"] == ["20/2026"]
    wb = openpyxl.load_workbook(uscita)
    ws = wb.worksheets[0]
    assert ws.cell(1, 1).value.startswith("PIGNORAMENTI IMMOBILIARI GORIZIA 2026")
    assert [ws.cell(3, i).value for i in (2, 4, 12, 18)] == ["GN", "Stato", "Importo Pig. (€)", "Strategia di Contatto"]
    assert ws.cell(4, 2).value == "20/2026" and ws.cell(4, 5).value == "🔴 ALTA" and ws.cell(4, 12).value == 1250.25
    assert ws.cell(4, 4).fill.fgColor.rgb.endswith("F4CCCC") and "€" in ws.cell(4, 12).number_format
    assert "Guida Strategia Contatto" in wb.sheetnames and "Persone" in wb.sheetnames
    # la volta dopo il modello è l'ultimo foglio scritto, non quello che si sta per scrivere
    assert modello_predefinito(tmp_path, tmp_path / "Pignoramenti_Gorizia_2026_2026-12-17.xlsx") == uscita
    assert modello_vuoto(tmp_path / "altro.xlsx").exists()
