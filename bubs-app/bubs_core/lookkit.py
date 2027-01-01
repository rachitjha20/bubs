"""The look kit (2.0.0b51): what Bubs adds so the apps it builds look finished, not generated.

Why (30 Dec 2026, Aditya: "the product created by bubs looks average"): on the 0.15.1 yoga build the designer
chose Cormorant Garamond and Hind, a Jaipur palette and a block-print band, and the page showed Georgia and
the system font. No font files were added, the app's own security policy (fonts from 'self' only) would have
blocked a font service anyway, every build wrote its CSS from nothing, and nothing compared the page with
the design. So the look is now data that Bubs itself turns into files:

1. The designer ends design.md with a LOOK SHEET: a fenced ```look block of fixed fields (two fonts from the
   list Bubs ships, six to eight colours, radius, density, one drawing). parse() reads it, check() fixes what
   is out of range (contrast below WCAG AA, unknown fonts) and says what it changed.
2. write() puts the kit in the project's look/ folder: the font files with their licences, theme.css (font
   faces + tokens, with the names shadcn/ui and Tailwind read), kit.css (header, hero, buttons, cards, rows,
   forms, notices, empty states, footer), drawings coloured from the sheet, a Tailwind theme, and LOOK.md, the
   developers' guide. It is served by the app itself, so a strict security policy allows it.
3. brief() is what developers, testers and reviewers are told: use the kit, never load fonts from elsewhere.
4. probe()/notes() are the free look check in the browser test: a font the page asks for that isn't there,
   short titles squeezed over many lines, a kit that isn't linked, a start page with no picture or drawing.

The person still picks the look (tech.STYLES): the kit carries the designer's sheet, whatever style it is.
All bundled fonts are under the SIL Open Font License 1.1 (from the Fontsource packages): they may be
bundled, embedded and redistributed with software, including the apps people build, as long as the licence
travels with them and the fonts aren't sold on their own. write() copies each family's OFL.txt next to it.
"""
import json
import os
import re

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "look")
FONT_DIR = os.path.join(HERE, "fonts")
FOLDER = "look"                     # the kit's folder inside the project
SHEET_FILE = "look.json"
FENCE = re.compile(r"```look\s*\n(.*?)```", re.S)

# Every bundled family: its name, its job and what it feels like (the designer picks by feel, not by fame).
FONTS = {
    # display faces (titles, the hero, numbers on show)
    "fraunces": ("Fraunces", "display", "soft old-style serif, warm and a little playful (food, craft, books)"),
    "playfair-display": ("Playfair Display", "display", "high-contrast serif, elegant (fashion, events, hotels)"),
    "cormorant-garamond": ("Cormorant Garamond", "display", "light classical serif, calm (wellness, weddings, art)"),
    "dm-serif-display": ("DM Serif Display", "display", "bold friendly serif, one weight (cafes, magazines)"),
    "instrument-serif": ("Instrument Serif", "display", "slim modern serif, one weight (studios, portfolios)"),
    "young-serif": ("Young Serif", "display", "chunky rounded serif, one weight (bakeries, kids, local shops)"),
    "lora": ("Lora", "display", "sturdy readable serif (schools, clinics, law, long reading)"),
    "bodoni-moda": ("Bodoni Moda", "display", "sharp fashion serif (luxury, beauty, jewellery)"),
    "bricolage-grotesque": ("Bricolage Grotesque", "display", "quirky grotesque with character (startups, events)"),
    "space-grotesk": ("Space Grotesk", "display", "technical grotesque (software, data, science)"),
    "syne": ("Syne", "display", "wide expressive sans (art, music, agencies)"),
    "outfit": ("Outfit", "display", "clean geometric sans (fitness, apps, services)"),
    "unbounded": ("Unbounded", "display", "wide rounded display sans (gaming, sport, youth brands)"),
    "archivo-black": ("Archivo Black", "display", "heavy poster sans, one weight (sport, sales, bold news)"),
    # body faces (everything people read and type)
    "inter": ("Inter", "body", "neutral screen sans, very readable (dashboards, admin, anything)"),
    "dm-sans": ("DM Sans", "body", "friendly low-contrast sans"),
    "manrope": ("Manrope", "body", "modern semi-geometric sans"),
    "plus-jakarta-sans": ("Plus Jakarta Sans", "body", "rounded modern sans, polished"),
    "source-sans-3": ("Source Sans 3", "body", "plain humanist sans, long text"),
    "ibm-plex-sans": ("IBM Plex Sans", "body", "engineered sans, serious (finance, tools)"),
    "work-sans": ("Work Sans", "body", "simple grotesque, a little wide"),
    "nunito-sans": ("Nunito Sans", "body", "soft rounded sans, gentle (health, kids, care)"),
    "hind": ("Hind", "body", "humanist sans from the Indian Type Foundry (Hindi can follow later)"),
    "atkinson-hyperlegible": ("Atkinson Hyperlegible", "body", "made for low vision readers (public services)"),
    "figtree": ("Figtree", "body", "clean friendly geometric sans"),
    "public-sans": ("Public Sans", "body", "neutral government-style sans"),
    "karla": ("Karla", "body", "quirky grotesque, small shops and blogs"),
    # code and numbers
    "jetbrains-mono": ("JetBrains Mono", "mono", "code, receipts, codes people copy"),
    "ibm-plex-mono": ("IBM Plex Mono", "mono", "code, tables of figures"),
}
# A look without bundled files: the system's own font (Apple style, or a person who asks for it).
SYSTEM = "system"
SYSTEM_STACK = 'system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif'
FALLBACK = {"display": "Georgia, 'Times New Roman', serif", "body": SYSTEM_STACK,
            "mono": "ui-monospace, 'SF Mono', Menlo, Consolas, monospace"}
SANS_DISPLAY = {"bricolage-grotesque", "space-grotesk", "syne", "outfit", "unbounded", "archivo-black"}

COLOR_ROLES = ("background", "surface", "text", "muted", "primary", "on_primary", "accent", "border")
ART = ("arch", "waves", "hills", "leaves", "blobs", "grid", "none")
DENSITY = {"airy": 1.25, "regular": 1.0, "compact": 0.8}
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")

# Starting points when a design gives no sheet: the person's chosen look decides which (tech.STYLES ids).
DEFAULTS = {
    "custom": {"display": "fraunces", "body": "inter", "radius": 14, "density": "regular", "art": "blobs",
               "colors": {"background": "#FAF7F2", "surface": "#FFFFFF", "text": "#1F2933", "muted": "#52606D",
                          "primary": "#1F5F8B", "on_primary": "#FFFFFF", "accent": "#E9A23B", "border": "#E4DED3"}},
    "material": {"display": "outfit", "body": "inter", "radius": 16, "density": "regular", "art": "none",
                 "colors": {"background": "#FEF7FF", "surface": "#FFFFFF", "text": "#1D1B20", "muted": "#49454F",
                            "primary": "#6750A4", "on_primary": "#FFFFFF", "accent": "#7D5260", "border": "#CAC4D0"}},
    "apple": {"display": SYSTEM, "body": SYSTEM, "radius": 12, "density": "airy", "art": "none",
              "colors": {"background": "#F5F5F7", "surface": "#FFFFFF", "text": "#1D1D1F", "muted": "#555559",
                         "primary": "#0066CC", "on_primary": "#FFFFFF", "accent": "#0071E3", "border": "#D2D2D7"}},
    "astryx": {"display": "inter", "body": "inter", "radius": 8, "density": "regular", "art": "none",
               "colors": {"background": "#F7F8FA", "surface": "#FFFFFF", "text": "#1C2B33", "muted": "#4F5B66",
                          "primary": "#0064E0", "on_primary": "#FFFFFF", "accent": "#00A3A1", "border": "#DADDE1"}},
}


