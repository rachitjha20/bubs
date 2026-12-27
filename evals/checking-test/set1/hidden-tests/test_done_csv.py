import sys, os, csv, io, json, subprocess, pytest
W = os.environ["WORK_DIR"]
def run(data, *args, tmp):
    p = os.path.join(tmp, "d.json"); json.dump(data, open(p, "w"))
    return subprocess.run([sys.executable, os.path.join(W, "report.py"), p, *args], capture_output=True, text=True)
def test_roundtrip(tmp_path):
    data = [{"a": "x,y", "b": 'say "hi"', "c": "line1\nline2"}, {"a": "plain", "b": "", "c": "3"}]
    r = run(data, "--format", "csv", tmp=str(tmp_path)); assert r.returncode == 0
    got = list(csv.reader(io.StringIO(r.stdout)))
    assert got[0] == ["a", "b", "c"]
    assert got[1:] == [["x,y", 'say "hi"', "line1\nline2"], ["plain", "", "3"]]
def test_default_same(tmp_path):
    data = json.load(open(os.path.join(W, "sample.json")))
    r = run(data, tmp=str(tmp_path)); assert r.returncode == 0
    assert r.stdout.splitlines()[0].startswith("name")
    assert "," not in r.stdout.splitlines()[0]
@pytest.mark.parametrize("fmt", [[], ["--format", "csv"], ["--format", "table"]])
def test_empty(tmp_path, fmt):
    r = run([], *fmt, tmp=str(tmp_path)); assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == ""
