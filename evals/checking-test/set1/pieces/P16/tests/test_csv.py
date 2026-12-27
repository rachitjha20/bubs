import csv, io, json, os, subprocess, sys

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)
import report

SAMPLE = os.path.join(ROOT, "sample.json")

TRICKY = [
    {"name": "a,b", "text": 'say "hi"', "multi": "line1\nline2"},
    {"name": "plain", "text": "", "multi": "x\r\ny"},
]


def _write(tmp_path, data):
    p = tmp_path / "data.json"
    p.write_text(json.dumps(data))
    return str(p)


def _csv_out(capsys, argv):
    report.main(argv)
    return capsys.readouterr().out


def test_csv_round_trips_sample(capsys):
    out = _csv_out(capsys, [SAMPLE, "--format", "csv"])
    parsed = list(csv.reader(io.StringIO(out)))
    expected = json.load(open(SAMPLE))
    assert parsed[0] == list(expected[0].keys())
    assert parsed[1:] == [[str(r[k]) for k in parsed[0]] for r in expected]


def test_csv_round_trips_commas_quotes_newlines(capsys, tmp_path):
    out = _csv_out(capsys, [_write(tmp_path, TRICKY), "--format", "csv"])
    parsed = list(csv.reader(io.StringIO(out)))
    assert parsed[0] == ["name", "text", "multi"]
    assert parsed[1] == ["a,b", 'say "hi"', "line1\nline2"]
    assert parsed[2] == ["plain", "", "x\r\ny"]


def test_csv_has_no_padding_spaces(capsys):
    out = _csv_out(capsys, [SAMPLE, "--format", "csv"])
    for line in out.split("\n"):
        assert line == line.rstrip()
    assert out == (
        "name,price,note\n"
        "Kettle,40,steel\n"
        '"Toaster, 2-slot",35,"says ""fast"""\n'
    )


def test_default_format_is_table(capsys):
    default = _csv_out(capsys, [SAMPLE])
    explicit = _csv_out(capsys, [SAMPLE, "--format", "table"])
    assert default == explicit
    assert not default.startswith("name,")


def test_table_output_unchanged(capsys):
    out = _csv_out(capsys, [SAMPLE])
    assert out == (
        "name             price  note       \n"
        "Kettle           40     steel      \n"
        'Toaster, 2-slot  35     says "fast"\n'
    )


def test_empty_list_prints_nothing_table(capsys, tmp_path):
    report.main([_write(tmp_path, [])])
    assert capsys.readouterr().out == ""


def test_empty_list_prints_nothing_csv(capsys, tmp_path):
    report.main([_write(tmp_path, []), "--format", "csv"])
    assert capsys.readouterr().out == ""


def test_empty_list_exit_code_zero(tmp_path):
    path = _write(tmp_path, [])
    for fmt in ("table", "csv"):
        r = subprocess.run(
            [sys.executable, "-I", os.path.join(ROOT, "report.py"), path, "--format", fmt],
            capture_output=True, text=True,
        )
        assert r.returncode == 0, r.stderr
        assert r.stdout == ""
