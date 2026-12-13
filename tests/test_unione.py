"""Casi sintetici per gli annunci pubblicati su più portali."""
import unittest
from dataclasses import replace

from motore.portali.modello import Dettaglio
from motore.portali.unione import Regola, avvisi_gruppo, da_verificare, indirizzo_di, motivo_coppia, raggruppa
from tests.conftest import annuncio_sintetico


class TestAffitti(unittest.TestCase):
    testo = "Rif. B1234 Rustico ristrutturato con soggiorno angolo cottura camera matrimoniale bagno con doccia e soffitta"
    base = replace(annuncio_sintetico(), portale="primo", indirizzo="Via dei Pini 12", piano="1", mq=50,
                   titolo="Bilocale", agenzia="Studio Affitti Rossi", descrizione=testo,
                   dettaglio=None, comune="Bologna", prezzo=520, ribasso_pct=None)
    copia = replace(base, portale="secondo", indirizzo="Via dei Pini s.n.c.", mq=None)

    def test_senza_mq_con_descrizione_o_dettaglio(self):
        breve = replace(self.base, descrizione="Rustico")
        self.assertIsNone(motivo_coppia(breve, self.copia))
        dettaglio = Dettaglio(descrizione=self.testo, caratteristiche=[], letto_il="oggi")
        terzo = replace(self.base, portale="terzo", indirizzo="Via dei Pini")
        gruppo, = raggruppa([replace(breve, dettaglio=dettaglio), self.copia, terzo])
        self.assertEqual(len(gruppo.annunci), 3)

    def test_riferimento_con_agenzia(self):
        breve = replace(self.copia, descrizione="RIF B1234", agenzia="Rossi Studio Affitti")
        self.assertEqual(motivo_coppia(self.base, breve).regola, Regola.RIFERIMENTO)
        self.assertIsNone(motivo_coppia(self.base, replace(breve, agenzia="Altra")))

    def test_contraddizioni_non_superate_dal_testo(self):
        for dati in [dict(comune="Imola"), dict(indirizzo="Via dei Pini 13"),
                     dict(indirizzo="Via Roma"), dict(piano="2"), dict(mq=90),
                     dict(descrizione=self.testo.replace("B1234", "B1235"))]:
            with self.subTest(dati=dati):
                self.assertIsNone(motivo_coppia(self.base, replace(self.copia, **dati)))

    def test_testo_modello_e_piani_diversi(self):
        altro = replace(self.base, id="altra", piano="2")
        self.assertEqual(len(raggruppa([self.base, altro, self.copia])), 3)
        self.assertIsNone(motivo_coppia(self.base, replace(self.copia, mq=50, piano="2")))

    def test_indirizzi(self):
        a = replace(self.base, indirizzo="Via delle Rose 1", titolo="Trilocale via delle Rose 1 412, Imola")
        self.assertEqual(indirizzo_di(a), indirizzo_di(replace(a, indirizzo="Via delle Rose 1, 412")))
        self.assertEqual(indirizzo_di(replace(a, indirizzo="Vicolo S. Carlo, ")),
                         indirizzo_di(replace(a, indirizzo="Vicolo San Carlo")))

    def test_civico_dal_titolo_con_san_abbreviato(self):
        a = replace(self.base, indirizzo="Vicolo S. Carlo, ", titolo="Trilocale vicolo San Carlo, 11, Imola")
        self.assertEqual(indirizzo_di(a).civico, 11)

    def test_avvisi_sui_gruppi_uniti(self):
        gruppo, = raggruppa([replace(self.base, piano="R"), self.copia])
        self.assertIn("primo R", avvisi_gruppo(gruppo)[0])
        gruppo, = raggruppa([replace(a, indirizzo=None) for a in (self.base, self.copia)])
        self.assertIn("Indirizzo assente", avvisi_gruppo(gruppo)[0])

    def test_conflitto_mq_segnalato_anche_con_terzo_senza_mq(self):
        terzo = replace(self.base, portale="terzo", mq=35)
        gruppi = raggruppa([self.base, self.copia, terzo])
        self.assertEqual(len(gruppi), 2)
        caso, = da_verificare(gruppi)
        self.assertIn("superfici diverse", caso["motivo"])

    def test_non_preferisce_la_superficie_minore_quando_mancano_i_mq(self):
        # Due versioni della stessa offerta, più una con superficie discordante.
        terzo = replace(self.base, portale="terzo", mq=35, descrizione="Rif B1234 " + self.testo + " e cantina")
        gruppi = raggruppa([terzo, self.copia, self.base])
        self.assertIn({"primo", "secondo"}, [set(g.portali) for g in gruppi])
        self.assertIn("b1234", da_verificare(gruppi)[0]["motivo"])

    def test_foto_e_coordinate_sono_solo_indizi(self):
        a = replace(self.base, agenzia=None, foto="foto.jpg", lat=43.8, lon=10.4)
        b = replace(a, portale="altro", mq=None, descrizione=None)
        for copia in (b, replace(b, foto=None)):
            gruppi = raggruppa([a, copia])
            self.assertEqual(len(gruppi), 2)
            self.assertEqual(len(da_verificare(gruppi)), 1)
