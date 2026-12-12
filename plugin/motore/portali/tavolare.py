"""Accesso al Tavolare per una settimana con un solo login SPID.

Il Tavolare dà un token (JWT) valido 7 giorni, ma lo tiene in un cookie di sessione e l'app lo legge solo dalla
memoria della singola tab. La sessione SPID di LoginFVG muore in meno di 45 minuti (misurato il 10/12/2026), quindi
rientrare da login.jsp non basta. Qui il token si salva cifrato per l'utente del computer (segreti.py: DPAPI su
Windows, Portachiavi su macOS) e si rimette nella tab dell'agente: vale finché non scade, anche dopo un riavvio di
Chrome.

Il login SPID lo fa una persona dell'agenzia, con la sua identità: il suo nome arriva dalla configurazione
([tavolare] persona_spid in agenzia.toml) e compare solo nel messaggio che chiede di rifare il login.

    python -m motore.portali.tavolare salva    # legge il token dal Chrome e lo salva se è più nuovo
    python -m motore.portali.tavolare entra    # apre il Tavolare collegato e dice fino a quando
    python -m motore.portali.tavolare stato    # scadenza del token salvato, senza aprire Chrome
    python -m motore.portali.tavolare dimentica  # cancella il token salvato
"""
import base64
import json
import sys
import time
from datetime import datetime

from .. import agenzia
from . import segreti
from .browser import Scheda
from .modello import ErrorePortale

APP = "https://tavolare.regione.fvg.it/interrogazioni/app/"
MARGINE_SECONDI = 600  # un token che scade fra meno di 10 minuti non vale la pena usarlo

LEGGI_COOKIE = r"""(() => {
  const c = document.cookie.split('; ').find(x => x.startsWith('interrogazioniJwtToken='));
  return c ? c.slice('interrogazioniJwtToken='.length) : '';
})()"""

METTI = r"""(() => {
  const jwt = %s;
  const p = JSON.parse(atob(jwt.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')));
  const profili = (p.user && p.user.profiles) || [];
  sessionStorage.setItem('interrogazioniJwtToken', jwt);
  if (profili.length === 1) sessionStorage.setItem('interrogazioniProfileId', profili[0].id);
  return profili.length;
})()"""

COLLEGATO = r"""(() => !!sessionStorage.getItem('interrogazioniJwtToken') &&
  ![...document.querySelectorAll('a,button')].some(e => e.offsetWidth && /^\s*Login\s*$/.test(e.innerText)))()"""


class TokenScaduto(ErrorePortale):
    pass


def scadenza(jwt: str) -> int:
    """Il campo exp del token, in secondi Unix. Non controlla la firma: quella la controlla il Tavolare."""
    corpo = jwt.split(".")[1]
    return int(json.loads(base64.urlsafe_b64decode(corpo + "=" * (-len(corpo) % 4)))["exp"])


def valido(jwt: str, adesso: float) -> bool:
    return bool(jwt) and scadenza(jwt) - MARGINE_SECONDI > adesso


def piu_nuovo(a: str, b: str) -> str:
    """Fra due token (anche vuoti) quello che scade più tardi."""
    if not a or not b:
        return a or b
    return a if scadenza(a) >= scadenza(b) else b


NOME_SEGRETO = "tavolare-token"
LOGIN = "https://tavolare.regione.fvg.it/interrogazioni/jsp/login.jsp"


def persona_spid() -> str:
    """Chi fa il login SPID per l'agenzia, dalla configurazione; "" se non è indicato."""
    try:
        t = agenzia.carica().tavolare
    except agenzia.ErroreConfigurazione:
        return ""
    return t.persona_spid if t else ""


def richiesta_login() -> str:
    chi = persona_spid()
    return (f"serve un login SPID di {chi} su {LOGIN} nel Chrome dell'agenzia" if chi else
            f"serve un login SPID su {LOGIN} nel Chrome dell'agenzia, fatto dalla persona indicata nella "
            "configurazione dell'agenzia ([tavolare] persona_spid in agenzia.toml)")


def salvato() -> str:
    return segreti.leggi(NOME_SEGRETO)


def salva(jwt: str) -> bool:
    """Scrive il token se è più nuovo di quello salvato. True se l'ha scritto."""
    vecchio = salvato()
    if not jwt or piu_nuovo(jwt, vecchio) != jwt or jwt == vecchio:
        return False
    segreti.salva(NOME_SEGRETO, jwt)
    return True


def entra(scheda: Scheda) -> int:
    """Porta la tab nel Tavolare collegata e salva il token del Chrome se è più nuovo. Torna la scadenza.

    TokenScaduto se né il Chrome né il disco hanno un token valido: serve il login SPID di una persona.
    """
    scheda.vai(APP)
    time.sleep(3)
    dal_chrome = scheda.esegui(LEGGI_COOKIE)
    if valido(dal_chrome, time.time()):
        salva(dal_chrome)
    jwt = piu_nuovo(dal_chrome, salvato())
    if not valido(jwt, time.time()):
        raise TokenScaduto("il token del Tavolare è scaduto: " + richiesta_login())
    scheda.esegui(METTI % json.dumps(jwt))
    scheda.vai(APP)
    time.sleep(5)
    if scheda.esegui(COLLEGATO) != "true":
        raise ErrorePortale("token messo nella tab ma il Tavolare non risulta collegato")
    return scadenza(jwt)


def _quando(secondi: int) -> str:
    return datetime.fromtimestamp(secondi).strftime("%d/%m/%Y %H:%M")


def main(comando: str) -> None:
    if comando == "stato":
        jwt = salvato()
        if not jwt:
            print("nessun token salvato: " + richiesta_login())
        elif not valido(jwt, time.time()):
            print(f"token salvato scaduto il {_quando(scadenza(jwt))}: " + richiesta_login())
        else:
            print(f"token salvato valido fino al {_quando(scadenza(jwt))}")
        return
    if comando == "dimentica":
        print("token cancellato" if segreti.cancella(NOME_SEGRETO) else "nessun token salvato")
        return
    with Scheda() as scheda:
        if comando == "salva":
            scheda.vai(APP)
            time.sleep(3)
            jwt = scheda.esegui(LEGGI_COOKIE)
            if not valido(jwt, time.time()):
                print("nel Chrome non c'è un token valido")
            else:
                print(("salvato" if salva(jwt) else "già salvato") + f", valido fino al {_quando(scadenza(jwt))}")
        elif comando == "entra":
            print(f"Tavolare collegato, token valido fino al {_quando(entra(scheda))}")
        else:
            raise SystemExit(f"comando sconosciuto: {comando} (salva, entra, stato, dimentica)")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "stato")