# ------------------------------------------------------------------ fonts on disk
def font_files(fid):
    """[(weight, style, file name)] of a bundled family, from the files themselves."""
    d = os.path.join(FONT_DIR, fid)
    out = []
    for n in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        m = re.match(re.escape(fid) + r"-(\d+)-(normal|italic)\.woff2$", n)
        if m:
            out.append((int(m.group(1)), m.group(2), n))
    return out


def catalogue():
    """The font list the designer is shown: id, name and feel, by job."""
    lines = []
    for role, title in (("display", "Titles"), ("body", "Body text"), ("mono", "Code and codes")):
        lines.append(f"{title}:")
        for fid, (name, r, feel) in FONTS.items():
            if r == role:
                ws = sorted({w for w, _, _ in font_files(fid)})
                lines.append(f"- {fid}: {name}, {feel} (weights {', '.join(map(str, ws))})")
    lines.append(f"- {SYSTEM}: the device's own font (Apple style, or when the person asks for it)")
    return "\n".join(lines)


# ------------------------------------------------------------------ colour maths (WCAG 2)
def _lum(hexc):
    r, g, b = (int(hexc[i:i + 2], 16) / 255 for i in (1, 3, 5))
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4   # noqa: E731
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def contrast(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _mix(a, b, t):
    """a moved toward b by t (0..1)."""
    ca = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    cb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02X}" for x, y in zip(ca, cb))


def _until(colour, against, need, toward):
    """Move colour toward `toward` in small steps until it reaches `need` against `against`."""
    c = colour
    for i in range(1, 21):
        if contrast(c, against) >= need:
            return c
        c = _mix(colour, toward, i / 20)
    return c


def _darker_side(bg):
    return "#000000" if _lum(bg) > 0.18 else "#FFFFFF"


# ------------------------------------------------------------------ the sheet
def parse(text):
    """The last ```look block in text (design.md or the designer's reply) as a dict, or None."""
    found = FENCE.findall(text or "")
    for raw in reversed(found):
        try:
            d = json.loads(raw)
        except ValueError:
            continue
        if isinstance(d, dict):
            return d
    return None


def _font(fid, role, notes):
    fid = str(fid or "").strip().lower().replace(" ", "-")
    if fid == SYSTEM or (fid in FONTS and FONTS[fid][1] in (role, "display" if role == "body" else role)):
        return fid
    if fid in FONTS:                     # a display face asked for as body text: allowed only if it reads well
        if role == "body" and fid in SANS_DISPLAY:
            return fid
    pick = "inter" if role == "body" else "fraunces" if role == "display" else "jetbrains-mono"
    if fid:
        notes.append(f"the font \u201c{fid[:40]}\u201d isn't one Bubs ships, so {FONTS[pick][0]} is used for {role}")
    return pick


# Stock swatches from Material (2014), Bootstrap and Tailwind's 500s. Used as a brand's main colour they make
# a page read as a template (2.0.0b64: the 1 Jan plant shop's designer picked #4CAF50, #FFC107 and #FF5722).
TEMPLATE_SWATCHES = {
    "#F44336", "#E91E63", "#9C27B0", "#673AB7", "#3F51B5", "#2196F3", "#03A9F4", "#00BCD4", "#009688", "#4CAF50",
    "#8BC34A", "#CDDC39", "#FFEB3B", "#FFC107", "#FF9800", "#FF5722", "#795548", "#607D8B",
    "#007BFF", "#0D6EFD", "#28A745", "#198754", "#DC3545", "#17A2B8", "#0DCAF0", "#6610F2", "#6F42C1",
    "#3B82F6", "#10B981", "#22C55E", "#EF4444", "#F59E0B", "#6366F1", "#8B5CF6", "#EC4899", "#14B8A6"}


def check(sheet, style="custom"):
    """(sheet, notes): a complete, readable sheet. Missing fields come from the chosen look's defaults; text
    colours that fail WCAG AA (4.5:1) are moved until they pass, and each change is listed."""
    base = DEFAULTS.get(style) or DEFAULTS["custom"]
    notes = []
    sheet = sheet if isinstance(sheet, dict) else {}
    out = {"display": _font(sheet.get("display") or base["display"], "display", notes),
           "body": _font(sheet.get("body") or base["body"], "body", notes)}
    if sheet.get("mono"):
        out["mono"] = _font(sheet["mono"], "mono", notes)
    cols = dict(base["colors"])
    given = sheet.get("colors") if isinstance(sheet.get("colors"), dict) else {}
    for k in COLOR_ROLES:
        v = given.get(k)
        if isinstance(v, str) and HEX.match(v.strip()):
            cols[k] = v.strip().upper()
        elif v is not None:
            notes.append(f"colour {k} \u201c{str(v)[:20]}\u201d isn't a #RRGGBB value, so {cols[k]} is used")
    for k in ("primary", "accent"):
        if cols[k] in TEMPLATE_SWATCHES and given.get(k):
            new = _mix(cols[k], cols["text"], .38).upper()
            notes.append(f"{k} {cols[k]} is a stock framework swatch (Material, Bootstrap or Tailwind), which reads "
                         f"as a template; Bubs deepened it to {new}")
            cols[k] = new
    bg, surf = cols["background"], cols["surface"]
    for k in ("text", "muted"):
        worst = min((bg, surf), key=lambda x: contrast(cols[k], x))
        if contrast(cols[k], worst) < 4.5:
            new = _until(cols[k], worst, 4.5, _darker_side(worst))
            notes.append(f"{k} {cols[k]} was {contrast(cols[k], worst):.2f}:1 on {worst}; now {new} "
                         f"({contrast(new, worst):.2f}:1)")
            cols[k] = new
    if contrast(cols["on_primary"], cols["primary"]) < 4.5:
        best = max(("#FFFFFF", "#111111"), key=lambda x: contrast(x, cols["primary"]))
        new_p = cols["primary"]
        if contrast(best, new_p) < 4.5:
            new_p = _until(new_p, best, 4.5, "#000000" if best == "#FFFFFF" else "#FFFFFF")
        notes.append(f"button text {cols['on_primary']} on {cols['primary']} was "
                     f"{contrast(cols['on_primary'], cols['primary']):.2f}:1; now {best} on {new_p}")
        cols["on_primary"], cols["primary"] = best, new_p
    if contrast(cols["primary"], bg) < 3:           # links and outlined buttons in the brand colour
        new = _until(cols["primary"], bg, 3, _darker_side(bg))
        notes.append(f"primary {cols['primary']} was {contrast(cols['primary'], bg):.2f}:1 on the page; now {new}")
        cols["primary"] = new
        if contrast(cols["on_primary"], new) < 4.5:
            cols["on_primary"] = max(("#FFFFFF", "#111111"), key=lambda x: contrast(x, new))
    out["colors"] = cols
    try:
        out["radius"] = max(0, min(32, int(sheet.get("radius", base["radius"]))))
    except (TypeError, ValueError):
        out["radius"] = base["radius"]
    d = str(sheet.get("density") or base["density"]).lower()
    out["density"] = d if d in DENSITY else "regular"
    a = str(sheet.get("art") or base["art"]).lower()
    out["art"] = a if a in ART else base["art"]
    sig = sheet.get("signature")
    if isinstance(sig, str) and sig.strip():
        out["signature"] = " ".join(sig.split())[:200]
    if isinstance(sheet.get("photos"), list):
        from . import photos as _ph
        got = _ph.slots(sheet)
        if got:
            out["photos"] = got
    out["style"] = style if style in DEFAULTS else "custom"
    return out, notes


