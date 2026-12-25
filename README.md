# Enveloppes

Prints C6 envelopes (162 × 114 mm) in a handwritten style, from a CSV file.

## Installation

Python 3.9 or later is required (on Mac: `xcode-select --install`).

```sh
sh install.sh
```

## Usage

```sh
.venv/bin/python enveloppes.py addresses.csv
```

The `output/` folder contains one PDF per envelope, plus `all.pdf`, which combines them.
Each run replaces the previous PDFs.

| Option | Default | |
|---|---|---|
| `--font` | `caveat` | or `la-belle-aurore`, `nothing-you-could-do` |
| `--size` | depends on the handwriting | in points |
| `--x`, `--y` | `70`, `54` | position in mm, from the left and the top |
| `--align` | `left` | or `center` |
| `--ink` | `blue` | or `black` |
| `--out` | `output` | output folder |
| `--test` | | adds a frame and a 100 mm ruler |

## CSV

```
Name;Street;Number;Postcode;City
Grandma;Example Street;12;1000;Brussels
Aunt Zoé;;;;
```

In Excel, save in the **CSV UTF-8** format. The separator can be `;` or `,`.
Without a complete address, only the name is printed: the rest is added by hand.

## Printing

1. Generate a test page: `.venv/bin/python enveloppes.py --test`
2. Open `output/all.pdf`, then **File > Print**.
3. Paper size **Envelope C6**, scale **100%**, without "Scale to fit".
   If C6 is not offered, create a custom size of 114 × 162 mm.
4. Print one page: the ruler must measure exactly 100 mm.

## Tests

```sh
.venv/bin/pip install pytest pypdf
.venv/bin/python -m pytest
```

## Licenses

Code: MIT. Fonts: SIL Open Font License (texts in `fonts/`).
