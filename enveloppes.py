"""Génère des enveloppes C6 à l'écriture manuscrite à partir d'un fichier CSV."""
import argparse
import csv
import math
import random
import re
import sys
import unicodedata
from pathlib import Path

import uharfbuzz as hb
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas

__version__ = "1.0.0"

ROOT = Path(__file__).resolve().parent
PAGE = (162 * mm, 114 * mm)  # C6 paysage
MARGIN_RIGHT = 15 * mm  # consigne bpost
MIN_LEFT = 45 * mm  # limite gauche des adresses longues
LINE_SPACING = 8 * mm
COLUMNS = ("Nom", "Rue", "Numéro", "Code postal", "Localité")
INKS = {"blue": (0.10, 0.16, 0.45), "black": (0.12, 0.12, 0.13)}
FONTS = {  # nom -> (fichier, taille par défaut en points)
    "caveat": ("Caveat.ttf", 22),
    "la-belle-aurore": ("LaBelleAurore.ttf", 20),
    "nothing-you-could-do": ("NothingYouCouldDo.ttf", 16),
}


def warn(message):
    print(f"Attention : {message}", file=sys.stderr)


# --- Lecture du CSV ---------------------------------------------------------

def clean(text):
    return " ".join(unicodedata.normalize("NFC", text or "").split())


def read_csv(path):
    """Renvoie une liste d'adresses, chacune étant une liste de lignes à écrire."""
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except OSError as error:
        sys.exit(f"Erreur : impossible de lire {path} ({error.strerror}).")
    except UnicodeDecodeError:
        sys.exit(f"Erreur : {path} n'est pas en UTF-8. "
                 "Dans Excel, choisissez le format « CSV UTF-8 ».")

    header = text.split("\n", 1)[0]
    delimiter = ";" if header.count(";") > header.count(",") else ","
    reader = csv.DictReader(text.splitlines(keepends=True), delimiter=delimiter)
    reader.fieldnames = [clean(name) for name in reader.fieldnames or []]
    missing = [name for name in COLUMNS if name not in reader.fieldnames]
    if missing:
        sys.exit(f"Erreur : colonne(s) absente(s) du CSV : {', '.join(missing)}.")

    addresses = []
    for row in reader:
        where = f"ligne {reader.line_num}"
        if any(row.pop(None, [])):
            warn(f"{where} ignorée : trop de colonnes (texte contenant « {delimiter} » ?).")
            continue
        name, street, number, postcode, city = (clean(row[c]) for c in COLUMNS)
        if not name:
            if street or number or postcode or city:
                warn(f"{where} ignorée : nom manquant.")
            continue
        lines = [name]
        if street and postcode and city:
            lines += [f"{street} {number}".strip(), f"{postcode} {city}"]
            if not number:
                warn(f"{where} ({name}) : numéro manquant.")
        elif street or number or postcode or city:
            warn(f"{where} ({name}) : adresse incomplète, seul le nom est imprimé.")
        addresses.append(lines)
    return addresses


# --- Dessin -----------------------------------------------------------------

def load_font(name):
    path = ROOT / "fonts" / FONTS[name][0]
    return hb.Font(hb.Face(hb.Blob.from_file_path(str(path))))


def missing_chars(font, text):
    return sorted({c for c in text if not font.get_nominal_glyph(ord(c))})


def shape(font, text):
    """Renvoie [(caractère, glyphe, avance)], l'avance en fraction de la taille du texte."""
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(font, buf)
    upem = font.face.upem
    return [(text[info.cluster], info.codepoint, pos.x_advance / upem)
            for info, pos in zip(buf.glyph_infos, buf.glyph_positions)]


def text_width(font, text):
    return sum(advance for _, _, advance in shape(font, text))


def draw_line(canvas, font, text, x0, y0, size, rng):
    """Dessine une ligne en tracés vectoriels, chaque lettre étant un peu différente."""
    upem = font.face.upem
    waves = [[rng.uniform(a, b) for a, b in ((4, 9), (-6, 6), (0, 6.3), (0, 6.3))]
             for _ in range(4)]
    slope = rng.uniform(-0.008, 0.014)
    path = canvas.beginPath()
    pen_x = drift = 0
    for char, glyph, advance in shape(font, text):
        v = 0.5 if char.isdigit() else 1  # varier moins les chiffres : ils doivent rester lisibles
        drift = 0.8 * drift + rng.gauss(0, 0.015) * v
        scale_x, scale_y = 1 + rng.gauss(0, 0.04) * v, 1 + rng.gauss(0, 0.05) * v
        slant, turn = rng.gauss(0, 0.04) * v, rng.gauss(0, 0.02) * v

        def place(gx, gy):
            gx, gy = gx / upem, gy / upem
            x = pen_x + gx * scale_x + gy * (slant - turn)
            y = gy * scale_y + gx * turn + drift + slope * pen_x
            # Ondulation lente : les deux bords du trait bougent ensemble.
            dx = sum(math.sin(a * x + b * y + p) for a, b, p, _ in waves) * 0.012 * v
            dy = sum(math.sin(a * x + b * y + q) for a, b, _, q in waves) * 0.012 * v
            return x0 + (x + dx) * size, y0 + (y + dy) * size

        pen = hb.DrawFuncs()
        pen.set_move_to_func(lambda x, y, _: path.moveTo(*place(x, y)))
        pen.set_line_to_func(lambda x, y, _: path.lineTo(*place(x, y)))
        pen.set_cubic_to_func(lambda a, b, c, d, x, y, _:
                              path.curveTo(*place(a, b), *place(c, d), *place(x, y)))
        pen.set_close_path_func(lambda _: path.close())
        font.draw_glyph(glyph, pen)
        pen_x += advance * (1 + rng.gauss(0, 0.02) * v)
    canvas.drawPath(path, stroke=0, fill=1, fillMode=1)