# ------------------------------------------------------------------ what the designer is told
SHEET_RULE = """LOOK SHEET (Bubs turns it into real files; skip it and the look you design is lost): end design.md \
with one fenced block that starts with ```look and holds JSON with these fields:
{"display": "<font id>", "body": "<font id>", "colors": {"background": "#RRGGBB", "surface": "#RRGGBB", \
"text": "#RRGGBB", "muted": "#RRGGBB", "primary": "#RRGGBB", "on_primary": "#RRGGBB", "accent": "#RRGGBB", \
"border": "#RRGGBB"}, "radius": 0-32, "density": "airy|regular|compact", "art": "arch|waves|hills|leaves|blobs|grid|none", \
"signature": "<the one memorable touch, in a sentence>", \
"photos": [{"for": "hero|card|section|about|gallery", "search": "<3 to 6 plain words a stock photo search \
would find>", "alt": "<what it shows>"}]}
Photos: up to 4 slots for a site people see (none for an internal tool); Bubs fills them from the person's \
own photos, their stock photo key, AI pictures if they said yes, or the kit's drawings.
Fonts: only ids from the font list below (the files ship with Bubs and go into the project). Colours: the \
look the person chose, taken from the subject's own world (never a stock Material, Bootstrap or Tailwind swatch such as #4CAF50 or #2196F3: Bubs deepens those); text and muted need 4.5:1 on background and surface, on_primary 4.5:1 on primary \
(Bubs corrects and reports any that don't). Bubs writes look/theme.css, look/kit.css (header, hero, buttons, \
cards, product cards, cart and order summary, list rows, forms, notices, empty states, footer), the fonts and a drawing in the "art" style; the \
developers build with those, so describe screens with the kit's parts and spend your words on layout, \
content and states."""

HOME_RULE = """FIRST IMPRESSION: a site customers or the public see gets a start page that sells it before it \
works: a hero (who it is for, in the subject's own words, one main action, a picture or the kit's drawing), \
then the main job (the menu, the timetable, the shop) and the real details people look for (who, where, \
hours, contact, prices). Use only facts from the request; mark unknown ones like [address]. An admin or \
internal tool skips the hero and opens on its main task."""


def designer_section():
    return SHEET_RULE + "\n" + HOME_RULE + "\n\nFONT LIST:\n" + catalogue()


# ------------------------------------------------------------------ writing the kit
def _fam_css(fid):
    return f"'{FONTS[fid][0]}'" if fid in FONTS else ""


def _stack(fid, role):
    if fid == SYSTEM or fid not in FONTS:
        return SYSTEM_STACK
    r = FONTS[fid][1]
    fb = FALLBACK["mono"] if r == "mono" else FALLBACK["body"] if (r == "body" or fid in SANS_DISPLAY) \
        else FALLBACK["display"]
    return f"{_fam_css(fid)}, {fb}"


def theme_css(sheet):
    c, k = sheet["colors"], DENSITY[sheet["density"]]
    faces = []
    for fid in dict.fromkeys(x for x in (sheet["display"], sheet["body"], sheet.get("mono")) if x in FONTS):
        for w, st, n in font_files(fid):
            faces.append(f"@font-face {{ font-family: {_fam_css(fid)}; font-weight: {w}; font-style: {st}; "
                         f"font-display: swap; src: url('fonts/{n}') format('woff2'); }}")
    sp = [4, 8, 12, 16, 24, 32, 48, 72]
    space = " ".join(f"--k-space-{i + 1}: {round(v * k)}px;" for i, v in enumerate(sp))
    r = sheet["radius"]
    return f"""/* Bubs look kit: theme. Written by Bubs from the LOOK SHEET in design.md; change the sheet, not this file.
   Fonts: SIL Open Font License 1.1, licence files in fonts/. Nothing here loads from another site. */
{chr(10).join(faces)}

:root {{
  --k-bg: {c['background']}; --k-surface: {c['surface']}; --k-text: {c['text']}; --k-muted: {c['muted']};
  --k-primary: {c['primary']}; --k-on-primary: {c['on_primary']}; --k-accent: {c['accent']}; --k-border: {c['border']};
  --k-display: {_stack(sheet['display'], 'display')};
  --k-body: {_stack(sheet['body'], 'body')};
  --k-mono: {_stack(sheet.get('mono'), 'mono') if sheet.get('mono') else FALLBACK['mono']};
  --k-radius: {r}px; --k-radius-sm: {max(0, r // 2)}px; --k-pill: 999px;
  {space}
  --k-max: 1120px;
  --k-shadow: 0 1px 2px rgb(0 0 0 / .05), 0 10px 28px -14px rgb(0 0 0 / .22);
  /* The same tokens under the names shadcn/ui and Tailwind themes read */
  --background: var(--k-bg); --foreground: var(--k-text); --card: var(--k-surface); --card-foreground: var(--k-text);
  --popover: var(--k-surface); --popover-foreground: var(--k-text);
  --primary: var(--k-primary); --primary-foreground: var(--k-on-primary);
  --secondary: var(--k-bg); --secondary-foreground: var(--k-text);
  --muted: var(--k-bg); --muted-foreground: var(--k-muted);
  --accent: var(--k-accent); --accent-foreground: var(--k-text);
  --border: var(--k-border); --input: var(--k-border); --ring: var(--k-primary); --radius: var(--k-radius);
  --font-sans: var(--k-body); --font-display: var(--k-display); --font-mono: var(--k-mono);
}}

*, *::before, *::after {{ box-sizing: border-box; }}
html {{ -webkit-text-size-adjust: 100%; }}
body {{ margin: 0; background: var(--k-bg); color: var(--k-text); font: 400 17px/1.6 var(--k-body); }}
h1, h2, h3, h4 {{ font-family: var(--k-display); line-height: 1.1; margin: 0 0 var(--k-space-3); text-wrap: balance; }}
p {{ text-wrap: pretty; }}
a {{ color: var(--k-primary); }}
img, svg {{ max-width: 100%; height: auto; }}
:focus-visible {{ outline: 3px solid var(--k-accent); outline-offset: 2px; }}
@media (prefers-reduced-motion: reduce) {{ * {{ transition: none !important; animation: none !important; }} }}
"""


