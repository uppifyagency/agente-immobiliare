"""Registro unico dei potenziali clienti: una riga per persona da tutte le corsie (sul PC, i dati non escono da lì).

    python -m motore.giro.registro_unico <cartella consegne> <mappatura.xlsx> <uscita.xlsx>

Legge dalla cartella consegne l'ultimo foglio dei pignoramenti (Pignoramenti_FVG_* del giro del lunedì, o il vecchio
Tavolare_FVG_tutti_i_dati_*), Successioni_FVG_* e Compravendite_5_anni_FVG_*. Lo lancia il giro del lunedì dopo i fogli. Chiave: codice fiscale (o P.IVA); senza codice, nome, GN e ufficio. Il punteggio è la corsia più
forte, più 10 per ogni altra corsia, 10 se c'è un telefono, 5 se l'evento è recente; meno 25 per «Non vende» di AXAS.
A video solo conteggi, nessun nome.
"""
import re
import sys
from datetime import date, datetime
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

OGGI = date.today()
CF = re.compile(r"^[A-Z]{6}\d{2}[A-Z]\d{2}[A-Z]\d{3}[A-Z]$|^\d{11}$")
BASE_PIGN = {"ALTA": 50, "MEDIA": 40, "ASTA": 10, "BASSA": 0}


def ultimo(cartella: Path, *schemi: str) -> Path:
    file = sorted((f for s in schemi for f in cartella.glob(s)), key=lambda p: p.stat().st_mtime)
    if not file:
        sys.exit(f"manca {' o '.join(schemi)} in {cartella}")
    return file[-1]


def righe(f: Path, foglio: str, intestazione: int = 1) -> list[dict]:
    ws = openpyxl.load_workbook(f, read_only=True, data_only=True)[foglio]
    tutte = list(ws.iter_rows(values_only=True))
    chiavi = tutte[intestazione - 1]
    return [dict(zip(chiavi, r)) for r in tutte[intestazione:] if any(c is not None for c in r)]


def parti(v) -> list[str]:
    return [x.strip() for x in str(v or "").split(";")] if v not in (None, "") else []


