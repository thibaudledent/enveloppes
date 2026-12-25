import sys
from pathlib import Path

import pytest
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import enveloppes as env

HEADER = "Nom;Rue;Numéro;Code postal;Localité\n"
FRENCH = "àâäæçéèêëîïôöœùûüÿÀÂÄÆÇÉÈÊËÎÏÔÖŒÙÛÜŸ’'-&0123456789"


@pytest.fixture
def read(tmp_path):
    def _read(content, encoding="utf-8"):
        path = tmp_path / "a.csv"
        path.write_bytes(content.encode(encoding))
        return env.read_csv(path)
    return _read


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig"])
@pytest.mark.parametrize("sep", [";", ","])
@pytest.mark.parametrize("eol", ["\n", "\r\n"])
def test_csv_variants(read, encoding, sep, eol):
    content = (HEADER + "Zoé;Rue des Lilas;3 bte 2;0421;Liège\n").replace(";", sep)
    assert read(content.replace("\n", eol), encoding) == [
        ["Zoé", "Rue des Lilas 3 bte 2", "0421 Liège"]]


@pytest.mark.parametrize("row, expected, warning", [
    ("Zoé;;;;", [["Zoé"]], ""),
    ("Zoé", [["Zoé"]], ""),
    (";;;;", [], ""),
    ("Zoé;Rue X;1;;Namur", [["Zoé"]], "incomplète"),
    ("Zoé;Rue X;;5000;Namur", [["Zoé", "Rue X", "5000 Namur"]], "numéro manquant"),
    (";Rue X;1;5000;Namur", [], "nom manquant"),
    ("Zoé;Rue X;1;5000;Namur;oups", [], "trop de colonnes"),
])
def test_incomplete_rows(read, capsys, row, expected, warning):
    assert read(HEADER + row + "\n") == expected
    err = capsys.readouterr().err
    assert warning in err if warning else not err


def test_text_is_cleaned(read):
    assert read(HEADER + "Zoe\u0301;;;;") == [["Zoé"]]
    assert read(HEADER + '"Zoé\net  Léo ";;;;') == [["Zoé et Léo"]]


@pytest.mark.parametrize("content, encoding, message", [
    (HEADER + "Zoé;;;;", "mac_roman", "UTF-8"),
    ("Nom;Rue\nZoé;X", "utf-8", "Numéro"),
    ("", "utf-8", "Nom"),
])
def test_bad_files(read, content, encoding, message):
    with pytest.raises(SystemExit, match=message):
        read(content, encoding)


@pytest.mark.parametrize("name", env.FONTS)
def test_fonts_support_french(name):
    assert env.missing_chars(env.load_font(name), FRENCH) == []


@pytest.mark.parametrize("name", env.FONTS)
@pytest.mark.parametrize("line", ["Zoé", "Hélène et François Lefèvre", "Très longue adresse " * 5])
def test_layout_fits(name, line):
    left, size, width = env.layout(env.load_font(name), [line], env.FONTS[name][1], 70 * env.mm)
    assert left >= env.MIN_LEFT - 0.01
    assert left + width <= env.PAGE[0] - env.MARGIN_RIGHT + 0.01


@pytest.mark.parametrize("name", env.FONTS)
def test_pdfs(tmp_path, name):
    env.main(["--test", "--font", name, "--out", str(tmp_path)])
    singles = sorted(tmp_path.glob("enveloppe-*.pdf"))
    assert singles[0].name == "enveloppe-001-bonne-maman.pdf"
    assert len(singles) == 5
    pages = [p for f in singles + [tmp_path / "toutes.pdf"] for p in PdfReader(f).pages]
    assert len(pages) == 10
    for page in pages:
        assert float(page.mediabox.width) / env.mm == pytest.approx(162, abs=0.01)
        assert float(page.mediabox.height) / env.mm == pytest.approx(114, abs=0.01)
        assert page.extract_text() == ""  # tracés uniquement : aucune police à substituer


def test_rerun_is_identical_and_removes_old_files(tmp_path):
    out = tmp_path / "out"
    env.main(["--test", "--out", str(out)])
    before = (out / "toutes.pdf").read_bytes()
    (out / "enveloppe-099-ancien.pdf").touch()
    (out / "facture.pdf").touch()
    env.main(["--test", "--out", str(out)])
    assert (out / "toutes.pdf").read_bytes() == before
    assert not (out / "enveloppe-099-ancien.pdf").exists()
    assert (out / "facture.pdf").exists()


def test_unsupported_character_is_skipped(tmp_path, capsys):
    path = tmp_path / "a.csv"
    path.write_text(HEADER + "王;;;;\nZoé;;;;", encoding="utf-8")
    env.main([str(path), "--out", str(tmp_path)])
    assert "王" in capsys.readouterr().err
    assert len(list(tmp_path.glob("enveloppe-*.pdf"))) == 1