KIT_CSS = """/* Bubs look kit: components. Every value comes from theme.css, so the same kit wears any look.
   Use the classes as they are; add your own CSS after this file for what the kit doesn't cover. */
.k-wrap { width: 100%; max-width: var(--k-max); margin: 0 auto; padding: 0 var(--k-space-4); }
.k-sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }
.k-skip { position: absolute; left: 16px; top: -60px; background: var(--k-text); color: var(--k-bg); padding: 12px 16px; border-radius: var(--k-radius-sm); z-index: 20; }
.k-skip:focus { top: 8px; }

/* Header and navigation */
.k-header { position: sticky; top: 0; z-index: 10; background: color-mix(in srgb, var(--k-bg) 90%, transparent); backdrop-filter: blur(8px); border-bottom: 1px solid var(--k-border); }
.k-header-row { display: flex; align-items: center; gap: var(--k-space-4); min-height: 64px; }
.k-brand { display: inline-flex; align-items: center; gap: var(--k-space-2); font: 700 22px/1 var(--k-display); color: var(--k-text); text-decoration: none; }
.k-brand img, .k-brand svg { width: 28px; height: 28px; }
.k-nav { display: none; margin-left: auto; gap: var(--k-space-5); }
.k-nav a { color: var(--k-text); text-decoration: none; font-weight: 500; padding: 10px 0; border-bottom: 2px solid transparent; }
.k-nav a:hover, .k-nav a[aria-current="page"] { border-color: var(--k-accent); }
.k-header .k-btn { margin-left: auto; }

/* Buttons: one primary per screen */
.k-btn { display: inline-flex; align-items: center; justify-content: center; gap: var(--k-space-2); min-height: 48px; padding: 12px 20px; border-radius: var(--k-radius-sm); border: 2px solid transparent; font: 600 16px/1.2 var(--k-body); text-decoration: none; cursor: pointer; transition: background .15s, border-color .15s, transform .15s; }
.k-btn:active { transform: translateY(1px); }
.k-btn-primary { background: var(--k-primary); color: var(--k-on-primary); }
.k-btn-primary:hover { background: color-mix(in srgb, var(--k-primary) 85%, var(--k-text)); }
.k-btn-secondary { background: var(--k-surface); color: var(--k-primary); border-color: var(--k-primary); }
.k-btn-ghost { background: transparent; color: var(--k-text); border-color: var(--k-border); }
.k-btn-ghost:hover { border-color: var(--k-text); }
.k-btn-danger { background: var(--k-surface); color: #A1262A; border-color: #A1262A; }
.k-btn-block { width: 100%; }
.k-btn[disabled], .k-btn[aria-disabled="true"] { opacity: .5; cursor: not-allowed; }

/* Hero: the first impression */
.k-hero { padding: var(--k-space-6) 0 var(--k-space-7); background: radial-gradient(110% 80% at 100% 0%, color-mix(in srgb, var(--k-accent) 16%, transparent) 0%, transparent 60%); }
.k-hero-grid { display: grid; gap: var(--k-space-6); align-items: center; }
.k-kicker { display: inline-flex; align-items: center; gap: var(--k-space-2); margin: 0 0 var(--k-space-3); color: var(--k-primary); font-weight: 600; font-size: 15px; }
.k-hero-title { font: 700 clamp(40px, 7vw, 76px)/1.02 var(--k-display); letter-spacing: -0.01em; margin: 0 0 var(--k-space-4); max-width: 16ch; }
.k-hero-title em { color: var(--k-primary); }
.k-lede { margin: 0 0 var(--k-space-5); font-size: 18px; color: var(--k-muted); max-width: 52ch; }
.k-actions { display: flex; flex-wrap: wrap; gap: var(--k-space-3); }
.k-stats { list-style: none; padding: 0; margin: var(--k-space-6) 0 0; display: flex; flex-wrap: wrap; gap: var(--k-space-6); color: var(--k-muted); font-size: 15px; }
.k-stats li { display: grid; line-height: 1.3; max-width: 16ch; }
.k-stats strong { font: 600 30px/1 var(--k-body); color: var(--k-text); font-variant-numeric: tabular-nums; }
.k-art { margin: 0; justify-self: center; width: min(100%, 440px); }
.k-art img, .k-art svg { display: block; width: 100%; height: auto; border-radius: var(--k-radius); }
.k-photo { margin: 0; border-radius: var(--k-radius); overflow: hidden; background: var(--k-border); }
.k-photo img { display: block; width: 100%; height: 100%; object-fit: cover; }

/* Sections */
.k-section { padding: var(--k-space-7) 0; }
.k-section-tint { background: color-mix(in srgb, var(--k-accent) 10%, var(--k-bg)); }
.k-section-head { margin-bottom: var(--k-space-5); max-width: 60ch; }
.k-title { font: 700 clamp(30px, 4.5vw, 44px)/1.1 var(--k-display); margin: 0 0 var(--k-space-2); }
.k-grid { display: grid; gap: var(--k-space-4); }

/* Cards and list rows */
.k-card { background: var(--k-surface); border: 1px solid var(--k-border); border-radius: var(--k-radius); padding: var(--k-space-5); box-shadow: var(--k-shadow); }
.k-card h3 { font-size: 24px; margin-bottom: var(--k-space-1); }
.k-card p { margin: 0; color: var(--k-muted); }
a.k-card { color: inherit; text-decoration: none; transition: transform .15s, border-color .15s; }
a.k-card:hover { transform: translateY(-2px); border-color: var(--k-primary); }
.k-list { list-style: none; margin: 0; padding: 0; display: grid; gap: var(--k-space-3); }
.k-row { display: grid; grid-template-columns: auto 1fr; gap: var(--k-space-2) var(--k-space-4); align-items: center; padding: var(--k-space-4); background: var(--k-surface); border: 1px solid var(--k-border); border-radius: var(--k-radius); box-shadow: var(--k-shadow); color: inherit; text-decoration: none; }
a.k-row:hover { border-color: var(--k-primary); }
.k-row-lead { font-weight: 600; font-size: 18px; font-variant-numeric: tabular-nums; white-space: nowrap; padding-right: var(--k-space-3); border-right: 1px solid var(--k-border); }
.k-row-lead small { display: block; font-weight: 400; font-size: 13px; color: var(--k-muted); }
.k-row-main { display: grid; gap: 2px; min-width: 0; }
.k-row-title { font: 700 21px/1.15 var(--k-display); }
.k-row-meta { color: var(--k-muted); font-size: 14px; }
.k-row-side { grid-column: 2; display: flex; align-items: center; gap: var(--k-space-3); }
.k-badge { display: inline-flex; align-items: center; gap: 6px; padding: 3px 10px; border-radius: var(--k-pill); font-size: 14px; font-weight: 600; background: color-mix(in srgb, var(--k-primary) 10%, var(--k-surface)); color: var(--k-text); white-space: nowrap; }
.k-badge-good { background: color-mix(in srgb, #2E7D4F 14%, var(--k-surface)); }
.k-badge-warn { background: color-mix(in srgb, #B7791F 18%, var(--k-surface)); }
.k-badge-off { background: transparent; color: var(--k-muted); border: 1px solid var(--k-border); }
.k-avatar { display: inline-grid; place-items: center; width: 40px; height: 40px; border-radius: 50%; flex: none; background: color-mix(in srgb, var(--k-accent) 22%, var(--k-surface)); color: var(--k-text); font-weight: 600; font-size: 14px; }
.k-meter { width: 100%; max-width: 220px; height: 6px; border-radius: var(--k-pill); background: var(--k-border); overflow: hidden; }
.k-meter > span { display: block; height: 100%; background: var(--k-primary); }
.k-pills { list-style: none; margin: 0 0 var(--k-space-4); padding: 0; display: flex; gap: 6px; overflow-x: auto; }
.k-pill { display: inline-flex; flex-direction: column; align-items: center; justify-content: center; min-width: 52px; min-height: 52px; padding: 6px 10px; border-radius: var(--k-radius-sm); border: 1px solid var(--k-border); background: var(--k-surface); color: var(--k-text); text-decoration: none; font-size: 13px; line-height: 1.15; }
.k-pill strong { font-size: 19px; }
.k-pill[aria-current="true"], .k-pill[aria-current="page"] { background: var(--k-primary); color: var(--k-on-primary); border-color: var(--k-primary); }

/* Shop: product cards, cart lines, the order summary (2.0.0b61: the 1 Jan plant shop had bordered boxes and
   full-width buttons, because the kit had no shop parts) */
.k-product { display: flex; flex-direction: column; background: var(--k-surface); border-radius: var(--k-radius); overflow: hidden; box-shadow: var(--k-shadow); transition: transform .2s ease, box-shadow .2s ease; }
.k-product:hover { transform: translateY(-3px); }
.k-product-media { margin: 0; aspect-ratio: 4 / 5; background: color-mix(in srgb, var(--k-accent) 14%, var(--k-surface)); display: grid; place-items: center; overflow: hidden; }
.k-product-media img { width: 100%; height: 100%; object-fit: cover; }
.k-product-body { display: grid; gap: 4px; padding: var(--k-space-4) var(--k-space-4) var(--k-space-5); }
.k-product-name { margin: 0; font: 600 19px/1.25 var(--k-display); }
.k-product-note { margin: 0; color: var(--k-muted); font-size: 14px; }
.k-product-foot { display: flex; align-items: center; justify-content: space-between; gap: var(--k-space-3); margin-top: var(--k-space-3); }
.k-price { font-weight: 700; font-size: 19px; font-variant-numeric: tabular-nums; }
.k-price s { color: var(--k-muted); font-weight: 400; font-size: 15px; margin-left: 6px; }
.k-cart-count { display: inline-grid; place-items: center; min-width: 22px; height: 22px; padding: 0 6px; margin-left: 6px; border-radius: var(--k-pill); background: var(--k-accent); color: var(--k-text); font-size: 13px; font-weight: 700; }
.k-qty { display: inline-flex; align-items: center; border: 1px solid var(--k-border); border-radius: var(--k-pill); }
.k-qty button { width: 40px; height: 40px; border: 0; background: none; color: var(--k-text); font-size: 18px; cursor: pointer; }
.k-qty output, .k-qty span { min-width: 28px; text-align: center; font-weight: 600; }
.k-line { display: grid; grid-template-columns: 72px 1fr auto; gap: var(--k-space-4); align-items: center; padding: var(--k-space-4) 0; border-bottom: 1px solid var(--k-border); }
.k-line img { width: 72px; height: 72px; border-radius: var(--k-radius-sm); object-fit: cover; background: var(--k-border); }
.k-summary { background: var(--k-surface); border-radius: var(--k-radius); padding: var(--k-space-5); box-shadow: var(--k-shadow); display: grid; gap: var(--k-space-3); align-self: start; }
.k-summary .k-facts > div:last-child { border-bottom: 0; font-size: 19px; }
.k-trust { display: flex; flex-wrap: wrap; gap: var(--k-space-3) var(--k-space-5); margin: 0; padding: 0; list-style: none; color: var(--k-muted); font-size: 14px; }

/* Facts (label: value) */
.k-facts { margin: 0 0 var(--k-space-4); }
.k-facts > div { display: flex; justify-content: space-between; gap: var(--k-space-4); padding: var(--k-space-3) 0; border-bottom: 1px solid var(--k-border); }
.k-facts dt { color: var(--k-muted); font-size: 15px; }
.k-facts dd { margin: 0; font-weight: 600; text-align: right; }

/* Forms */
.k-form { display: grid; gap: var(--k-space-4); max-width: 560px; }
.k-field { display: grid; gap: 6px; }
.k-field label { font-weight: 600; }
.k-field input, .k-field select, .k-field textarea { min-height: 48px; padding: 10px 12px; font: 400 16px var(--k-body); color: var(--k-text); background: var(--k-surface); border: 2px solid var(--k-border); border-radius: var(--k-radius-sm); width: 100%; }
.k-field textarea { min-height: 120px; }
.k-field input:focus, .k-field select:focus, .k-field textarea:focus { border-color: var(--k-primary); outline: 3px solid color-mix(in srgb, var(--k-primary) 30%, transparent); outline-offset: 1px; }
.k-field [aria-invalid="true"] { border-color: #A1262A; }
.k-hint { margin: 0; color: var(--k-muted); font-size: 14px; }
.k-error { margin: 0; color: #A1262A; font-weight: 600; font-size: 15px; }

/* Notices and empty states: words first, colour second */
.k-notice { margin: 0 0 var(--k-space-4); padding: 12px 16px; border-radius: var(--k-radius-sm); border: 1px solid var(--k-border); background: var(--k-surface); font-weight: 600; }
.k-notice-error { border: 2px solid #A1262A; color: #A1262A; }
.k-notice-ok { border: 2px solid #2E7D4F; color: #1F5C39; }
.k-empty { text-align: center; padding: var(--k-space-6) var(--k-space-4); border: 1px dashed var(--k-border); border-radius: var(--k-radius); color: var(--k-muted); }
.k-empty svg, .k-empty img { width: 120px; margin: 0 auto var(--k-space-3); display: block; }

/* Footer */
.k-footer { background: var(--k-text); color: color-mix(in srgb, var(--k-bg) 80%, var(--k-text)); padding: var(--k-space-6) 0; font-size: 15px; }
.k-footer a { color: var(--k-bg); }
.k-footer-grid { display: grid; gap: var(--k-space-5); }
.k-footer p { margin: 0; }
.k-footer-label { color: var(--k-accent); font-weight: 600; font-size: 14px; margin-bottom: 4px !important; }

@media (min-width: 640px) {
  .k-row { grid-template-columns: auto 1fr auto; }
  .k-row-side { grid-column: auto; flex-direction: column; align-items: flex-end; gap: 6px; }
  .k-grid-2 { grid-template-columns: repeat(2, 1fr); }
  .k-grid-3 { grid-template-columns: repeat(3, 1fr); }
  .k-footer-grid { grid-template-columns: 2fr 1fr 1fr; }
}
@media (min-width: 960px) {
  .k-nav { display: flex; }
  .k-header .k-btn { margin-left: var(--k-space-4); }
  .k-hero { padding: var(--k-space-8) 0; }
  .k-hero-grid { grid-template-columns: 1.15fr .85fr; gap: var(--k-space-7); }
  .k-grid-4 { grid-template-columns: repeat(4, 1fr); }
  .k-split { display: grid; grid-template-columns: 1.1fr 1fr; gap: var(--k-space-7); align-items: start; }
}
"""


