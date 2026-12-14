"""Genera l'immagine d'apertura del README in due temi: python docs/img/tema/hero.py

Stessi colori di logo-chiaro.svg e logo-scuro.svg. Una richiesta in italiano entra nell'agente, che la porta ai
cinque lavori. Le linee scorrono piano; con «riduci movimento» stanno ferme.
"""
from pathlib import Path

TEMI = {
    "chiaro": "--bg:#fbf8f3;--card:#fff;--line:#e5dccd;--ink:#1f2933;--mute:#5f6b78;--acc:#c4572e;--teal:#1f7a6d;--gold:#a86a12;--glow:#c4572e",
    "scuro": "--bg:#14191f;--card:#1e252d;--line:#313b46;--ink:#ece6db;--mute:#a3adb8;--acc:#ec8a5f;--teal:#52c4b1;--gold:#e2b552;--glow:#ec8a5f",
}

HUB_X, HUB_Y = 660, 262  # centro del riquadro dell'agente
LAVORI = [  # titolo, dettaglio, colore
    ("Cerca su 13 portali", "doppioni uniti, tutti i link", "acc"),
    ("Tiene il CRM Delera", "note, fasi, appuntamenti", "teal"),
    ("Prepara gli annunci", "Getrix e idealista, con revisore", "gold"),
    ("Legge il Tavolare", "pignoramenti e successioni", "teal"),
    ("Risponde da Telegram", "dal telefono, con conferma", "acc"),
]


