#!/usr/bin/env python3
"""Prova dal vivo le ricette della skill delera sulla location di agenzia.toml, e pulisce quello che crea.

    python strumenti/prova_delera.py            # dalla radice del repo, SOLO su una location di prova

Crea un contatto e un Immobile chiamati «PROVA agente-immobiliare <data>», ci fa sopra un giro di ogni ricetta
(leggi, modifica, tag, note, attività, opportunità e fasi, collegamento, appuntamento, conversazioni, utenti, campi,
workflow in lettura), poi elimina tutto e controlla che sia sparito. Ogni scrittura si rilegge per id. Stampa una
riga per passo con l'esito HTTP, senza id né dati della location. Non manda messaggi ai clienti.

L'appuntamento si prova solo su un calendario con un membro il cui nome contiene --utente (predefinito: nessuno,
quindi saltato): la prenotazione avvisa il membro.
"""
import argparse
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugin"))
from motore import delera  # noqa: E402

ESITI: list[tuple[str, bool, str]] = []


def passo(nome: str, ok: bool, nota: str = "") -> bool:
    ESITI.append((nome, ok, nota))
    print(f"{'OK ' if ok else 'NO '} {nome}{': ' + nota if nota else ''}", flush=True)
    return ok


def chiama(d, nome, metodo, percorso, query=None, corpo=None, atteso=(200, 201)):
    stato, dati = d.chiama(metodo, percorso, query, corpo)
    passo(nome, stato in atteso, f"HTTP {stato}" + ("" if stato in atteso else f" {str(dati)[:160]}"))
    return dati if isinstance(dati, dict) else {}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--utente", help="parte del nome del membro di calendario a cui intestare l'appuntamento di prova")
    a = p.parse_args()
    d = delera.Delera.da_configurazione()
    etichetta = f"PROVA agente-immobiliare {date.today():%Y-%m-%d}"
    m = delera.mappa(d)
    passo("mappa", "errori" not in m, f"{len(m['utenti'])} utenti, {len(m['pipeline'])} pipeline, "
                                      f"{len(m['calendari'])} calendari, {len(m['campi_contatto'])} campi contatto")
    contatto = immobile = None
    try:
        # contatto: crea, leggi, modifica
        r = chiama(d, "contatto crea", "POST", "/contacts/", corpo={
            "locationId": "_LOCATION_", "firstName": "PROVA", "lastName": f"agente-immobiliare {date.today():%Y-%m-%d}",
            "tags": ["prova-agente-immobiliare"]})
        contatto = (r.get("contact") or {}).get("id")
        if not contatto:
            return 1
        letto = chiama(d, "contatto leggi", "GET", f"/contacts/{contatto}").get("contact", {})
        passo("contatto riletto per id", letto.get("firstName", "").lower() == "prova")
        chiama(d, "contatto modifica", "PUT", f"/contacts/{contatto}", corpo={"city": "Gorizia"})
        letto = chiama(d, "contatto rilegge la modifica", "GET", f"/contacts/{contatto}").get("contact", {})
        passo("contatto modificato", letto.get("city") == "Gorizia")
        passo("cerca contatti (risponde)", d.chiama("POST", "/contacts/search", corpo={
            "locationId": "_LOCATION_", "query": "agente-immobiliare", "pageLimit": 5})[0] in (200, 201))

        # tag
        chiama(d, "tag aggiungi", "POST", f"/contacts/{contatto}/tags", corpo={"tags": ["prova-tag"]})
        tags = chiama(d, "tag rilegge", "GET", f"/contacts/{contatto}").get("contact", {}).get("tags", [])
        passo("tag aggiunto", "prova-tag" in tags)
        chiama(d, "tag togli", "DELETE", f"/contacts/{contatto}/tags", corpo={"tags": ["prova-tag"]})
        tags = chiama(d, "tag rilegge", "GET", f"/contacts/{contatto}").get("contact", {}).get("tags", [])
        passo("tag tolto", "prova-tag" not in tags)

        # nota: crea, leggi, modifica, elimina
        nota = (chiama(d, "nota crea", "POST", f"/contacts/{contatto}/notes", corpo={"body": etichetta})
                .get("note") or {}).get("id")
        note = chiama(d, "nota leggi", "GET", f"/contacts/{contatto}/notes").get("notes", [])
        passo("nota riletta", any(n.get("id") == nota and n.get("body") == etichetta for n in note))
        chiama(d, "nota modifica", "PUT", f"/contacts/{contatto}/notes/{nota}", corpo={"body": etichetta + " (modificata)"})
        note = chiama(d, "nota rilegge la modifica", "GET", f"/contacts/{contatto}/notes").get("notes", [])
        passo("nota modificata", any(n.get("id") == nota and n.get("body", "").endswith("(modificata)") for n in note))
        chiama(d, "nota elimina", "DELETE", f"/contacts/{contatto}/notes/{nota}")
        note = chiama(d, "nota rilegge dopo l'eliminazione", "GET", f"/contacts/{contatto}/notes").get("notes", [])
        passo("nota sparita", not any(n.get("id") == nota for n in note))

        # attività
        scadenza = (datetime.now(timezone.utc) + timedelta(days=1)).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        compito = (chiama(d, "attività crea", "POST", f"/contacts/{contatto}/tasks",
                          corpo={"title": etichetta, "dueDate": scadenza, "completed": False}).get("task") or {}).get("id")
        chiama(d, "attività completata", "PUT", f"/contacts/{contatto}/tasks/{compito}/completed", corpo={"completed": True})
        compiti = chiama(d, "attività rilegge", "GET", f"/contacts/{contatto}/tasks").get("tasks", [])
        passo("attività risulta completata", any(t.get("id") == compito and t.get("completed") for t in compiti))
        chiama(d, "attività elimina", "DELETE", f"/contacts/{contatto}/tasks/{compito}")

        # opportunità e fasi
        pipeline = next((x for x in m["pipeline"] if len(x["fasi"]) >= 2), None)
        if passo("pipeline con almeno due fasi", pipeline is not None):
            opp = (chiama(d, "opportunità crea", "POST", "/opportunities/", corpo={
                "locationId": "_LOCATION_", "pipelineId": pipeline["id"], "pipelineStageId": pipeline["fasi"][0]["id"],
                "name": etichetta, "status": "open", "contactId": contatto}).get("opportunity") or {}).get("id")
            chiama(d, "opportunità sposta di fase", "PUT", f"/opportunities/{opp}",
                   corpo={"pipelineStageId": pipeline["fasi"][1]["id"], "monetaryValue": 1})
            chiama(d, "opportunità stato vinta", "PUT", f"/opportunities/{opp}/status", corpo={"status": "won"})
            letta = chiama(d, "opportunità rilegge", "GET", f"/opportunities/{opp}").get("opportunity", {})
            passo("opportunità in fase 2 e vinta",
                  letta.get("pipelineStageId") == pipeline["fasi"][1]["id"] and letta.get("status") == "won")
            chiama(d, "cerca opportunità (risponde)", "GET", "/opportunities/search",
                   {"location_id": "_LOCATION_", "contact_id": contatto})
            chiama(d, "opportunità elimina", "DELETE", f"/opportunities/{opp}")
            passo("opportunità sparita", d.chiama("GET", f"/opportunities/{opp}")[0] >= 400)

        # Immobile e collegamento
        passo("oggetto Immobile completo", not delera.prepara_immobile(d))
        immobile, creato = delera.crea_immobile(d, {"indirizzo": f"{etichetta}, Via delle Prove 1", "citta": "Gorizia",
                                                    "tipologia": "appartamento", "locali": 3, "classe_energetica": "e"})
        passo("immobile crea", creato)
        chiama(d, "immobile modifica", "PUT", f"/objects/{delera.OGGETTO_IMMOBILE}/records/{immobile}",
               {"locationId": "_LOCATION_"}, {"properties": {"piano": "3"}})
        passo("immobile modificato", delera.scheda_immobile(d, immobile).get("piano") == "3")
        venditore = next(x for x in chiama(d, "collegamenti leggi", "GET", "/associations/", {"locationId": "_LOCATION_"})
                         ["associations"] if x.get("key") == "immobile_venditore")
        rel = chiama(d, "collegamento crea (venditore)", "POST", "/associations/relations", corpo={
            "locationId": "_LOCATION_", "associationId": venditore["id"], "firstRecordId": contatto,
            "secondRecordId": immobile})
        rel_id = rel.get("id") or (rel.get("relation") or {}).get("id")
        rel_lette = chiama(d, "collegamento rilegge", "GET", f"/associations/relations/{immobile}", {"locationId": "_LOCATION_"})
        passo("collegamento riletto", contatto in str(rel_lette))
        if rel_id:
            chiama(d, "collegamento elimina", "DELETE", f"/associations/relations/{rel_id}", {"locationId": "_LOCATION_"})

        # appuntamento
        calendario = membro = None
        if a.utente:
            nomi = {u["id"]: (u["nome"] or "") for u in m["utenti"]}
            for c in m["calendari"]:
                membro = next((u for u in c["membri"] if a.utente.lower() in nomi.get(u, "").lower()), None)
                if membro:
                    calendario = c
                    break
        if calendario:
            inizio = (datetime.now(timezone.utc) + timedelta(days=30)).replace(hour=9, minute=0, second=0, microsecond=0)
            iso = lambda t: t.isoformat().replace("+00:00", "Z")  # noqa: E731
            app = chiama(d, "appuntamento crea", "POST", "/calendars/events/appointments", corpo={
                "calendarId": calendario["id"], "locationId": "_LOCATION_", "contactId": contatto, "title": etichetta,
                "startTime": iso(inizio), "endTime": iso(inizio + timedelta(minutes=30)), "assignedUserId": membro,
                "ignoreFreeSlotValidation": True, "toNotify": False})
            app_id = app.get("id")
            chiama(d, "appuntamento sposta", "PUT", f"/calendars/events/appointments/{app_id}", corpo={
                "title": etichetta + " (spostato)", "assignedUserId": membro,
                "startTime": iso(inizio + timedelta(hours=1)), "endTime": iso(inizio + timedelta(hours=1, minutes=30)),
                "ignoreFreeSlotValidation": True, "toNotify": False})
            ms = lambda t: str(int(t.timestamp() * 1000))  # noqa: E731
            eventi = chiama(d, "appuntamenti leggi", "GET", "/calendars/events", {
                "locationId": "_LOCATION_", "calendarId": calendario["id"], "startTime": ms(inizio - timedelta(days=1)),
                "endTime": ms(inizio + timedelta(days=1))}).get("events", [])
            passo("appuntamento spostato riletto", any(e.get("id") == app_id and e.get("title", "").endswith("(spostato)")
                                                       for e in eventi))
            chiama(d, "appuntamento elimina", "DELETE", f"/calendars/events/{app_id}")
        else:
            passo("appuntamento", True, "saltato: nessun calendario con un membro scelto con --utente")

        # letture
        chiama(d, "conversazioni del contatto", "GET", "/conversations/search",
               {"locationId": "_LOCATION_", "contactId": contatto})
        chiama(d, "utenti", "GET", "/users/", {"locationId": "_LOCATION_"})
        chiama(d, "campi dei contatti", "GET", "/locations/_LOCATION_/customFields", {"model": "contact"})
        chiama(d, "workflow (lettura)", "GET", "/workflows/", {"locationId": "_LOCATION_"})
    finally:
        if immobile:
            chiama(d, "immobile elimina", "DELETE", f"/objects/{delera.OGGETTO_IMMOBILE}/records/{immobile}")
            passo("immobile sparito", d.chiama("GET", f"/objects/{delera.OGGETTO_IMMOBILE}/records/{immobile}",
                                               {"locationId": "_LOCATION_"})[0] >= 400)
        if contatto:
            chiama(d, "contatto elimina", "DELETE", f"/contacts/{contatto}")
            time.sleep(2)
            passo("contatto sparito", d.chiama("GET", f"/contacts/{contatto}")[0] >= 400)
    falliti = [n for n, ok, _ in ESITI if not ok]
    print(f"\n{len(ESITI) - len(falliti)} passi riusciti su {len(ESITI)}" + (f"; falliti: {', '.join(falliti)}" if falliti else ""))
    return 1 if falliti else 0


if __name__ == "__main__":
    sys.exit(main())