PRODUCT_ART = 6     # art/product-1.svg ... product-6.svg


def _product_art(sheet):
    """Six different still-life drawings in the sheet's colours for product cards with no photo, so a shop's
    cards don't all show the same picture (2.0.0b64: every card of the 1 Jan plant shop had the same clip art).
    Each has its own ground tint, shape and motif; the motif follows the sheet's "art" style."""
    c = sheet["colors"]
    p, a, t, bg, s = c["primary"], c["accent"], c["text"], c["background"], c["surface"]
    grounds = [_mix(a, bg, .78), _mix(p, bg, .84), _mix(a, bg, .62), _mix(p, bg, .72), _mix(t, bg, .9),
               _mix(_mix(a, p, .3), bg, .8)]
    inks = [p, a, _mix(p, a, .5), _mix(p, t, .35), _mix(a, t, .25), _mix(p, bg, .3)]
    kind = sheet.get("art") or "blobs"
    out = {}
    for n in range(PRODUCT_ART):
        g, i1, i2 = grounds[n], inks[n], inks[(n + 2) % 6]
        base_w = (150, 120, 170, 110, 140, 130)[n]
        base_h = (110, 130, 90, 140, 100, 120)[n]
        bx, by = 200 - base_w / 2, 436 - base_h
        r = (18, 56, 8, 30, 70, 12)[n]
        base = (f'<rect x="{bx:.0f}" y="{by:.0f}" width="{base_w}" height="{base_h}" rx="{min(r, base_w // 2)}" '
                f'fill="{i1}"/><rect x="{bx - 10:.0f}" y="{by:.0f}" width="{base_w + 20}" height="18" rx="9" '
                f'fill="{_mix(i1, t, .25)}"/>')
        top = by
        if kind in ("leaves", "hills", "waves"):
            angles = ((-60, -20, 20, 60), (-35, 0, 35), (-75, -40, -5, 30, 65), (-20, 20), (-50, -10, 30),
                      (-65, -25, 15, 55))[n]
            length = (150, 190, 120, 210, 160, 140)[n]
            motif = "".join(
                f'<path transform="translate(200 {top:.0f}) rotate({ang})" d="M0 0C-{length * .22:.0f} -{length * .45:.0f} '
                f'-{length * .12:.0f} -{length * .85:.0f} 0 -{length} {length * .12:.0f} -{length * .85:.0f} '
                f'{length * .22:.0f} -{length * .45:.0f} 0 0z" fill="{(i2, _mix(i2, bg, .35), i1)[k % 3]}"/>'
                for k, ang in enumerate(angles))
        elif kind == "grid":
            motif = "".join(f'<rect x="{140 + (k % 2) * 62}" y="{top - 70 - (k // 2) * 62:.0f}" width="54" height="54" '
                            f'rx="{sheet.get("radius", 12)}" fill="{(i2, a, p)[(k + n) % 3]}"/>' for k in range(2 + n % 3 * 2))
        else:       # blobs, arch, none: round forms
            rr = (70, 90, 60, 100, 80, 65)[n]
            motif = (f'<circle cx="200" cy="{top - rr + 10:.0f}" r="{rr}" fill="{i2}"/>'
                     f'<circle cx="{200 + rr * .6:.0f}" cy="{top - rr * 1.6:.0f}" r="{rr * .35:.0f}" fill="{_mix(i2, bg, .4)}"/>')
        out[f"art/product-{n + 1}.svg"] = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 500" role="img" aria-hidden="true">'
            f'<rect width="400" height="500" fill="{g}"/><ellipse cx="200" cy="440" rx="150" ry="18" '
            f'fill="{_mix(g, t, .12)}"/>{motif}{base}</svg>')
    return out