def draw_guides(canvas, font):
    """Cadre à 5 mm des bords et règle de 100 mm, pour vérifier l'échelle d'impression."""
    canvas.setStrokeGray(0.6)
    canvas.setFillGray(0.4)
    canvas.setLineWidth(0.3)
    canvas.rect(5 * mm, 5 * mm, PAGE[0] - 10 * mm, PAGE[1] - 10 * mm)
    canvas.line(20 * mm, 14 * mm, 120 * mm, 14 * mm)
    for i in range(11):
        canvas.line((20 + 10 * i) * mm, 14 * mm, (20 + 10 * i) * mm, 17 * mm)
    draw_line(canvas, font, "100 mm", 123 * mm, 14 * mm, 14, random.Random(0))


def layout(font, lines, size, x):
    """Renvoie (bord gauche, taille, largeur) pour que l'adresse tienne sur l'enveloppe."""
    widest = max(text_width(font, line) for line in lines)
    right = PAGE[0] - MARGIN_RIGHT
    # Adresse longue : commencer plus à gauche, puis seulement réduire la taille.
    left = max(min(x, right - widest * size), min(x, MIN_LEFT))
    size = min(size, (right - left) / widest)
    return left, size, widest * size


def draw_envelope(canvas, font, lines, args):
    left, size, width = layout(font, lines, args.size, args.x * mm)
    if args.test:
        draw_guides(canvas, font)
    canvas.setFillColorRGB(*INKS[args.ink])
    rng = random.Random("\n".join(lines))  # même adresse -> même dessin
    for i, line in enumerate(lines):
        indent = (width - text_width(font, line) * size) / 2 if args.align == "center" else 0
        baseline = PAGE[1] - args.y * mm - i * LINE_SPACING
        draw_line(canvas, font, line, left + indent, baseline, size, rng)
    canvas.showPage()


# --- Commande ---------------------------------------------------------------

def new_pdf(path):
    canvas = Canvas(str(path), pagesize=PAGE, invariant=1)
    canvas.setTitle(path.stem)
    canvas.setViewerPreference("PrintScaling", "None")
    return canvas


def slug(text):
    text = text.lower().replace("œ", "oe").replace("æ", "ae")
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:50]


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", nargs="?", help="fichier CSV des adresses")
    parser.add_argument("--font", choices=FONTS, default="caveat", help="écriture (défaut : caveat)")
    parser.add_argument("--size", type=float, help="taille en points (défaut : selon l'écriture)")
    parser.add_argument("--x", type=float, default=70, help="bord gauche, en mm (défaut : 70)")
    parser.add_argument("--y", type=float, default=54,
                        help="première ligne, en mm depuis le haut (défaut : 54)")
    parser.add_argument("--align", choices=("left", "center"), default="left")
    parser.add_argument("--ink", choices=INKS, default="blue")
    parser.add_argument("--out", type=Path, default=Path("sortie"), help="dossier de sortie")
    parser.add_argument("--test", action="store_true",
                        help="ajoute un cadre et une règle de 100 mm (CSV d'exemple par défaut)")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)
    if args.test and not args.csv:
        args.csv = ROOT / "exemples" / "adresses.csv"
    if not args.csv:
        parser.error("indiquez un fichier CSV, ou --test")
    if args.size is None:
        args.size = FONTS[args.font][1]
    if args.size <= 0:
        parser.error("--size doit être positif")
    return args


def main(argv=None):
    args = parse_args(argv)
    font = load_font(args.font)
    addresses = []
    for lines in read_csv(args.csv):
        missing = missing_chars(font, "".join(lines))
        if missing:
            warn(f"{lines[0]} ignoré : « {' '.join(missing)} » n'existe pas dans {args.font}.")
            continue
        if layout(font, lines, args.size, args.x * mm)[1] < 0.6 * args.size:
            warn(f"{lines[0]} : adresse très longue, écriture fortement réduite.")
        addresses.append(lines)
    if not addresses:
        sys.exit("Erreur : aucune enveloppe à imprimer.")

    args.out.mkdir(parents=True, exist_ok=True)
    for old in args.out.glob("enveloppe-*.pdf"):
        old.unlink()
    combined = new_pdf(args.out / "toutes.pdf")
    for i, lines in enumerate(addresses, 1):
        single = new_pdf(args.out / f"enveloppe-{i:03}-{slug(lines[0])}.pdf")
        draw_envelope(single, font, lines, args)
        single.save()
        draw_envelope(combined, font, lines, args)
    combined.save()
    print(f"{len(addresses)} enveloppe(s) dans {args.out}/ (tout-en-un : toutes.pdf)")


if __name__ == "__main__":
    main()
