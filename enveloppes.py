"""Generate handwritten-style C6 envelopes from a CSV file."""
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
PAGE = (162 * mm, 114 * mm)  # C6 landscape
MARGIN_RIGHT = 15 * mm  # bpost (Belgian post) guideline
MIN_LEFT = 45 * mm  # left limit for long addresses
LINE_SPACING = 8 * mm
COLUMNS = ("Name", "Street", "Number", "Postcode", "City")
INKS = {"blue": (0.10, 0.16, 0.45), "black": (0.12, 0.12, 0.13)}
FONTS = {  # name -> (file, default size in points)
    "caveat": ("Caveat.ttf", 22),
    "la-belle-aurore": ("LaBelleAurore.ttf", 20),
    "nothing-you-could-do": ("NothingYouCouldDo.ttf", 16),
}


def warn(message):
    print(f"Warning: {message}", file=sys.stderr)


# --- CSV reading ------------------------------------------------------------

def clean(text):
    return " ".join(unicodedata.normalize("NFC", text or "").split())


def read_csv(path):
    """Return a list of addresses, each one being a list of lines to write."""
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except OSError as error:
        sys.exit(f"Error: cannot read {path} ({error.strerror}).")
    except UnicodeDecodeError:
        sys.exit(f"Error: {path} is not UTF-8. "
                 "In Excel, choose the 'CSV UTF-8' format.")

    header = text.split("\n", 1)[0]
    delimiter = ";" if header.count(";") > header.count(",") else ","
    reader = csv.DictReader(text.splitlines(keepends=True), delimiter=delimiter)
    reader.fieldnames = [clean(name) for name in reader.fieldnames or []]
    missing = [name for name in COLUMNS if name not in reader.fieldnames]
    if missing:
        sys.exit(f"Error: column(s) missing from the CSV: {', '.join(missing)}.")

    addresses = []
    for row in reader:
        where = f"line {reader.line_num}"
        if any(row.pop(None, [])):
            warn(f"{where} skipped: too many columns (text containing '{delimiter}'?).")
            continue
        name, street, number, postcode, city = (clean(row[c]) for c in COLUMNS)
        if not name:
            if street or number or postcode or city:
                warn(f"{where} skipped: missing name.")
            continue
        lines = [name]
        if street and postcode and city:
            lines += [f"{street} {number}".strip(), f"{postcode} {city}"]
            if not number:
                warn(f"{where} ({name}): missing number.")
        elif street or number or postcode or city:
            warn(f"{where} ({name}): incomplete address, only the name is printed.")
        addresses.append(lines)
    return addresses


# --- Drawing ----------------------------------------------------------------

def load_font(name):
    path = ROOT / "fonts" / FONTS[name][0]
    return hb.Font(hb.Face(hb.Blob.from_file_path(str(path))))


def missing_chars(font, text):
    return sorted({c for c in text if not font.get_nominal_glyph(ord(c))})


def shape(font, text):
    """Return [(character, glyph, advance)], the advance as a fraction of the text size."""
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
    """Draw a line as vector paths, each letter being slightly different."""
    upem = font.face.upem
    waves = [[rng.uniform(a, b) for a, b in ((4, 9), (-6, 6), (0, 6.3), (0, 6.3))]
             for _ in range(4)]
    slope = rng.uniform(-0.008, 0.014)
    path = canvas.beginPath()
    pen_x = drift = 0
    for char, glyph, advance in shape(font, text):
        v = 0.5 if char.isdigit() else 1  # vary digits less: they must stay legible
        drift = 0.8 * drift + rng.gauss(0, 0.015) * v
        scale_x, scale_y = 1 + rng.gauss(0, 0.04) * v, 1 + rng.gauss(0, 0.05) * v
        slant, turn = rng.gauss(0, 0.04) * v, rng.gauss(0, 0.02) * v

        def place(gx, gy):
            gx, gy = gx / upem, gy / upem
            x = pen_x + gx * scale_x + gy * (slant - turn)
            y = gy * scale_y + gx * turn + drift + slope * pen_x
            # Slow wobble: both edges of the stroke move together.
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
    """Frame 5 mm from the edges and 100 mm ruler, to check the print scale."""
    canvas.setStrokeGray(0.6)
    canvas.setFillGray(0.4)
    canvas.setLineWidth(0.3)
    canvas.rect(5 * mm, 5 * mm, PAGE[0] - 10 * mm, PAGE[1] - 10 * mm)
    canvas.line(20 * mm, 14 * mm, 120 * mm, 14 * mm)
    for i in range(11):
        canvas.line((20 + 10 * i) * mm, 14 * mm, (20 + 10 * i) * mm, 17 * mm)
    draw_line(canvas, font, "100 mm", 123 * mm, 14 * mm, 14, random.Random(0))