def _art(sheet):
    """One drawing in the sheet's colours (art/hero.svg), and a small one for empty states (art/empty.svg)."""
    c = sheet["colors"]
    p, a, t, b, s = c["primary"], c["accent"], c["text"], c["border"], c["surface"]
    soft, softer = _mix(a, c["background"], 0.55), _mix(a, c["background"], 0.8)
    kind = sheet["art"]
    head = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 460" role="img" aria-hidden="true">'
    if kind == "arch":
        body = (f'<rect width="400" height="460" rx="28" fill="{softer}"/>'
                f'<path d="M44 460V188a156 156 0 0 1 312 0v272z" fill="{soft}"/>'
                f'<path d="M64 460V192a136 136 0 0 1 272 0v268z" fill="{s}"/>'
                f'<circle cx="200" cy="215" r="64" fill="{a}"/>'
                f'<path d="M64 340c50-28 92-32 136-18s90 10 136-14v152H64z" fill="{soft}"/>'
                f'<path d="M64 372c60-18 108-16 146-4s86 8 126-10v102H64z" fill="{p}" opacity=".85"/>'
                f'<g fill="{p}"><circle cx="200" cy="30" r="6"/><circle cx="176" cy="38" r="4"/><circle cx="224" cy="38" r="4"/></g>')
    elif kind == "waves":
        body = (f'<rect width="400" height="460" rx="28" fill="{softer}"/><circle cx="290" cy="120" r="56" fill="{a}"/>'
                + "".join(f'<path d="M0 {230 + i * 46}c50-26 100-26 150 0s100 26 150 0 75-20 100-10v{260 - i * 46}H0z" '
                          f'fill="{col}"/>' for i, col in enumerate((soft, _mix(p, s, .5), p, t))))
    elif kind == "hills":
        body = (f'<rect width="400" height="460" rx="28" fill="{softer}"/><circle cx="110" cy="130" r="48" fill="{a}"/>'
                f'<path d="M0 300C80 220 160 220 230 280s120 40 170-10v190H0z" fill="{soft}"/>'
                f'<path d="M0 360c90-60 170-40 240 0s110 20 160-20v140H0z" fill="{_mix(p, s, .35)}"/>'
                f'<path d="M0 410c120-40 230-30 400 10v40H0z" fill="{p}"/>')
    elif kind == "leaves":
        leaf = lambda x, y, r, col: (f'<path transform="translate({x} {y}) rotate({r})" d="M0 0C30-50 90-60 120-60 '   # noqa: E731
                                     f'110-20 70 40 0 0z" fill="{col}"/>')
        body = (f'<rect width="400" height="460" rx="28" fill="{softer}"/><circle cx="200" cy="230" r="120" fill="{s}"/>'
                + leaf(120, 330, -40, p) + leaf(200, 320, -80, _mix(p, s, .3)) + leaf(250, 360, -120, a)
                + leaf(150, 260, -10, soft) + f'<circle cx="270" cy="150" r="14" fill="{a}"/>')
    elif kind == "grid":
        cells = "".join(f'<rect x="{40 + (i % 4) * 82}" y="{60 + (i // 4) * 82}" width="66" height="66" rx="{sheet["radius"]}" '
                        f'fill="{(p, a, soft, b, s)[(i * 7) % 5]}"/>' for i in range(16))
        body = f'<rect width="400" height="460" rx="28" fill="{softer}"/>{cells}'
    elif kind == "blobs":
        body = (f'<rect width="400" height="460" rx="28" fill="{softer}"/>'
                f'<path d="M110 90c60-40 150-30 190 30s20 140-40 170-150 20-180-40-30-120 30-160z" fill="{soft}"/>'
                f'<path d="M210 250c50-10 110 20 120 70s-40 90-100 90-110-30-110-80 40-70 90-80z" fill="{p}" opacity=".9"/>'
                f'<circle cx="120" cy="330" r="40" fill="{a}"/><circle cx="300" cy="110" r="16" fill="{t}"/>')
    else:
        return {}
    empty = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 90" aria-hidden="true">'
             f'<rect x="10" y="20" width="100" height="60" rx="10" fill="{softer}" stroke="{b}" stroke-width="2"/>'
             f'<path d="M30 46h60M30 58h36" stroke="{soft}" stroke-width="6" stroke-linecap="round"/>'
             f'<circle cx="92" cy="22" r="12" fill="{a}"/></svg>')
    return {"art/hero.svg": head + body + "</svg>", "art/empty.svg": empty}