def svg(tema: str) -> str:
    righe = []
    a = righe.append
    a('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 520" width="1200" height="520" role="img" aria-labelledby="t d">')
    a('<title id="t">agente-immobiliare</title>')
    a('<desc id="d">Una richiesta scritta in italiano entra nell\'agente dentro Claude Code, che cerca su 13 portali, '
      'tiene il CRM Delera, prepara gli annunci, legge il Tavolare e risponde da Telegram. Le azioni che non si '
      'annullano restano a una persona.</desc>')
    a('<style>')
    a(f'svg{{{TEMI[tema]}}}')
    a('text{font-family:ui-sans-serif,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;fill:var(--ink)}')
    a('.m{fill:var(--mute)}.b{font-weight:700}.mono{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}')
    a('.c{fill:var(--card);stroke:var(--line)}')
    a('.f{fill:none;stroke-width:2;stroke-linecap:round;stroke-dasharray:2 10;animation:scorri 1.6s linear infinite}')
    a('@keyframes scorri{to{stroke-dashoffset:-24}}')
    a('.dot{fill:#fff;animation:pulsa 1.8s ease-in-out infinite;transform-box:fill-box;transform-origin:center}')
    a('.d2{animation-delay:.25s}.d3{animation-delay:.5s}')
    a('@keyframes pulsa{0%,60%,100%{transform:translateY(0);opacity:1}30%{transform:translateY(-5px);opacity:.55}}')
    a('.alone{animation:respira 4.8s ease-in-out infinite;transform-box:fill-box;transform-origin:center}')
    a('@keyframes respira{50%{transform:scale(1.15);opacity:.6}}')
    a('@media (prefers-reduced-motion:reduce){*{animation:none!important}}')
    a('</style>')
    a('<defs><radialGradient id="alone"><stop offset="0" stop-color="var(--glow)" stop-opacity=".22"/>'
      '<stop offset="1" stop-color="var(--glow)" stop-opacity="0"/></radialGradient>'
      '<pattern id="punti" width="26" height="26" patternUnits="userSpaceOnUse">'
      '<circle cx="2" cy="2" r="1" fill="var(--line)"/></pattern></defs>')
    a('<rect x="1" y="1" width="1198" height="518" rx="26" fill="var(--bg)" stroke="var(--line)"/>')
    a('<rect x="1" y="1" width="1198" height="518" rx="26" fill="url(#punti)" opacity=".7"/>')

    # Colonna di sinistra: chi è e cosa gli si chiede
    a('<text x="64" y="92" font-size="13" class="b" letter-spacing="2.4" fill="var(--acc)" style="fill:var(--acc)">PLUGIN PER CLAUDE CODE</text>')
    a('<text x="62" y="146" font-size="44" class="b mono">agente-immobiliare</text>')
    a('<text x="64" y="186" font-size="19" class="m">Un collaboratore in più per l\'agenzia.</text>')
    a('<text x="64" y="212" font-size="19" class="m">Gli scrivi in italiano, lavora come una persona attenta.</text>')
    a('<text x="64" y="270" font-size="12" class="b m" letter-spacing="1.6">LA RICHIESTA</text>')
    a('<rect x="64" y="282" width="400" height="96" rx="16" class="c"/>')
    a('<circle cx="94" cy="312" r="13" fill="var(--teal)"/><text x="94" y="317" font-size="13" class="b" text-anchor="middle" style="fill:#fff">A</text>')
    a('<text x="118" y="310" font-size="15">Cliente cerca un trilocale a Trieste,</text>')
    a('<text x="118" y="332" font-size="15">massimo 250.000 €, con ascensore.</text>')
    a('<text x="118" y="358" font-size="13" class="m">agente dell\'agenzia, da Telegram o dal terminale</text>')
    for i, (testo, colore) in enumerate((("13 portali", "acc"), ("CRM Delera", "teal"), ("macOS · Windows", "gold"))):
        x = 64 + [0, 118, 244][i]
        w = [106, 118, 164][i]
        a(f'<rect x="{x}" y="412" width="{w}" height="32" rx="16" class="c"/>')
        a(f'<circle cx="{x + 18}" cy="428" r="5" fill="var(--{colore})"/>')
        a(f'<text x="{x + 30}" y="433" font-size="14">{testo}</text>')

    # La richiesta entra nell'agente
    a(f'<path class="f" stroke="var(--acc)" d="M464 330 C530 330 540 {HUB_Y} {HUB_X - 64} {HUB_Y}"/>')

    # L'agente: lo stesso segno del logo
    a(f'<circle class="alone" cx="{HUB_X}" cy="{HUB_Y}" r="120" fill="url(#alone)"/>')
    a(f'<rect x="{HUB_X - 62}" y="{HUB_Y - 62}" width="124" height="124" rx="28" fill="var(--acc)" style="fill:var(--acc)"/>')
    a(f'<path d="M{HUB_X - 32} {HUB_Y + 6} L{HUB_X} {HUB_Y - 24} L{HUB_X + 32} {HUB_Y + 6} V{HUB_Y + 36} H{HUB_X - 32} Z" '
      'fill="none" stroke="#fff" stroke-width="8" stroke-linejoin="round"/>')
    for k, dx in enumerate((-14, 0, 14)):
        a(f'<circle class="dot{" d" + str(k + 1) if k else ""}" cx="{HUB_X + dx}" cy="{HUB_Y + 20}" r="5"/>')
    a(f'<text x="{HUB_X}" y="{HUB_Y + 92}" font-size="14" class="b" text-anchor="middle">l\'agente</text>')
    a(f'<text x="{HUB_X}" y="{HUB_Y + 112}" font-size="13" class="m" text-anchor="middle">skill, server MCP, strumenti</text>')

    # I cinque lavori
    x0, y0, passo, alto = 820, 34, 84, 66
    for i, (titolo, dettaglio, colore) in enumerate(LAVORI):
        y = y0 + i * passo
        cy = y + alto / 2
        a(f'<path class="f" stroke="var(--{colore})" style="animation-delay:{i * .2:.1f}s" '
          f'd="M{HUB_X + 62} {HUB_Y} C{HUB_X + 130} {HUB_Y} {x0 - 70} {cy} {x0} {cy}"/>')
        a(f'<rect x="{x0}" y="{y}" width="330" height="{alto}" rx="14" class="c"/>')
        a(f'<rect x="{x0}" y="{y + 14}" width="4" height="{alto - 28}" rx="2" fill="var(--{colore})"/>')
        a(f'<text x="{x0 + 24}" y="{y + 29}" font-size="17" class="b">{titolo}</text>')
        a(f'<text x="{x0 + 24}" y="{y + 50}" font-size="14" class="m">{dettaglio}</text>')

    # La regola che vale per tutto
    a(f'<text x="{HUB_X}" y="482" font-size="14" text-anchor="middle" class="m">'
      'Salvare, pubblicare, eliminare: <tspan class="b" style="fill:var(--gold)">l\'ultimo clic resta a una persona</tspan>.</text>')
    a('</svg>')
    return "\n".join(righe) + "\n"


if __name__ == "__main__":
    qui = Path(__file__).parent
    for tema in TEMI:
        (qui / f"hero-{tema}.svg").write_text(svg(tema), encoding="utf-8")
        print(qui / f"hero-{tema}.svg")