def giorno(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    m = re.match(r"(\d{2})/(\d{2})/(\d{4})", str(v or ""))
    return date(int(m[3]), int(m[2]), int(m[1])) if m else None


def eta(v):
    m = re.search(r"\d+", str(v or ""))
    return int(m[0]) if m else None


DA_LEGGERE = "(debitore da leggere)"


def numero(v) -> str:
    """Il telefono solo se è un numero: nelle fonti a volte c'è un'istruzione di ricerca («Cerca su INI-PEC…»)."""
    m = re.match(r"\s*\+?\d[\d\s./()-]{5,19}", str(v or ""))  # il numero in testa, anche con «(anche WhatsApp)» dopo
    return str(v).strip() if m and sum(c.isdigit() for c in m[0]) >= 6 else ""


def priorita(v) -> str:
    return next((k for k in BASE_PIGN if k in str(v or "").upper()), "")


class Registro:
    def unisci_senza_cf(self) -> int:
        """Una persona che in un atto non ha il codice fiscale: stesso nome, età e immobile di una riga con codice."""
        indice = {}
        for r in self.p.values():
            if r["cf"]:
                for l in r["luogo"]:
                    indice.setdefault((r["nome"].upper(), r["eta"], l), []).append(r)
        uniti = 0
        for k in [k for k, r in self.p.items() if not r["cf"] and r["nome"] != DA_LEGGERE]:
            r = self.p[k]
            pari = {id(x): x for l in r["luogo"] for x in indice.get((r["nome"].upper(), r["eta"], l), [])}
            if r["eta"] is None or len(pari) != 1:
                continue
            d = next(iter(pari.values()))
            for c, v in r["corsie"].items():
                d["corsie"][c] = max(v, d["corsie"].get(c, -1))
            d["motivi"] += r["motivi"]
            for c in ("luogo", "gn", "note"):
                d[c] += [x for x in r[c] if x not in d[c]]
            for c in ("recente", "asta", "attivo"):
                d[c] = d[c] or r[c]
            for c in ("telefono", "altri", "email", "fonte", "axas"):
                d[c] = d[c] or r[c]
            del self.p[k]
            uniti += 1
        return uniti

    def __init__(self):
        self.p: dict[str, dict] = {}
        self.disallineati = 0

    def aggiungi(self, cf, nome, gn_o_zona, corsia, punti, motivo, **campi):
        cf = str(cf or "").strip().upper()
        chiave = cf if CF.match(cf) else f"SENZA-CF|{str(nome or '').strip().upper()}|{gn_o_zona}"
        r = self.p.setdefault(chiave, {"cf": cf if CF.match(cf) else "", "nome": str(nome or "").strip(),
                                       "corsie": {}, "motivi": [], "telefono": "", "altri": "", "email": "",
                                       "fonte": "", "axas": "", "eta": None, "luogo": [], "recente": False, "gn": [],
                                       "asta": False, "attivo": False, "note": []})
        r["corsie"][corsia] = max(punti, r["corsie"].get(corsia, -1))
        r["motivi"].append(motivo)
        for k, v in campi.items():
            if k in ("luogo", "gn"):
                if v and v not in r[k]:
                    r[k].append(v)
            elif k in ("recente", "asta", "attivo"):
                r[k] = r[k] or v
            elif k == "nota_tel":
                if v and not numero(v) and str(v) not in r["note"]:
                    r["note"].append(str(v))
            elif v and not r.get(k):
                r[k] = v


def dove(p: dict) -> str:
    """Zona e indirizzo: l'indirizzo da solo a volte è «(+1 immobili)»."""
    return " ".join(str(x) for x in (p.get("Zona"), p.get("Indirizzo immobile")) if x)


def pratica(p: dict, r: dict):
    """(priorità, punti, recente, motivo) di una pratica di pignoramento."""
    pr = priorita(r.get("Priorità") or p.get("Priorità"))
    imp = p.get("Importo Pig. (€)")
    punti = BASE_PIGN.get(pr, 0) + (5 if isinstance(imp, (int, float)) and imp <= 20000 and pr in ("ALTA", "MEDIA") else 0)
    dec, pres = giorno(p.get("Data decreto")), giorno(p.get("Data") or r.get("Data"))
    recente = bool((dec and (OGGI - dec).days <= 60) or (pres and (OGGI - pres).days <= 30))
    imp_txt = f"{imp:,.0f} €".replace(",", ".") if isinstance(imp, (int, float)) else "importo ignoto"
    motivo = f"Pignoramento {r['GN']} ({p.get('Ufficio') or ''}), {pr or 'senza priorità'}, {imp_txt}, {p.get('Tipo creditore') or 'creditore ?'}"
    return pr, punti, recente, motivo


def pignoramenti(reg: Registro, tutti: Path):
    with open(tutti, "rb") as sorgente:
        wb = openpyxl.load_workbook(sorgente, read_only=True)
        nome = next(n for n in wb.sheetnames if n.startswith("Pignoramenti"))
        wb.close()
    pratiche = {(r["GN"], r.get("Ufficio")): r for r in righe(tutti, nome, 3) if r.get("GN")}
    viste = set()
    for r in righe(tutti, "Persone"):
        viste.add((r["GN"], r.get("Ufficio")))
        p = pratiche.get((r["GN"], r.get("Ufficio")), {})
        pr, punti, recente, motivo = pratica(p, r)
        reg.aggiungi(r.get("C.F."), r.get("Debitore"), f"{r['GN']} {r.get('Ufficio')}", "Pignoramento", punti, motivo,
                     eta=eta(r.get("Età")), telefono=numero(r.get("Telefono")), fonte=r.get("Fonte telefono"),
                     luogo=dove(p), gn=r["GN"],
                     recente=recente, asta=pr == "ASTA", attivo=pr in ("ALTA", "MEDIA"), nota_tel=r.get("Telefono"))
    # pratiche senza debitore nella fonte (né nel foglio Persone): restano visibili, da completare dal Titolo
    for (g, uff), p in pratiche.items():
        if (g, uff) in viste or p.get("C.F. Debitore"):
            continue
        pr, punti, recente, motivo = pratica(p, {"GN": g})
        reg.aggiungi("", DA_LEGGERE, f"{g} {uff}", "Pignoramento", punti, motivo + ", debitore non letto nella fonte",
                     luogo=dove(p), gn=g,
                     recente=recente, asta=pr == "ASTA", attivo=pr in ("ALTA", "MEDIA"),
                     nota_tel=str(p.get("Note") or "")[:200] or None)


def multi(reg: Registro, f: Path, corsia: str, cnome: str, ccf: str, ceta: str, punti: int, quando: str, testo):
    for r in righe(f, "Atti"):
        nomi, cfs, eta_ = parti(r[cnome]), parti(r[ccf]), parti(r[ceta])
        if len(nomi) != len(cfs):
            reg.disallineati += 1
        d = giorno(r.get(quando))
        luogo = f"{r.get('Comune catastale') or ''} PT {r.get('Partite tavolari') or ''}".strip()
        p = 0 if "ritirat" in str(r.get("Stato") or "").lower() else punti
        for i, cf in enumerate(cfs or [""]):
            nome = nomi[i] if i < len(nomi) and len(nomi) == len(cfs) else r[cnome]
            reg.aggiungi(cf, nome, f"{r['GN']} {r.get('Ufficio')}", corsia, p, testo(r) + (" (atto ritirato)" if not p else ""), eta=eta(eta_[i]) if i < len(eta_) else None,
                         luogo=luogo, gn=r["GN"], recente=bool(p and d and 0 <= (OGGI - d).days <= 30))


def mappatura(reg: Registro, f: Path):
    for r in righe(f, "Persone"):
        e, piena, n = eta(r.get("Età")), r.get("Piena proprietà"), r.get("N. abitazioni") or 0
        if e and e >= 87 and piena:
            punti, motivo = 30, f"Mappatura {r.get('Zona')}: {e} anni, piena proprietà (nuda proprietà)"
        elif e and e >= 80 and piena:
            punti, motivo = 20, f"Mappatura {r.get('Zona')}: {e} anni, piena proprietà"
        elif isinstance(n, (int, float)) and n >= 2:
            punti, motivo = 20, f"Mappatura {r.get('Zona')}: {int(n)} abitazioni"
        else:
            punti, motivo = 5, f"Mappatura {r.get('Zona')}: proprietario"
        nome = f"{r.get('Cognome') or ''} {r.get('Nome') or ''}".strip()
        reg.aggiungi(r.get("Codice fiscale"), nome, r.get("Zona"), "Mappatura", punti, motivo, eta=e,
                     telefono=numero(r.get("Telefono")), nota_tel=r.get("Telefono"), altri=r.get("Altri telefoni"), email=r.get("Email"),
                     fonte=r.get("Fonte telefono"), axas=r.get("Esito AXAS"), luogo=r.get("Zona"))


def punteggio(r: dict) -> int:
    if r["asta"]:
        r["corsie"]["Pignoramento"] = min(r["corsie"]["Pignoramento"], 10)
    forti = sorted((v for v in r["corsie"].values() if v > 0), reverse=True) or [0]
    t = forti[0] + 10 * (len(forti) - 1) + (10 if r["telefono"] else 0) + (5 if r["recente"] else 0)
    return t - (25 if "non vende" in str(r["axas"]).lower() else 0)


def prossimo(r: dict) -> str:
    c = r["corsie"]
    if r["nome"] == DA_LEGGERE:
        return "Leggere il debitore dal Titolo"
    if (r["eta"] or 0) >= 105:
        return "Verificare: probabilmente deceduto (età ≥ 105)"
    if re.fullmatch(r"\d{11}", r["cf"]) and "Pignoramento" not in c:
        return "Azienda: fuori dalla lista dei privati"
    if r["asta"] and r["attivo"]:
        return "Verificare: un pignoramento all'asta e uno attivo (stesso immobile?)"
    if r["asta"]:
        return "Nessuno: immobile già all'asta"
    if max(c.values()) == 0:
        return "Nessuno: atti ritirati"
    if c.get("Pignoramento", 99) <= 10 and len(c) == 1:
        return "Nessuno: pignoramento ritirato"
    if "non vende" in str(r["axas"]).lower():
        return "Richiamare fra qualche mese (AXAS: non vende)"
    if r["telefono"]:
        return "Chiamare"
    if set(c) == {"Compravendita 5 anni"}:
        return "Lettera o campagna di zona"
    return "Cercare il telefono: fonti gratuite, poi Real Maps o Apollo"


COLONNE = ["Punti", "Prossimo passo", "Corsie", "Nome", "Codice fiscale", "Età", "Perché è in lista", "Immobile o zona",
           "Telefono", "Altri telefoni", "Email", "Fonte telefono", "Esito AXAS", "GN", "Apollo", "Esito contatto", "Note"]
LARGHEZZE = [7, 30, 26, 28, 18, 6, 70, 34, 14, 16, 22, 16, 16, 18, 12, 18, 20]


def motivi(r: dict) -> str:
    unici = list(dict.fromkeys(r["motivi"]))
    return " | ".join(unici[:5]) + (f" | e altri {len(unici) - 5}" if len(unici) > 5 else "")


def gn(r: dict) -> str:
    g = list(map(str, r["gn"]))
    return ", ".join(g[:8]) + (f" e altri {len(g) - 8}" if len(g) > 8 else "")


def foglio(wb, titolo: str, persone: list[dict]):
    ws = wb.create_sheet(titolo)
    ws.append(COLONNE)
    for r in persone:
        ws.append([r["punti"], r["prossimo"], ", ".join(r["corsie"]), r["nome"], r["cf"], r["eta"], motivi(r)," | ".join(map(str, r["luogo"]))[:200], r["telefono"],
                   r["altri"], r["email"], r["fonte"], r["axas"], gn(r), "", "", " | ".join(r["note"])[:300]])
    for i, w in enumerate(LARGHEZZE, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F4E78")
        c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "E2"
    ws.auto_filter.ref = ws.dimensions


def genera(consegne, mapp, uscita):
    tutti = ultimo(consegne, "Pignoramenti_FVG_*.xlsx", "Tavolare_FVG_tutti_i_dati_*.xlsx")
    succ = ultimo(consegne, "Successioni_FVG_*.xlsx")
    comp = ultimo(consegne, "Compravendite_5_anni_FVG_*.xlsx")
    reg = Registro()
    pignoramenti(reg, tutti)
    multi(reg, succ, "Successione", "Eredi (nuovi proprietari)", "C.F. eredi", "Età eredi", 35, "Presentata",
          lambda r: f"Erede, successione {r['GN']} ({r['Ufficio']}) del {giorno(r['Presentata'])}")
    multi(reg, comp, "Compravendita 5 anni", "Acquirenti", "C.F. acquirenti", "Età acquirenti oggi", 20,
          "Compie 5 anni il", lambda r: f"Comprò 5 anni fa, {r['GN']} ({r['Ufficio']}), quinto anniversario il {giorno(r['Compie 5 anni il'])}")
    if mapp:
        mappatura(reg, mapp)
    uniti = reg.unisci_senza_cf()

    persone = list(reg.p.values())
    for r in persone:
        r["punti"], r["prossimo"] = punteggio(r), prossimo(r)
    persone.sort(key=lambda r: (-r["punti"], not r["recente"], r["nome"]))
    attivi = [r for r in persone if not r["prossimo"].startswith(("Nessuno", "Richiamare", "Azienda", "Verificare", "Leggere"))]

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Leggimi"
    for riga in [
        [f"Registro unico dei potenziali clienti, aggiornato al {OGGI:%d/%m/%Y}"], [],
        ["Fonti", f"{tutti.name}, {succ.name}, {comp.name}, {mapp.name if mapp else 'senza mappatura'}"],
        ["Una riga è", "una persona (codice fiscale o P.IVA). Chi compare in più corsie è su una riga sola. Una riga "
                       "senza codice fiscale si unisce a quella con lo stesso nome, la stessa età e lo stesso immobile."],
        ["Punti", "corsia più forte (pignoramento ALTA 50, MEDIA 40, +5 se il debito è ≤ 20.000 €; successione 35; "
                  "mappatura ≥ 87 anni in piena proprietà 30, ≥ 80 anni in piena proprietà o più abitazioni 20, altri 5; compravendita di 5 anni "
                  "prima 20; pignoramento, successione o compravendita ritirati 0). Un pignoramento all'asta porta la corsia a 10 anche se la persona ha altre pratiche: se una è ancora ALTA o MEDIA la riga va in «Verificare», +10 per ogni altra corsia, +10 con telefono, +5 se recente "
                  "(pignoramento presentato da 30 giorni o decretato da 60, successione presentata da 30, quinto anniversario "
                  "da 30 giorni; mai per gli atti ritirati). Le corsie a 0 punti non danno i 10 dell'altra corsia, −25 se AXAS ha avuto «Non vende»."],
        ["Prossimo passo", "vale il primo che si applica: debitore da leggere; età ≥ 105; azienda non pignorata; pignoramento "
                           "all'asta (con uno attivo: Verificare); atti tutti ritirati; AXAS «Non vende»; c'è un telefono: "
                           "Chiamare; solo compravendita senza telefono: Lettera o campagna di zona; altrimenti cercare il telefono."],
        ["Lista della settimana", "le prime 20 persone da lavorare (esclusi aste, ritirati, «Non vende», aziende non pignorate, età ≥ 105 e pratiche senza debitore). A pari punti prima gli eventi recenti, poi l'ordine alfabetico."],
        ["Senza debitore", "pratiche di pignoramento che nella fonte non hanno debitore: una riga ciascuna, «(debitore da leggere)», da completare leggendo il Titolo."],
        ["Da arricchire", "chi va lavorato, non ha telefono e ha almeno 30 punti, in ordine di punti: la lista da passare a Real Maps o Apollo."],
        ["Telefono", "solo numeri veri; le istruzioni di ricerca delle fonti («Cerca su INI-PEC…») sono in Note."],
        ["Aziende", "restano in lista solo se pignorate (si contattano via PEC); le altre sono escluse."],
        ["Colonne vuote", "Apollo ed Esito contatto le riempie chi lavora la lista."],
        ["Riservato", "dati personali dal Tavolare e dalla mappatura: restano sul PC e su Drive, non in Delera."],
    ]:
        ws.append(riga)
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 22, 120
    ws["A1"].font = Font(bold=True, size=13)

    foglio(wb, "Lista della settimana", attivi[:20])
    foglio(wb, "Persone", persone)
    foglio(wb, "Incroci", [r for r in persone if len(r["corsie"]) > 1])
    foglio(wb, "Da arricchire", [r for r in attivi if not r["telefono"] and r["punti"] >= 30])
    uscita.parent.mkdir(parents=True, exist_ok=True)
    wb.save(uscita)

    conta = {}
    for r in persone:
        for c in r["corsie"]:
            conta[c] = conta.get(c, 0) + 1
    print("persone", len(persone), "| per corsia", conta, "| in più corsie", sum(len(r["corsie"]) > 1 for r in persone))
    print("con telefono", sum(bool(r["telefono"]) for r in persone), "| senza CF", sum(not r["cf"] for r in persone),
          "| atti con nomi e CF disallineati", reg.disallineati, "| righe senza CF unite", uniti)
    print("prossimo passo", {k: sum(r["prossimo"] == k for r in persone) for k in dict.fromkeys(r["prossimo"] for r in persone)})
    print("da arricchire", len([r for r in attivi if not r["telefono"] and r["punti"] >= 30]),
          "| punti lista della settimana", [r["punti"] for r in attivi[:20]])
    print("salvato", uscita)


if __name__ == "__main__":
    genera(*map(Path, sys.argv[1:]))
