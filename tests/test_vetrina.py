"""README e docs: SVG validi e leggeri, link che portano a un file, nessun dato reale."""
import importlib.util
import pathlib

RADICE = pathlib.Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("controlla_vetrina", RADICE / "strumenti" / "controlla_vetrina.py")
vetrina = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(vetrina)


def test_la_vetrina_passa_il_controllo():
    assert vetrina.tutti_gli_errori() == []


def test_ogni_funzione_ha_il_suo_svg():
    nomi = {f.stem for f in vetrina.svg()}
    assert {"logo", "ricerca", "chrome", "tavolare", "delera", "annunci", "configura", "bot", "architettura"} <= nomi


def test_il_controllo_trova_un_svg_con_script(tmp_path):
    file = tmp_path / "x.svg"
    file.write_text('<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>', encoding="utf-8")
    vetrina.RADICE, prima = tmp_path, vetrina.RADICE
    try:
        errori = vetrina.errori_svg(file)
    finally:
        vetrina.RADICE = prima
    assert any("<script>" in e for e in errori)


def test_il_controllo_trova_un_link_rotto_e_un_ancora_sbagliata(tmp_path):
    (tmp_path / "a.md").write_text("# Titolo uno\n\n[b](b.md) [c](c.md#niente) [ok](a.md#titolo-uno)\n", encoding="utf-8")
    (tmp_path / "c.md").write_text("# Altro\n", encoding="utf-8")
    vetrina.RADICE, prima = tmp_path, vetrina.RADICE
    try:
        errori = vetrina.errori_link(tmp_path / "a.md")
    finally:
        vetrina.RADICE = prima
    assert len(errori) == 2
    assert "b.md" in errori[0] and "#niente" in errori[1]


def test_il_controllo_trova_email_e_cellulari(tmp_path):
    (tmp_path / "a.md").write_text("Scrivi a mario@agenzia.it o al 347 123 4567. Esempio: anna@example.com.\n", encoding="utf-8")
    vetrina.RADICE, prima = tmp_path, vetrina.RADICE
    try:
        errori = vetrina.errori_nomi(tmp_path / "a.md")
    finally:
        vetrina.RADICE = prima
    assert len(errori) == 2