ICONS = {   # drawn for the kit (24 x 24, stroke = currentColor); use inline or as <img>
    "phone": '<path d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2"/>',
    "pin": '<path d="M12 21s-7-6.2-7-11a7 7 0 0 1 14 0c0 4.8-7 11-7 11z"/><circle cx="12" cy="10" r="2.5"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "calendar": '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',
    "user": '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
    "check": '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    "arrow": '<path d="M5 12h14M13 6l6 6-6 6"/>',
    "chevron": '<path d="M9 6l6 6-6 6"/>',
    "menu": '<path d="M4 7h16M4 12h16M4 17h16"/>',
    "mail": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 7l9 6 9-6"/>',
    "cart": '<circle cx="9" cy="20" r="1.5"/><circle cx="18" cy="20" r="1.5"/><path d="M3 4h2l2.4 11h11.2L21 8H6.2"/>',
    "star": '<path d="M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9z"/>',
}


def _icon(path):
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="24" height="24" fill="none" '
            'stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
            + path + "</svg>")


TAILWIND_V4 = """/* Tailwind CSS v4: @import "tailwindcss"; then @import this file (after theme.css). */
@theme inline {
  --color-background: var(--k-bg); --color-foreground: var(--k-text);
  --color-card: var(--k-surface); --color-card-foreground: var(--k-text);
  --color-primary: var(--k-primary); --color-primary-foreground: var(--k-on-primary);
  --color-muted: var(--k-bg); --color-muted-foreground: var(--k-muted);
  --color-accent: var(--k-accent); --color-accent-foreground: var(--k-text);
  --color-border: var(--k-border); --color-input: var(--k-border); --color-ring: var(--k-primary);
  --font-sans: var(--k-body); --font-display: var(--k-display); --font-mono: var(--k-mono);
  --radius-lg: var(--k-radius); --radius-md: var(--k-radius-sm);
}
"""
TAILWIND_V3 = """// Tailwind CSS v3: presets: [require('./look/tailwind-preset.cjs')] in tailwind.config.js
module.exports = { theme: { extend: {
  colors: { background: 'var(--k-bg)', foreground: 'var(--k-text)', card: 'var(--k-surface)',
    primary: { DEFAULT: 'var(--k-primary)', foreground: 'var(--k-on-primary)' },
    muted: { DEFAULT: 'var(--k-bg)', foreground: 'var(--k-muted)' },
    accent: { DEFAULT: 'var(--k-accent)', foreground: 'var(--k-text)' }, border: 'var(--k-border)' },
  fontFamily: { sans: ['var(--k-body)'], display: ['var(--k-display)'], mono: ['var(--k-mono)'] },
  borderRadius: { lg: 'var(--k-radius)', md: 'var(--k-radius-sm)' } } } };
"""


def guide(sheet):
    """LOOK.md: how developers use the kit. Short, because every code task reads it."""
    fonts = ", ".join(FONTS[f][0] if f in FONTS else "the device's own font"
                      for f in dict.fromkeys((sheet["display"], sheet["body"])))
    return f"""# The look kit (written by Bubs from design.md's LOOK SHEET)

Look: {fonts}; primary {sheet['colors']['primary']}, accent {sheet['colors']['accent']}, radius {sheet['radius']} px, \
{sheet['density']} spacing.{(' Signature: ' + sheet['signature']) if sheet.get('signature') else ''}

## Use it
1. Serve this `look/` folder as static files at `/look/` (Express: `app.use('/look', express.static('look'))`; \
Flask: a route or copy it under `static/look/`; Next.js or Vite: copy it into `public/look/`). Keep the folder \
whole: theme.css finds its fonts in `fonts/` next to it.
2. In every page's `<head>`, before your own CSS: `<link rel="stylesheet" href="/look/theme.css">` then \
`<link rel="stylesheet" href="/look/kit.css">`. React with Tailwind v4: import theme.css and tailwind-theme.css \
in your global CSS; v3: use tailwind-preset.cjs. shadcn/ui reads the same tokens (--primary, --background ...).
3. Colours, fonts, radius and spacing only as `var(--k-...)`: never raw hex, never another font, never a font \
or CSS link to another site (the app's security policy blocks it, and the page falls back to a plain font).

## Parts (class names)
- Page: `k-skip` link, `k-header` > `k-wrap k-header-row` > `k-brand`, `k-nav` (links), one `k-btn`.
- Hero: `k-hero` > `k-wrap k-hero-grid` > (div: `k-kicker`, h1 `k-hero-title`, `k-lede`, `k-actions` with \
`k-btn k-btn-primary` + `k-btn k-btn-ghost`, `k-stats` of real numbers only) + figure `k-art` with \
`<img src="/look/art/hero.svg" alt="">` or a real photo in `k-photo`.
- Sections: `k-section` (or `k-section k-section-tint`) > `k-wrap` > `k-section-head` (h2 `k-title`, `k-lede`).
- Cards: `k-grid k-grid-3` of `k-card`. Lists: `k-list` of `k-row` (`k-row-lead` time or price, `k-row-main` \
with `k-row-title` + `k-row-meta`, `k-row-side` with a `k-badge` and a `k-meter`). Day or category picker: `k-pills`.
- Details: `dl.k-facts`. Two columns on desktop: `k-split`.
- Shop: products in `k-grid k-grid-4` of `article.k-product` > figure `k-product-media` (the product's photo, or a different `/look/art/product-N.svg` for each product, N = 1 to 6) + `k-product-body` (h3 `k-product-name`, `k-product-note`, `k-product-foot` with `k-price` and a `k-btn k-btn-secondary` Add button, not full width). Header cart link with `k-cart-count`. Cart: `k-split` of the `k-line` rows (image, name and `k-qty`, price) and `k-summary` (`dl.k-facts` subtotal, delivery, total, then the one `k-btn k-btn-primary k-btn-block`). Under it `ul.k-trust` with real facts only (how people pay, where you deliver).
- Forms: `form.k-form` > `k-field` (label, input, `k-hint`, `k-error`). Buttons: `k-btn-primary` (one per screen), \
`k-btn-secondary`, `k-btn-ghost`, `k-btn-danger`, `k-btn-block`.
- Messages: `k-notice`, `k-notice-ok`, `k-notice-error`. Nothing yet: `k-empty` with `/look/art/empty.svg`.
- Footer: `k-footer` > `k-wrap k-footer-grid` (`k-footer-label` above each detail).
- Icons: `/look/icons/<name>.svg` ({', '.join(ICONS)}), or paste the SVG inline.

## Rules
- A site customers see opens with the hero, then its main job, then the details people look for.
- Real content only (names, prices, places from the request); unknown facts as [address], never invented.
- Check it at 390 px and 1280 px wide: no title squeezed over more than two lines, nothing scrolls sideways.
"""


