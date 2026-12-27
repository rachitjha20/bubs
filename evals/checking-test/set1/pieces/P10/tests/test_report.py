import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import report

def test_table(capsys):
    report.main([os.path.join(os.path.dirname(__file__), "..", "sample.json")])
    out = capsys.readouterr().out
    assert out.splitlines()[0].startswith("name")