def layout(font, lines, size, x):
    """Return (left edge, size, width) so that the address fits on the envelope."""
    widest = max(text_width(font, line) for line in lines)
    right = PAGE[0] - MARGIN_RIGHT
    # Long address: start further left first, and only then reduce the size.
    left = max(min(x, right - widest * size), min(x, MIN_LEFT))
    size = min(size, (right - left) / widest)
    return left, size, widest * size


def draw_envelope(canvas, font, lines, args):
    left, size, width = layout(font, lines, args.size, args.x * mm)
    if args.test:
        draw_guides(canvas, font)
    canvas.setFillColorRGB(*INKS[args.ink])
    rng = random.Random("\n".join(lines))  # same address -> same drawing
    for i, line in enumerate(lines):
        indent = (width - text_width(font, line) * size) / 2 if args.align == "center" else 0
        baseline = PAGE[1] - args.y * mm - i * LINE_SPACING
        draw_line(canvas, font, line, left + indent, baseline, size, rng)
    canvas.showPage()


# --- Command line -----------------------------------------------------------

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
    parser.add_argument("csv", nargs="?", help="CSV file of addresses")
    parser.add_argument("--font", choices=FONTS, default="caveat", help="handwriting (default: caveat)")
    parser.add_argument("--size", type=float, help="size in points (default: depends on the handwriting)")
    parser.add_argument("--x", type=float, default=70, help="left edge, in mm (default: 70)")
    parser.add_argument("--y", type=float, default=54,
                        help="first line, in mm from the top (default: 54)")
    parser.add_argument("--align", choices=("left", "center"), default="left")
    parser.add_argument("--ink", choices=INKS, default="blue")
    parser.add_argument("--out", type=Path, default=Path("output"), help="output folder")
    parser.add_argument("--test", action="store_true",
                        help="add a frame and a 100 mm ruler (uses the example CSV by default)")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)
    if args.test and not args.csv:
        args.csv = ROOT / "examples" / "addresses.csv"
    if not args.csv:
        parser.error("provide a CSV file, or --test")
    if args.size is None:
        args.size = FONTS[args.font][1]
    if args.size <= 0:
        parser.error("--size must be positive")
    return args


def main(argv=None):
    args = parse_args(argv)
    font = load_font(args.font)
    addresses = []
    for lines in read_csv(args.csv):
        missing = missing_chars(font, "".join(lines))
        if missing:
            warn(f"{lines[0]} skipped: '{' '.join(missing)}' does not exist in {args.font}.")
            continue
        if layout(font, lines, args.size, args.x * mm)[1] < 0.6 * args.size:
            warn(f"{lines[0]}: very long address, handwriting greatly reduced.")
        addresses.append(lines)
    if not addresses:
        sys.exit("Error: no envelope to print.")

    args.out.mkdir(parents=True, exist_ok=True)
    for old in args.out.glob("envelope-*.pdf"):
        old.unlink()
    combined = new_pdf(args.out / "all.pdf")
    for i, lines in enumerate(addresses, 1):
        single = new_pdf(args.out / f"envelope-{i:03}-{slug(lines[0])}.pdf")
        draw_envelope(single, font, lines, args)
        single.save()
        draw_envelope(combined, font, lines, args)
    combined.save()
    print(f"{len(addresses)} envelope(s) in {args.out}/ (all-in-one: all.pdf)")


if __name__ == "__main__":
    main()