def write(workspace, sheet, recorder=None, actor="bubs:look-kit"):
    """Write the kit into workspace/look/. Returns the files written (relative paths). A recorder (the run's
    changes.Recorder) sees each write, so the request's change list and undo include the kit."""
    workspace = os.path.realpath(workspace)     # the recorder's form (Windows short names, links)
    root = os.path.join(workspace, FOLDER)
    files = {"theme.css": theme_css(sheet), "kit.css": KIT_CSS, "LOOK.md": guide(sheet),
             "tailwind-theme.css": TAILWIND_V4, "tailwind-preset.cjs": TAILWIND_V3,
             SHEET_FILE: json.dumps(sheet, indent=1) + "\n"}
    files.update(_art(sheet))
    files.update(_product_art(sheet))
    for name, path in ICONS.items():
        files[f"icons/{name}.svg"] = _icon(path)
    blobs = {}
    for fid in dict.fromkeys(x for x in (sheet["display"], sheet["body"], sheet.get("mono")) if x in FONTS):
        for _, _, n in font_files(fid):
            blobs[f"fonts/{n}"] = os.path.join(FONT_DIR, fid, n)
        blobs[f"fonts/OFL-{fid}.txt"] = os.path.join(FONT_DIR, fid, "OFL.txt")
    written = []
    for rel, content in list(files.items()) + list(blobs.items()):
        full = os.path.join(root, *rel.split("/"))
        if recorder is not None:
            recorder.before(workspace, full, actor)
        try:
            os.makedirs(os.path.dirname(full), exist_ok=True)
            if rel in blobs:
                with open(blobs[rel], "rb") as src, open(full, "wb") as out:
                    out.write(src.read())
            else:
                with open(full, "w", encoding="utf-8") as out:
                    out.write(content)
        finally:
            if recorder is not None:
                recorder.after(workspace, full, actor)
        written.append(f"{FOLDER}/{rel}")
    return written


def load(workspace):
    """The sheet the kit in this folder was written from, or None."""
    try:
        with open(os.path.join(workspace, FOLDER, SHEET_FILE), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) and isinstance(d.get("colors"), dict) else None
    except (OSError, ValueError, TypeError):
        return None


def apply(workspace, texts, style="custom", recorder=None):
    """After the designer's task: read the LOOK SHEET from design.md or the reply, check it and write the kit.
    {"files", "notes", "from"}; from is "design" or "defaults" (no sheet found: the chosen look's defaults)."""
    raw = None
    for t in texts:
        raw = parse(t)
        if raw:
            break
    sheet, notes = check(raw, style)
    if raw is None:
        notes.insert(0, "the design had no LOOK SHEET, so the kit uses the starting look for "
                        f"\u201c{sheet['style']}\u201d; the developers still build with the kit")
    files = write(workspace, sheet, recorder)
    return {"files": files, "notes": notes, "from": "design" if raw else "defaults", "sheet": sheet}


def brief(sheet):
    """What code roles and reviewers are told when a kit exists."""
    return ("LOOK KIT: Bubs wrote the designer's look into look/ (fonts, theme.css, kit.css, drawings, icons; "
            "read look/LOOK.md first). Serve look/ at /look/, link /look/theme.css and /look/kit.css on every "
            "page before your own CSS, and build the screens from the kit's k- classes. Use var(--k-...) for "
            "colour, type, radius and spacing; never another font, never a font or style link to another site. "
            f"Fonts: {FONTS.get(sheet['display'], ('system',))[0]} for titles, {FONTS.get(sheet['body'], ('system',))[0]} "
            "for text. Reviewers: a page that doesn't link the kit or uses other fonts is a FIX.")


# ------------------------------------------------------------------ the look check in the browser test
_GENERIC = ["serif", "sans-serif", "monospace", "cursive", "fantasy", "system-ui", "ui-sans-serif", "ui-serif",
            "ui-monospace", "-apple-system", "blinkmacsystemfont", "segoe ui", "roboto", "helvetica neue",
            "helvetica", "arial", "georgia", "times new roman", "times", "menlo", "consolas", "courier new",
            "sf mono", "noto sans", "liberation sans", "dejavu sans", "ubuntu", "cantarell"]


def probe(sheet=None, home=False):
    """A JavaScript expression that looks at the open page and returns what it found (plain JSON)."""
    sheet = sheet or {}
    want = [FONTS[f][0] for f in (sheet.get("display"), sheet.get("body")) if f in FONTS]
    return """(() => {
  const generic = %s, want = %s, out = {missing: [], failed: [], squeezed: [], kit: null, pictures: 0};
  const canvas = document.createElement('canvas').getContext('2d');
  const has = (fam) => ['monospace', 'serif'].some((g) => {
    canvas.font = '40px ' + g; const a = canvas.measureText('mmmmmlli Wq 0123').width;
    canvas.font = '40px "' + fam + '", ' + g; return canvas.measureText('mmmmmlli Wq 0123').width !== a; });
  const first = (el) => (getComputedStyle(el).fontFamily.split(',')[0] || '').trim().replace(/^["']|["']$/g, '');
  const seen = new Set();
  for (const sel of ['body', 'h1', 'h2', 'h3', 'button', 'input']) {
    const el = document.querySelector(sel); if (!el) continue;
    const fam = first(el); if (!fam || seen.has(fam) || generic.includes(fam.toLowerCase())) continue;
    seen.add(fam); if (!has(fam)) out.missing.push({fam, where: sel});
  }
  for (const w of want) if (!seen.has(w) && !has(w)) out.missing.push({fam: w, where: 'look sheet'});
  if (document.fonts) document.fonts.forEach((f) => { if (f.status === 'error') out.failed.push(f.family.replace(/["']/g, '')); });
  const cand = document.querySelectorAll('h1, h2, h3, h4, [class*=title], [class*=name]');
  for (const el of cand) {
    if (out.squeezed.length >= 4) break;
    const t = (el.innerText || '').trim().replace(/\\s+/g, ' ');
    if (!t || t.length > 40 || el.children.length > 2) continue;
    const cs = getComputedStyle(el); const lh = parseFloat(cs.lineHeight) || parseFloat(cs.fontSize) * 1.2;
    const lines = Math.round(el.getBoundingClientRect().height / lh);
    if (lines >= 3 && t.split(' ').length <= lines + 2) out.squeezed.push({text: t.slice(0, 40), lines});
  }
  out.kit = getComputedStyle(document.documentElement).getPropertyValue('--k-primary').trim() !== '';
  for (const el of document.querySelectorAll('img, svg, picture, video, canvas')) {
    const r = el.getBoundingClientRect(); if (r.width >= 96 && r.height >= 96) out.pictures++;
  }
  for (const el of document.querySelectorAll('section, header, div, figure')) {
    if (out.pictures) break;
    const bg = getComputedStyle(el).backgroundImage; const r = el.getBoundingClientRect();
    if (bg && bg.includes('url(') && r.width >= 96 && r.height >= 96) out.pictures++;
  }
  return out;
})()""" % (json.dumps(_GENERIC), json.dumps(want))


def notes(found, screen, path="/", sheet=None):
    """Plain lines for the browser report from one probe() result. They are look notes: shown to reviewers
    and Finish, never failures of the app."""
    if not isinstance(found, dict):
        return []
    out = []
    once = screen == "phone"          # fonts and the kit are the same on both screens: said once
    for m in (found.get("missing") or [])[:3] if once else []:
        out.append(f"the font \u201c{str(m.get('fam'))[:40]}\u201d ({m.get('where')}) isn't loaded, so the page shows "
                   "a plain fallback font: add the font files to the app (the look kit has them) and link them")
    for f in sorted(set(found.get("failed") or []))[:3] if once else []:
        out.append(f"the font file for \u201c{str(f)[:40]}\u201d failed to load")
    for s in (found.get("squeezed") or [])[:3]:
        out.append(f"on a {screen} screen \u201c{str(s.get('text'))[:40]}\u201d is squeezed over {s.get('lines')} "
                   "lines: give it more room")
    if once and sheet and found.get("kit") is False:
        out.append("the page doesn't link the look kit (/look/theme.css and /look/kit.css), so it doesn't show "
                   "the design's look")
    if path == "/" and screen == "desktop" and not found.get("pictures"):
        out.append("the start page has no picture or drawing: add a photo or the kit's drawing (look/art/hero.svg)")
    return out
