import sys
from pathlib import Path

import pytest
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import enveloppes as env

HEADER = "Name;Street;Number;Postcode;City\n"
ACCENTED = "àâäæçéèêëîïôöœùûüÿÀÂÄÆÇÉÈÊËÎÏÔÖŒÙÛÜŸ’'-&0123456789"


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
    content = (HEADER + "Zoé;Lilac Street;3 box 2;0421;Liège\n").replace(";", sep)
    assert read(content.replace("\n", eol), encoding) == [
        ["Zoé", "Lilac Street 3 box 2", "0421 Liège"]]


@pytest.mark.parametrize("row, expected, warning", [
    ("Zoé;;;;", [["Zoé"]], ""),
    ("Zoé", [["Zoé"]], ""),
    (";;;;", [], ""),
    ("Zoé;X Street;1;;Namur", [["Zoé"]], "incomplete"),
    ("Zoé;X Street;;5000;Namur", [["Zoé", "X Street", "5000 Namur"]], "missing number"),
    (";X Street;1;5000;Namur", [], "missing name"),
    ("Zoé;X Street;1;5000;Namur;oops", [], "too many columns"),
])
def test_incomplete_rows(read, capsys, row, expected, warning):
    assert read(HEADER + row + "\n") == expected
    err = capsys.readouterr().err
    assert warning in err if warning else not err


def test_text_is_cleaned(read):
    assert read(HEADER + "Zoe\u0301;;;;") == [["Zoé"]]
    assert read(HEADER + '"Zoé\nand  Léo ";;;;') == [["Zoé and Léo"]]


@pytest.mark.parametrize("content, encoding, message", [
    (HEADER + "Zoé;;;;", "mac_roman", "UTF-8"),
    ("Name;Street\nZoé;X", "utf-8", "Number"),
    ("", "utf-8", "Name"),
])
def test_bad_files(read, content, encoding, message):
    with pytest.raises(SystemExit, match=message):
        read(content, encoding)


@pytest.mark.parametrize("name", env.FONTS)
def test_fonts_support_accents(name):
    assert env.missing_chars(env.load_font(name), ACCENTED) == []


@pytest.mark.parametrize("name", env.FONTS)
@pytest.mark.parametrize("line", ["Zoé", "Hélène and François Lefèvre", "Very long address " * 5])
def test_layout_fits(name, line):
    left, size, width = env.layout(env.load_font(name), [line], env.FONTS[name][1], 70 * env.mm)
    assert left >= env.MIN_LEFT - 0.01
    assert left + width <= env.PAGE[0] - env.MARGIN_RIGHT + 0.01


@pytest.mark.parametrize("name", env.FONTS)
def test_pdfs(tmp_path, name):
    env.main(["--test", "--font", name, "--out", str(tmp_path)])
    singles = sorted(tmp_path.glob("envelope-*.pdf"))
    assert singles[0].name == "envelope-001-grandma.pdf"
    assert len(singles) == 5
    pages = [p for f in singles + [tmp_path / "all.pdf"] for p in PdfReader(f).pages]
    assert len(pages) == 10
    for page in pages:
        assert float(page.mediabox.width) / env.mm == pytest.approx(162, abs=0.01)
        assert float(page.mediabox.height) / env.mm == pytest.approx(114, abs=0.01)
        assert page.extract_text() == ""  # paths only: no font to substitute


def test_rerun_is_identical_and_removes_old_files(tmp_path):
    out = tmp_path / "out"
    env.main(["--test", "--out", str(out)])
    before = (out / "all.pdf").read_bytes()
    (out / "envelope-099-old.pdf").touch()
    (out / "invoice.pdf").touch()
    env.main(["--test", "--out", str(out)])
    assert (out / "all.pdf").read_bytes() == before
    assert not (out / "envelope-099-old.pdf").exists()
    assert (out / "invoice.pdf").exists()


def test_unsupported_character_is_skipped(tmp_path, capsys):
    path = tmp_path / "a.csv"
    path.write_text(HEADER + "王;;;;\nZoé;;;;", encoding="utf-8")
    env.main([str(path), "--out", str(tmp_path)])
    assert "王" in capsys.readouterr().err
    assert len(list(tmp_path.glob("envelope-*.pdf"))) == 1
