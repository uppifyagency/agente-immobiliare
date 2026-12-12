"""Un Delera finto su 127.0.0.1: risponde come l'API v2 per quello che i test usano e registra ogni richiesta.

Dati sintetici: nessun id, nome o recapito vero.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, urlsplit

PIT = "token-finto-non-vero"
LOCATION = "locprova123"
OGGETTO = "custom_objects.immobile"


class CrmFinto:
    def __init__(self, con_immobile: bool = False):
        self.richieste: list[dict] = []
        self.oggetto = con_immobile
        self.campi: list[dict] = ([{"id": "f0", "fieldKey": f"{OGGETTO}.indirizzo", "name": "Indirizzo",
                                    "dataType": "TEXT", "parentId": "cartella1"}] if con_immobile else [])
        self.associazioni: list[dict] = [{"id": "a0", "key": "BUSINESSES_OPPORTUNITIES_ASSOCIATION",
                                          "firstObjectKey": "business", "secondObjectKey": "opportunity"}]
        self.immobili: dict[str, dict] = {}
        self.contatti: dict[str, dict] = {}
        self.forzati: dict[tuple[str, str], tuple[int, object]] = {}

    # (metodo, percorso, query, corpo) -> (stato, risposta)
    def rispondi(self, metodo: str, percorso: str, query: dict, corpo) -> tuple[int, object]:
        if (metodo, percorso) in self.forzati:
            return self.forzati[(metodo, percorso)]
        if percorso == f"/locations/{LOCATION}" and metodo == "GET":
            return 200, {"location": {"id": LOCATION, "name": "Agenzia di Prova"}}
        if percorso.startswith("/locations/"):
            if percorso.endswith("/customFields"):
                return 200, {"customFields": [{"id": "c1", "fieldKey": f"{query.get('model')}.budget",
                                               "name": "Budget", "dataType": "MONETORY"}]}
            return 400, {"message": "Location not found"}
        if percorso == "/users/":
            return 200, {"users": [{"id": "u1", "name": "Anna Prova", "email": "", "roles": {"role": "admin"}},
                                   {"id": "u2", "name": "Luca Prova", "roles": {"role": "user"}}]}
        if percorso == "/opportunities/pipelines":
            return 200, {"pipelines": [{"id": "p1", "name": "Vendite", "stages": [{"id": "s1", "name": "Nuovo"},
                                                                                  {"id": "s2", "name": "Trattativa"}]}]}
        if percorso == "/calendars/":
            return 200, {"calendars": [{"id": "k1", "name": "Visita", "teamMembers": [{"userId": "u2"}]}]}
        if percorso == "/objects/" and metodo == "GET":
            return 200, {"objects": [{"key": "contact", "labels": {"singular": "Contact"}}]
                         + ([{"key": OGGETTO, "labels": {"singular": "Immobile"}}] if self.oggetto else [])}
        if percorso == "/objects/" and metodo == "POST":
            self.oggetto = True
            principale = corpo["primaryDisplayPropertyDetails"]
            self.campi.append({"id": "f0", "fieldKey": principale["key"], "name": principale["name"],
                               "dataType": principale["dataType"], "parentId": "cartella1"})
            return 201, {"object": {"key": corpo["key"]}}
        if percorso == f"/custom-fields/object-key/{OGGETTO}":
            if not self.oggetto:
                return 400, {"message": f"Invalid object key: {OGGETTO}", "statusCode": 400}
            return 200, {"fields": self.campi}
        if percorso == "/custom-fields/" and metodo == "POST":
            self.campi.append({"id": f"f{len(self.campi)}", **corpo})
            return 201, {"field": {"id": f"f{len(self.campi)}"}}
        if percorso == "/associations/" and metodo == "GET":
            return 200, {"associations": self.associazioni}
        if percorso == "/associations/" and metodo == "POST":
            self.associazioni.append({"id": f"a{len(self.associazioni)}", **corpo})
            return 201, {"id": f"a{len(self.associazioni)}"}
        if percorso == f"/objects/{OGGETTO}/records/search":
            parola = corpo.get("query", "").lower()
            trovati = [{"id": i, "properties": p} for i, p in self.immobili.items()
                       if parola in json.dumps(p, ensure_ascii=False).lower()]
            return 201, {"records": trovati, "total": len(trovati)}
        if percorso == f"/objects/{OGGETTO}/records" and metodo == "POST":
            if "locationId" in query:
                return 422, {"message": "locationId should not exist"}
            nuovo = f"r{len(self.immobili) + 1}"
            self.immobili[nuovo] = corpo["properties"]
            return 201, {"record": {"id": nuovo}}
        if percorso.startswith(f"/objects/{OGGETTO}/records/") and metodo == "GET":
            id_record = percorso.rsplit("/", 1)[1]
            if id_record not in self.immobili:
                return 404, {"message": "Record not found"}
            return 200, {"record": {"id": id_record, "properties": self.immobili[id_record]}}
        if percorso == "/contacts/" and metodo == "POST":
            nuovo = f"k{len(self.contatti) + 1}"
            self.contatti[nuovo] = corpo
            return 201, {"contact": {"id": nuovo, **corpo}}
        if percorso.startswith("/contacts/") and metodo == "GET":
            id_contatto = percorso.split("/")[2]
            if id_contatto not in self.contatti:
                return 400, {"message": "Contact not found"}
            return 200, {"contact": {"id": id_contatto, **self.contatti[id_contatto]}}
        return 404, {"message": f"finto: {metodo} {percorso} non previsto"}


def avvia(crm: CrmFinto) -> tuple[ThreadingHTTPServer, str]:
    class Gestore(BaseHTTPRequestHandler):
        def _tutto(self):
            parti = urlsplit(self.path)
            lunghezza = int(self.headers.get("Content-Length") or 0)
            grezzo = self.rfile.read(lunghezza) if lunghezza else b""
            corpo = json.loads(grezzo) if grezzo else None
            query = dict(parse_qsl(parti.query))
            crm.richieste.append({"metodo": self.command, "percorso": parti.path, "query": query, "corpo": corpo,
                                  "intestazioni": dict(self.headers)})
            if self.headers.get("Authorization") != f"Bearer {PIT}":
                stato, risposta = 401, {"message": "Invalid JWT"}
            else:
                stato, risposta = crm.rispondi(self.command, parti.path, query, corpo)
            dati = json.dumps(risposta).encode("utf-8")
            self.send_response(stato)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(dati)))
            self.end_headers()
            self.wfile.write(dati)

        do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = _tutto

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Gestore)
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"
