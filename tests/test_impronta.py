"""L'impronta di comportamento su copie dei client caricate da una cartella temporanea: i file veri non si toccano."""
from __future__ import annotations

import importlib.util
import itertools
import json
import pathlib
import sys

import pytest

RADICE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RADICE / "strumenti"))
from impronta import comportamento  # noqa: E402

_n = itertools.count()

# portale -> (modifica innocua, parametro di un filtro rinominato e chiave di quel filtro, totale letto male)
MUTAZIONI = {
    "subito": (  # trasporto chrome
        [('        items = stato.get("items") or {}\n',
          '        # la lista dei risultati e il suo totale stanno sotto items\n        elenco = stato.get("items") or {}\n'),
         ('if items.get("hasError")', 'if elenco.get("hasError")'),
         ('for x in items.get("originalList")', 'for x in elenco.get("originalList")'),
         ('_intero(items.get("total")), pagine=_intero(items.get("totalPages"))',
          '_intero(elenco.get("total")), pagine=_intero(elenco.get("totalPages"))')],
        ([('Filtro("szs", "enum", MQ)', 'Filtro("szx", "enum", MQ)'), ('"pe", "szs", "sze"', '"pe", "szx", "sze"')],
         "mq_min"),
        [('totale=_intero(items.get("total"))', 'totale=_intero(items.get("count"))')],
    ),
    "astalegale": (  # trasporto http
        [('    res = ricerca["results"]\n', '    # results ha la pagina corrente e il totale\n    risultati = ricerca["results"]\n'),
         ('res.get("totalResults"), res.get("pageSize")', 'risultati.get("totalResults"), risultati.get("pageSize")'),
         ('for r in res.get("currentPage")', 'for r in risultati.get("currentPage")')],
        ([('"prezzo_min": "prezzo_da"', '"prezzo_min": "prezzo_dal"')], "prezzo_min"),
        [('totale, per_pagina = res.get("totalResults")', 'totale, per_pagina = res.get("total")')],
    ),
}


def impronte(tmp_path, portale: str, sostituzioni=()) -> dict[str, str]:
    testo = (RADICE / "plugin" / "motore" / "clienti" / f"{portale}.py").read_text(encoding="utf-8")
    for vecchio, nuovo in sostituzioni:
        assert vecchio in testo, vecchio
        testo = testo.replace(vecchio, nuovo)
    filtri = RADICE / "plugin" / "motore" / "filtri"
    if not (tmp_path / "filtri").exists():
        (tmp_path / "filtri").symlink_to(filtri)  # i client leggono la mappa da ../filtri accanto a sé
    (tmp_path / "clienti").mkdir(exist_ok=True)
    f = tmp_path / "clienti" / f"{portale}_{next(_n)}.py"
    f.write_text(testo, encoding="utf-8")
    nome = f"motore.clienti._copia_{f.stem}"  # nel pacchetto motore.clienti, per gli import relativi del client
    spec = importlib.util.spec_from_file_location(nome, f)
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[nome] = modulo
    spec.loader.exec_module(modulo)
    mappa = json.loads((filtri / f"{portale}.json").read_text(encoding="utf-8"))
    return comportamento(portale, modulo.Client, mappa)


def cambiate(prima: dict, dopo: dict) -> set[str]:
    assert prima.keys() == dopo.keys()
    return {json.loads(i)[0] for i in prima if prima[i] != dopo[i]}


@pytest.mark.parametrize("portale", sorted(MUTAZIONI))
def test_modifica_innocua_lascia_valide_le_prove(tmp_path, portale):
    prima = impronte(tmp_path, portale)
    assert all(x.startswith("comportamento:") for x in prima.values())
    assert impronte(tmp_path, portale, MUTAZIONI[portale][0]) == prima


@pytest.mark.parametrize("portale", sorted(MUTAZIONI))
def test_parametro_rinominato_invalida_solo_le_prove_di_quel_filtro(tmp_path, portale):
    sostituzioni, chiave = MUTAZIONI[portale][1]
    assert cambiate(impronte(tmp_path, portale), impronte(tmp_path, portale, sostituzioni)) == {chiave}


@pytest.mark.parametrize("portale", sorted(MUTAZIONI))
def test_totale_letto_male_invalida_tutte_le_prove(tmp_path, portale):
    prima = impronte(tmp_path, portale)
    dopo = impronte(tmp_path, portale, MUTAZIONI[portale][2])
    assert all(prima[i] != dopo[i] for i in prima)


def test_filtro_che_non_cambia_la_richiesta_tiene_il_sorgente(tmp_path):
    dopo = impronte(tmp_path, "subito", [('"pe", "szs", "sze"', '"pe", "sze"')])  # szs non entra più nella query
    sorgente = {json.loads(i)[0] for i, x in dopo.items() if x.startswith("sorgente:")}
    assert sorgente == {"mq_min"}
